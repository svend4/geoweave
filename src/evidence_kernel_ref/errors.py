"""Typed errors used by the experimental evidence-kernel reference."""

from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping


class EvidenceKernelError(ValueError):
    """Base error with a stable, language-neutral conformance code."""

    code = "E_EVIDENCE"

    def __init__(
        self,
        message: str,
        *,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.details = deepcopy(dict(details or {}))

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": str(self),
            "details": deepcopy(self.details),
        }


class SchemaError(EvidenceKernelError):
    code = "E_SCHEMA"


class CanonicalizationError(EvidenceKernelError):
    code = "E_CANONICAL"


class HashMismatchError(EvidenceKernelError):
    code = "E_HASH"


class StaleBaseError(EvidenceKernelError):
    code = "E_STALE_BASE"


class DeltaIdReuseError(EvidenceKernelError):
    code = "E_DELTA_ID_REUSE"


class ReferenceError(EvidenceKernelError):
    code = "E_REFERENCE"


class AuthorizationError(EvidenceKernelError):
    code = "E_AUTHORIZATION"


class CalibrationError(EvidenceKernelError):
    code = "E_CALIBRATION"


class SecurityDowngradeError(EvidenceKernelError):
    code = "E_SECURITY_DOWNGRADE"


class ReplayResultError(EvidenceKernelError):
    code = "E_REPLAY_RESULT"


class MergeConflictError(EvidenceKernelError):
    code = "E_MERGE_CONFLICT"


__all__ = [
    "AuthorizationError",
    "CalibrationError",
    "CanonicalizationError",
    "DeltaIdReuseError",
    "EvidenceKernelError",
    "HashMismatchError",
    "MergeConflictError",
    "ReferenceError",
    "ReplayResultError",
    "SchemaError",
    "SecurityDowngradeError",
    "StaleBaseError",
]
