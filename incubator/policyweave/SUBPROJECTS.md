# PolicyWeave — технические подпроекты

PolicyWeave не выдаёт юридическое заключение. Он хранит версии, интерпретации,
связи с controls и evidence, оставляя окончательное решение человеку.

## Карта зависимостей

~~~text
PolicySource -> NormGraph -> ApplicabilityEngine ----+
                    |                                 |
                    +-------> ImpactGraph ------------+-> ScenarioLab
                    |                                 |
                    +---------------------------------+-> DeliberationLedger
~~~

| Модуль | Ответственность | Общее | Доменное |
|---|---|---|---|
| PolicySource | Тексты, редакции и даты действия | SourceArtifact, version replay | jurisdiction, hierarchy, legal citations |
| NormGraph | Обязанности, запреты, права, исключения | Claim/evidence relations | deontic rules, definitions, overrides |
| ApplicabilityEngine | Применимые нормы для контекста | deterministic projection | dates, thresholds, exemptions, jurisdiction |
| ImpactGraph | Затронутые systems/groups и evidence gaps | BlastRadiusDelta pattern | control mappings, distributional impacts |
| ScenarioLab | Сравнение вариантов политики | alternative branches | fiscal/social/environmental assumptions |
| DeliberationLedger | Comments, amendments и решения | signed actor events, argument links | consultation/amendment/approval workflow |

## Что может стать самостоятельным продуктом

- Regulatory Change Monitor с semantic PolicyDelta.
- Control Mapping Workspace для нескольких стандартов.
- Evidence Freshness Monitor для аудита.
- Consultation/Amendment Ledger для публичного процесса.

## Первый порядок реализации

PolicySource -> ручной NormGraph -> PolicyDelta -> ImpactGraph для одного
открытого стандарта. ApplicabilityEngine требует jurisdiction profile;
ScenarioLab — независимой модели и uncertainty; DeliberationLedger добавляется
после базовой проверки версий. Входы ResearchWeave/ArgumentWeave принимаются
только как EvidenceBundle, без импорта их кода.

## Навигация

[Карточка проекта](README.md) ·
[Черновик evidence-kernel](../../docs/EVIDENCE_KERNEL_DRAFT.md) ·
[Roadmap репозиториев](../../docs/REPOSITORY_ROADMAP.md)
