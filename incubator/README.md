# GeoWeave project incubator

Здесь находятся отдельные проектные темы, выросшие из общей идеи
«версионируемой карты доказательств». Это не модули картографического runtime и
не обещание универсального приложения.

| Проект | Краткое описание | Будущий репозиторий | Волна |
|---|---|---|---:|
| [HeritageWeave](heritageweave/README.md) | Реконструкция рукописей, чертежей, архивных листов и мозаик | svend4/heritageweave | 1 |
| [IncidentWeave](incidentweave/README.md) | Временная и причинная реконструкция инцидентов | svend4/incidentweave | 1 |
| [SystemWeave](systemweave/README.md) | Архитектура ПО из кода, конфигураций, трасс и логов | svend4/systemweave | 2 |
| [ArtifactWeave](artifactweave/README.md) | Сборка физических и археологических фрагментов | svend4/artifactweave | 2 |
| [TwinWeave](twinweave/README.md) | Совмещение 3D-сканов, сенсоров и цифрового двойника | svend4/twinweave | 2 |
| [KnowledgeWeave](knowledgeweave/README.md) | Граф знаний с конкурирующими версиями утверждений | svend4/knowledgeweave | 2 |
| [CADWeave](cadweave/README.md) | Низкоскоростное совместное параметрическое CAD | svend4/cadweave | 2 |
| [EvidenceWeave](evidenceweave/README.md) | Судебные и экспертные доказательства с chain of custody | svend4/evidenceweave | 3 |
| [BioWeave](bioweave/README.md) | Исследовательская сборка микроскопических изображений | svend4/bioweave | 3 |
| [WorldWeave](worldweave/README.md) | Генеративные миры с проверяемыми ограничениями | svend4/worldweave | Labs |
| [ResearchWeave](researchweave/README.md) | Воспроизводимость научных утверждений, данных, кода и экспериментов | svend4/researchweave | 2 |
| [ModelWeave](modelweave/README.md) | Lineage, evals, риски и решения о развёртывании ML-моделей | svend4/modelweave | 2 |
| [ArgumentWeave](argumentweave/README.md) | Карты аргументов, возражений и ветвящихся допущений | svend4/argumentweave | 1 |
| [SupplyWeave](supplyweave/README.md) | Прослеживаемость цепочек поставок и доказательный отзыв партий | svend4/supplyweave | 3 |
| [PolicyWeave](policyweave/README.md) | Изменения правил, controls, evidence gaps и влияние на системы | svend4/policyweave | 3 |

Подробная матрица переиспользования находится в
[архитектуре портфеля](../docs/PROJECT_PORTFOLIO.md). Общий протокол описан в
[черновике evidence-kernel](../docs/EVIDENCE_KERNEL_DRAFT.md), а порядок
выделения репозиториев — в [roadmap](../docs/REPOSITORY_ROADMAP.md). Новая тема
создаётся по [шаблону](./_template/README.md).

Текущий исполняемый результат: HeritageWeave повышен до `prototype`; его
[ограниченный синтетический vertical slice](heritageweave/spike/README.md)
проверяет геометрию, top-3 альтернативы, решение куратора и replay. Остальные
карточки пока остаются в статусе `charter`.

## Политика инкубатора

- Статус `charter` означает только проектную карточку, границы, гипотезу,
  предполагаемые метрики и план модулей.
- Статус `prototype` появляется лишь после добавления модели данных, доступного
  датасета или синтетического fixture, baseline и узкого вертикального среза.
- Проект не импортирует картографические внутренности GeoWeave.
- Общий код не копируется: до стабилизации используется contract fixture, после
  стабилизации — версионированный пакет.
- Запланированное имя репозитория не является ссылкой, пока репозиторий
  фактически не создан.
- После отделения папка остаётся карточкой совместимости и содержит ссылку на
  новый репозиторий.
