"""Strict canonical JSON and domain-separated SHA-256 helpers.

The encoder follows RFC 8785's observable rules for I-JSON values:

* object keys are ordered by unsigned UTF-16 code units;
* strings are preserved without Unicode normalization;
* non-finite numbers, duplicate keys, and lone surrogates are rejected;
* binary64 numbers use ECMAScript-compatible fixed/exponent thresholds.

The implementation is intentionally dependency-free.  Contract golden fixtures
and RFC number/string/order samples guard the interoperability-sensitive code.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal
import hashlib
import hmac
import json
import math
from typing import Any

from .errors import CanonicalizationError, HashMismatchError, SchemaError


SHA256_PREFIX = "sha256:"
CONTRACT_DOMAIN = "evidence-contracts/0.1"


def _reject_constant(value: str) -> None:
    raise CanonicalizationError(f"non-finite JSON number is forbidden: {value}")


def _pairs_without_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise CanonicalizationError(
                f"duplicate JSON object key: {key!r}",
                details={"key": key},
            )
        result[key] = value
    return result


def _validate_unicode(value: str) -> None:
    for character in value:
        codepoint = ord(character)
        if 0xD800 <= codepoint <= 0xDFFF:
            raise CanonicalizationError("lone UTF-16 surrogate is forbidden")


def _utf16_sort_key(value: str) -> bytes:
    _validate_unicode(value)
    return value.encode("utf-16-be")


def _json_string(value: str) -> str:
    _validate_unicode(value)
    return json.dumps(
        value,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )


def _fixed_from_exponent(text: str) -> str:
    fixed = format(Decimal(text), "f")
    if "." in fixed:
        fixed = fixed.rstrip("0").rstrip(".")
    return "0" if fixed in {"-0", ""} else fixed


def _canonical_float(value: float) -> str:
    if not math.isfinite(value):
        raise CanonicalizationError("NaN and infinity are forbidden")
    if value == 0.0:
        return "0"

    absolute = abs(value)
    shortest = repr(value).lower()

    # ECMAScript uses fixed notation for [1e-6, 1e21).
    if 1e-6 <= absolute < 1e21:
        if "e" in shortest:
            return _fixed_from_exponent(shortest)
        if shortest.endswith(".0"):
            return shortest[:-2]
        return shortest

    if "e" not in shortest:
        # CPython normally emits an exponent in this range.  Decimal preserves
        # the shortest round-tripping spelling if that ever changes.
        shortest = format(Decimal(shortest), "e")

    mantissa, exponent_text = shortest.split("e", 1)
    if mantissa.endswith(".0"):
        mantissa = mantissa[:-2]
    exponent = int(exponent_text)
    exponent_sign = "+" if exponent >= 0 else "-"
    return f"{mantissa}e{exponent_sign}{abs(exponent)}"


def _canonical_int(value: int) -> str:
    try:
        as_float = float(value)
    except OverflowError as exc:
        raise CanonicalizationError(
            "JSON integer is outside the IEEE-754 binary64 range",
            details={"value": str(value)},
        ) from exc
    if not math.isfinite(as_float) or int(as_float) != value:
        raise CanonicalizationError(
            "JSON integer is not exactly representable as IEEE-754 binary64",
            details={"value": str(value)},
        )
    return _canonical_float(as_float)


def _canonical_json(value: Any) -> str:
    if value is None:
        return "null"
    if value is True:
        return "true"
    if value is False:
        return "false"
    if isinstance(value, int):
        return _canonical_int(value)
    if isinstance(value, float):
        return _canonical_float(value)
    if isinstance(value, str):
        return _json_string(value)
    if isinstance(value, Mapping):
        items: list[tuple[str, Any]] = []
        for key, item in value.items():
            if not isinstance(key, str):
                raise CanonicalizationError("JSON object keys must be strings")
            items.append((key, item))
        items.sort(key=lambda pair: _utf16_sort_key(pair[0]))
        return "{" + ",".join(
            f"{_json_string(key)}:{_canonical_json(item)}"
            for key, item in items
        ) + "}"
    if isinstance(value, Sequence) and not isinstance(
        value, (str, bytes, bytearray)
    ):
        return "[" + ",".join(_canonical_json(item) for item in value) + "]"
    raise CanonicalizationError(
        f"unsupported canonical JSON value: {type(value).__name__}"
    )


class CanonicalCodec:
    """Encode, hash, load, and verify Evidence Contracts JSON values."""

    def __init__(self, *, domain: str = CONTRACT_DOMAIN) -> None:
        if not isinstance(domain, str) or not domain.strip():
            raise ValueError("domain must be a non-empty string")
        self.domain = domain.rstrip("/")

    def loads(self, payload: str | bytes | bytearray) -> Any:
        if isinstance(payload, (bytes, bytearray)):
            try:
                # json.loads(bytes) auto-detects UTF-16/32.  The evidence
                # contract is deliberately stricter: wire JSON is UTF-8 only.
                payload = bytes(payload).decode("utf-8")
            except UnicodeDecodeError as exc:
                raise CanonicalizationError("JSON must be valid UTF-8") from exc
        elif not isinstance(payload, str):
            raise CanonicalizationError("JSON input must be text or UTF-8 bytes")
        try:
            result = json.loads(
                payload,
                object_pairs_hook=_pairs_without_duplicates,
                parse_constant=_reject_constant,
            )

        except json.JSONDecodeError as exc:
            raise CanonicalizationError(f"invalid JSON: {exc}") from exc
        # Walking through the encoder catches lone surrogates and numbers that
        # cannot be represented consistently as binary64.
        self.canonical_json(result)
        return result

    def canonical_json(self, value: Any) -> str:
        return _canonical_json(value)

    def canonical_bytes(self, value: Any) -> bytes:
        return self.canonical_json(value).encode("utf-8")

    def raw_hash(self, payload: bytes | bytearray | memoryview | str) -> str:
        raw = payload.encode("utf-8") if isinstance(payload, str) else bytes(payload)
        return SHA256_PREFIX + hashlib.sha256(raw).hexdigest()

    def document_hash(
        self,
        value: Any,
        *,
        schema_name: str | None = None,
    ) -> str:
        if schema_name is None:
            if not isinstance(value, Mapping):
                raise SchemaError(
                    "schema_name is required for a non-object document"
                )
            schema = value.get("schema")
            if not isinstance(schema, str) or "/" not in schema:
                raise SchemaError("document must contain a versioned schema field")
            schema_name = schema.split("/", 1)[0]
        if not isinstance(schema_name, str) or not schema_name.strip():
            raise SchemaError("schema_name must be non-empty")
        prefix = f"{self.domain}/{schema_name}".encode("utf-8")
        digest = hashlib.sha256(
            prefix + b"\x00" + self.canonical_bytes(value)
        ).hexdigest()
        return SHA256_PREFIX + digest

    def verify_document_hash(
        self,
        expected: str,
        value: Any,
        *,
        schema_name: str | None = None,
    ) -> None:
        actual = self.document_hash(value, schema_name=schema_name)
        if not hmac.compare_digest(expected, actual):
            raise HashMismatchError(
                "document hash mismatch",
                details={"expected": expected, "actual": actual},
            )


__all__ = [
    "CONTRACT_DOMAIN",
    "CanonicalCodec",
    "SHA256_PREFIX",
]
