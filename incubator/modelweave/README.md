# ModelWeave

- Status: charter
- Planned repository: svend4/modelweave — not created yet
- Extraction wave: 2

## Что это за проект

ModelWeave — evidence-oriented lifecycle для ML/AI-моделей. Он связывает
модель, данные, обучение, evals, red-team findings, ограничения и решение о
развёртывании. Это не ещё один файловый model registry: он объясняет, почему
конкретная версия была или не была допущена к конкретному применению.

## Какими продуктами он может стать

- реестр lineage моделей, datasets, prompts и eval-наборов;
- система доказательного model release и approval;
- монитор drift, regressions и известных ограничений;
- red-team knowledge base с конкурирующими объяснениями failures;
- comparison board для нескольких моделей и deployment profiles;
- аудит synthetic data и влияния источников на поведение модели.

## Что переиспользовать и что создать

Упоминания других Weave-проектов ниже означают повторное использование
публичного контракта, перенос проверенного паттерна с собственной реализацией
или обмен через `EvidenceBundle`; исходный код одного продукта другим не
импортируется.
- **Reuse:** hashes, provenance, versioned deltas, alternatives и replay.
- **Adapt:** SystemWeave для окружения/зависимостей и ResearchWeave для eval
  reproducibility.
- **Rewrite:** model/dataset adapters, evaluation harness, slice analysis,
  privacy/security tests, drift monitoring и deployment policy engine.
- **New:** claim-level model card, lineage до конкретного eval result и
  машиночитаемый risk/limitation graph.

## Инновационное ядро

Proof-carrying DeploymentDelta разрешает переход версии только вместе с
идентичностью модели и данных, результатами обязательных evals, порогами,
известными regressions, областью применения, actor approval и result hash.
Изменение порога или eval-набора создаёт новую ветвь решения.

## Минимальный MVP

Сравнить две версии одной модели на двух версиях dataset, сохранить evals по
срезам, зафиксировать approval/rejection, затем симулировать regression или
drift и показать, какое доказательство стало недействительным.

Метрики: eval reproducibility, lineage completeness, regression detection,
calibration, slice coverage, approval-policy accuracy и replay hash equality.

## Техническая декомпозиция

[Технические подпроекты](SUBPROJECTS.md) описывают модули, зависимости и
возможные самостоятельные продукты.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
