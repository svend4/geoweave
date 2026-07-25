# EvidenceWeave

- Status: charter
- Planned repository: svend4/evidenceweave — not created yet
- Extraction wave: 3

## Назначение и граница

EvidenceWeave организует судебные и экспертные материалы как проверяемый граф
claims, источников, custody events и конкурирующих версий. Это самостоятельная
система повышенной ответственности. Она не объявляет доказательство истинным и
не заменяет процессуальные правила, эксперта или суд.

## Доменная модель

- EvidenceAsset: оригинальный файл/носитель, digest, формат и storage locator.
- CustodyEvent: получение, копирование, преобразование, доступ или передача.
- Claim и EvidenceRelation: утверждение и supports/contradicts/qualifies.
- HypothesisBranch: версия событий с явно указанными допущениями.
- DisclosureView: воспроизводимая разрешённая проекция без изменения оригинала.
- PolicyDecision: субъект, цель, основание, правило и результат доступа.

Content hash доказывает неизменность относительно известного digest, но не
достоверность содержания, автора или времени создания. Эти свойства требуют
отдельных подписей, timestamp и свидетельств.

## Решения о коде

- **Reuse:** canonical hashing, stable IDs, versioned replay, alternatives и
  EvidenceBundle concept из GeoWeave.
- **Adapt:** semantic delta/ACK, validator registry и graph comparison.
- **Rewrite:** cryptographic signatures, chain of custody, WORM storage,
  ABAC/RBAC, legal hold, redaction, disclosure export и policy audit.
- **Research:** explainable evidence fusion; AI только предлагает link/claim,
  который проходит human review.

## Инновационное ядро

Proof-carrying EvidenceDelta нельзя применить без affected claims, source hashes,
algorithm/version, verification results, actor, policy decision, base/result
hashes и подписи, когда она требуется. Redaction оформляется отдельным view и
никогда не переписывает оригинальный asset или custody log.

## Первый вертикальный MVP

1. Синтетическое или полностью анонимизированное дело.
2. Ingest файлов, hashes, custody events и immutable original storage.
3. Claim/evidence graph с поддержкой и опровержением.
4. Подписанный operation log, role/purpose access и reproducible redaction.
5. Branch comparison, provenance completeness и audit verification.
6. EvidenceBundle/case export с manifest и независимой проверкой hashes.

## Метрики, безопасность и отделение

Измеряются provenance completeness, audit/replay verification, false-link rate,
contradiction coverage, reviewer agreement, calibration и policy leak tests.
До отдельного репозитория обязательны threat model, external security review,
юрисдикционно-конкретный legal review, key-management design, retention/deletion
policy и запрет на использование прототипа для реального дела.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
