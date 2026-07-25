# KnowledgeWeave

- Status: charter
- Planned repository: svend4/knowledgeweave — not created yet
- Extraction wave: 2

## Назначение и граница

KnowledgeWeave хранит не «готовые факты», а утверждения с источниками,
временной областью, подтверждениями, опровержениями и альтернативными
трактовками. Цель — исследовательский evidence graph, а не автоматический
арбитр истины.

## Доменная модель

- SourceArtifact: документ, dataset или API response с immutable hash.
- EntityMention и ResolvedEntity: упоминание отдельно от результата склейки.
- Claim: subject, predicate, object/value, temporal scope и modality.
- EvidenceRelation: supports, contradicts, qualifies или derives-from.
- InterpretationBranch: набор допущений и совместимых claims.
- ReviewDecision: решение человека с областью применимости.

## Решения о коде

- **Reuse:** canonical hash, provenance, versioned delta/replay, alternatives и
  EvidenceBundle contract из GeoWeave.
- **Adapt:** candidate ranking/top-k, validators, gap-fill и late join.
- **Rewrite:** entity resolution, citation resolver, ontology/schema registry,
  temporal/negation semantics, graph query и belief revision.
- **Research:** probabilistic truth discovery с учётом source dependence.

AI/embedding создаёт candidate link, но не выполняет скрытое слияние сущностей
и не становится источником claim.

## Инновационное ядро

Паранепротиворечивое представление допускает четыре состояния: подтверждено,
опровергнуто, одновременно подтверждено и опровергнуто, неизвестно. Система не
удаляет противоречие и не сводит доверие к источнику к одному глобальному числу:
authority оценивается для конкретного домена, времени и типа утверждения.

## Первый вертикальный MVP

1. Ограниченный корпус с 200–1000 claims и вручную размеченными entities.
2. Импорт JSON-LD/RDF и документов с content hashes/citations.
3. Candidate entity links, symbolic keys и human merge/split workflow.
4. Claim graph с alternatives, temporal scope и contradiction witnesses.
5. Branch comparison, provenance inspector и deterministic replay.
6. Экспорт RDF-star/PROV-O совместимого представления и EvidenceBundle.

## Метрики и отделение

Измеряются entity-resolution F1, entailment/contradiction accuracy, provenance
coverage, calibration/Brier, source diversity и доля обратимых merge. До
отделения нужны SHACL/schema validation, benchmark против source echo,
политика удаления/исправления и два корпуса из разных предметных областей.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
