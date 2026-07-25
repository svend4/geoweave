# SupplyWeave

- Status: charter
- Planned repository: svend4/supplyweave — not created yet
- Extraction wave: 3

## Что это за проект

SupplyWeave строит версионируемый граф происхождения партий, компонентов и
операций цепочки поставок. Он помогает расследовать дефект, загрязнение,
контрафакт или разрыв поставки, не раскрывая всем участникам весь коммерчески
чувствительный граф.

## Какими продуктами он может стать

- traceability и точечный отзыв пищевых/фармацевтических партий;
- provenance критических промышленных компонентов;
- проверка происхождения и борьба с контрафактом;
- evidence graph углеродных и этических supply-chain claims;
- анализ альтернативных причин дефекта или задержки;
- supplier risk и impact simulator без уничтожения исходных событий.

## Что переиспользовать и что создать

Упоминания других Weave-проектов ниже означают повторное использование
публичного контракта, перенос проверенного паттерна с собственной реализацией
или обмен через `EvidenceBundle`; исходный код одного продукта другим не
импортируется.
- **Reuse:** custody events EvidenceWeave, causal branches IncidentWeave,
  graph/delta/replay и content hashes.
- **Adapt:** Proof-carrying delta, selective views и blast-radius analysis.
- **Rewrite:** GS1/EPCIS adapters, lot/serial identity, transformations партий,
  temporal logistics rules, partner boundaries и selective disclosure.
- **New:** privacy-preserving evidence exchange, recall policy engine и
  uncertainty для неполной трассировки.

## Инновационное ядро

Counterfactual Recall Graph вычисляет минимальный доказанный и расширенный
предосторожный радиус отзыва. Для каждой затронутой партии видны путь,
неопределённость и событие, при изменении которого партия перестала бы входить
в отзыв.

## Минимальный MVP

Смоделировать 20 партий и 5 организаций, операции split/merge/transform,
одно событие загрязнения и несколько пропусков данных; построить competing
source hypotheses, минимальный/предосторожный recall и подписанный обмен
ограниченными EvidenceBundle между двумя участниками.

Метрики: trace precision/recall, recall overreach, missed-risk rate, provenance
coverage, disclosure leakage, reconciliation latency и replay determinism.

## Техническая декомпозиция

[Технические подпроекты](SUBPROJECTS.md) описывают модули, зависимости и
возможные самостоятельные продукты.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
