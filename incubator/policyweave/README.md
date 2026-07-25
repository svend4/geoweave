# PolicyWeave

- Status: charter
- Planned repository: svend4/policyweave — not created yet
- Extraction wave: 3

## Что это за проект

PolicyWeave связывает версии законов, стандартов и внутренних правил с
controls, системами, исключениями и доказательствами исполнения. Он показывает
изменения и пробелы, но не заменяет юридическую интерпретацию и не является
автоматическим подтверждением соответствия.

## Какими продуктами он может стать

- regulatory change impact analysis;
- mapping нескольких стандартов на единый control graph;
- evidence-backed compliance workspace;
- управление исключениями, сроками и compensating controls;
- проверка policy-as-code относительно текстового основания;
- versioned audit preparation и gap analysis.

## Что переиспользовать и что создать

Упоминания других Weave-проектов ниже означают повторное использование
публичного контракта, перенос проверенного паттерна с собственной реализацией
или обмен через `EvidenceBundle`; исходный код одного продукта другим не
импортируется.
- **Reuse:** provenance/custody EvidenceWeave, SystemWeave graph и
  BlastRadiusDelta, alternatives и immutable replay.
- **Adapt:** ArgumentWeave для интерпретаций и KnowledgeWeave для temporal claims.
- **Rewrite:** jurisdiction/effective-date model, policy parser, control mapping,
  exception workflow, evidence freshness и access policy.
- **New:** машиночитаемая связь rule -> control -> system -> evidence -> review.

## Инновационное ядро

PolicyDelta переносит не только изменённый текст, но и список затронутых
controls, систем, исключений и evidence gaps с объяснимыми путями. Несколько
юридических интерпретаций сохраняются как ветви до человеческого решения.

## Минимальный MVP

Взять две версии одного открытого стандарта/политики, 20–50 controls и
синтетический system inventory; построить semantic diff, затронутые controls,
просроченные evidence и reviewer decisions; экспортировать auditable package.

Метрики: change-impact precision/recall, mapping coverage, evidence freshness,
false-compliance rate, reviewer agreement и полнота provenance. До реального
применения необходимы domain/legal review, threat model и jurisdiction profile.

## Техническая декомпозиция

[Технические подпроекты](SUBPROJECTS.md) описывают модули, зависимости и
возможные самостоятельные продукты.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
