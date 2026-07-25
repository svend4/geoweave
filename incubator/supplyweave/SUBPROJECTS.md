# SupplyWeave — технические подпроекты

SupplyWeave не начинается с blockchain. Первая версия использует стабильные
идентификаторы, EPCIS-подобные события, signatures, доверенных участников и
проверяемый replay.

## Карта зависимостей

~~~text
IdentityRegistry -> EventGateway -> CustodyGraph -> RiskPropagation
                                          |              |
                                          v              v
                                  RecallOrchestrator <- ScenarioOptimizer
~~~

| Модуль | Ответственность | Общее | Доменное |
|---|---|---|---|
| IdentityRegistry | Товары, партии, организации и места | stable typed IDs | GTIN/GLN/SSCC, lot/serial, BOM |
| EventGateway | Идемпотентный приём событий | ACK/gap-fill, hashes, provenance | EPCIS/EDI, IoT/customs events |
| CustodyGraph | Владение и преобразования партий | evidence graph, replay | split/merge/transform, Incoterms |
| RiskPropagation | Распространение дефекта или дефицита | graph deltas, contradiction records | lead time, capacity, supplier tiers |
| ScenarioOptimizer | Альтернативные маршруты и планы | branches, solver contract | inventory/routing/production constraints |
| RecallOrchestrator | Затронутые партии и действия | signed decisions, causal replay | quarantine, recall rules и notices |

## Что может стать самостоятельным продуктом

- EventGateway — интеграционный сервис EPCIS/EDI.
- RecallOrchestrator — отраслевой продукт для food/pharma/industry profiles.
- Selective Disclosure Gateway — межорганизационный обмен ограниченными bundles.
- RiskPropagation и ScenarioOptimizer не разделяются до появления разных
  пользователей и независимо проверяемых objectives.

## Первый порядок реализации

IdentityRegistry -> EventGateway -> CustodyGraph -> RecallOrchestrator на
синтетической цепочке. RiskPropagation и optimizer добавляются после точного
baseline trace/recall. Missing event остаётся uncertainty gap и не
восстанавливается как факт без evidence.

## Навигация

[Карточка проекта](README.md) ·
[Черновик evidence-kernel](../../docs/EVIDENCE_KERNEL_DRAFT.md) ·
[Roadmap репозиториев](../../docs/REPOSITORY_ROADMAP.md)
