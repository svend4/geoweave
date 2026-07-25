# Canonicalization and hashing v0.1

## JSON object hashes

1. Decode UTF-8 JSON and reject duplicate keys.
2. Reject NaN, infinity and values not representable by the declared schema.
3. Serialize with RFC 8785 JSON Canonicalization Scheme (JCS).
4. Form the domain string:

~~~text
evidence-contracts/0.1/<schema-name>
~~~

5. Hash these bytes:

~~~text
UTF8(domain-string) || 0x00 || UTF8(JCS(document))
~~~

6. Encode as lowercase sha256:<64 hexadecimal characters>.

The zero byte is a separator and is part of the hashed data. The schema-name is
the value before the slash in the document schema field, for example claim or
evidence-snapshot. Schema migrations create new hashes.

## Binary source hashes

SourceArtifact.content_hash is SHA-256 over the exact source bytes without the
JSON domain prefix. Metadata about those bytes is hashed separately as the
SourceArtifact object version.

## Unsigned EvidenceDelta fingerprint

Delta idempotency uses the normal `evidence-delta` domain string. Before
canonicalization, the top-level `signature` member is removed completely; it is
not replaced with `null`. The fingerprint is therefore:

~~~text
SHA256(
  UTF8("evidence-contracts/0.1/evidence-delta")
  || 0x00
  || UTF8(JCS(delta-without-signature-member))
)
~~~

Changing only the detached signature does not change this idempotency
fingerprint. The store separately protects the exact stored delta bytes.

## Numbers, units and time

- Signed/canonical JSON forbids NaN and infinity.
- Critical decimal measurements may use decimal strings to avoid binary-float
  disagreement; the schema records the unit separately.
- Numbers with different units are not semantically equal.
- Normalized timestamps use RFC 3339 UTC; original time, clock domain and
  uncertainty remain explicit fields.
- -0 is canonicalized according to RFC 8785 and must not be used to encode a
  domain distinction.

## Identifiers

logical_id remains stable across versions. version_id is the domain-separated
canonical object digest. delta_id is an idempotency identity bound to one
canonical unsigned delta; reuse with different content is rejected.

## Signatures

A signature covers the canonical unsigned envelope hash and its referenced root
hashes. Signature verification and authorization are separate operations.
Content hash alone does not establish author, authenticity or admissibility.

The fixtures/canonical-json directory contains expected canonical strings and
hashes that every implementation must reproduce exactly.
