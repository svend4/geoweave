# Портфель проектов GeoWeave

## Решение о границах

GeoWeave остаётся продуктом для картографической реконструкции. Направления
«помимо картографии» не добавляются как режимы одного приложения: каждое имеет
собственный источник истины, метрики, риски, форматы данных и зависимости.

В этом репозитории они живут в incubator/ как проектные карточки. После
проверки вертикального прототипа каждая карточка будет заменена ссылкой на
самостоятельный репозиторий. Это позволяет сейчас сравнивать идеи и
переиспользование, но не превращает GeoWeave в неразделимый мегапроект.

~~~text
GeoWeave
├── src/geoweave/              картографический продукт
├── docs/                      общие решения и протоколы
└── incubator/
    ├── heritageweave/         документы и архивы
    ├── artifactweave/         физические фрагменты
    ├── evidenceweave/         судебные доказательства
    ├── incidentweave/         события и причинные версии
    ├── twinweave/             сканы и цифровые двойники
    ├── systemweave/           архитектура программных систем
    ├── knowledgeweave/        конкурирующие версии фактов
    ├── cadweave/              совместное параметрическое CAD
    ├── bioweave/              исследовательская микроскопия
    ├── worldweave/            генеративные миры
    ├── researchweave/         воспроизводимые исследования
    ├── modelweave/            lineage и evals ML-моделей
    ├── supplyweave/           цепочки поставок и отзывы
    ├── argumentweave/         карты аргументации
    └── policyweave/           правила, controls и evidence gaps
~~~

## Главная общая идея

Все продукты выдают не только реконструированный результат, но и переносимый
граф доказательств:

~~~text
SourceArtifact -> Observation -> Claim -> Hypothesis -> Decision
       |               |             |          |
   content hash     provenance   alternatives  verification
~~~

Результат сопровождают стабильные ID, источники, версия алгоритма, параметры,
калиброванная уверенность, альтернативы и воспроизводимая история. Отрисованная
карта, timeline, CAD-модель, knowledge graph или 3D-сцена являются
представлениями этой модели, а не новым источником истины.

## Будущее общее ядро

Рабочее имя нейтрального пакета — evidence-kernel. Его нельзя выделять только
на основании красивой абстракции: сначала минимум три независимых проекта — геометрический, временной и
claim/argument — должны подтвердить контракт.

В ядро могут войти:

- SourceArtifact с неизменяемым content hash;
- Observation, Claim, Relation, Hypothesis и группы альтернатив;
- стабильная идентичность объектов;
- provenance: автор, время, алгоритм, версия, параметры и исходники;
- калиброванная уверенность и результаты проверок;
- снимки, ветвящийся журнал событий и детерминированный replay;
- EvidenceDelta с base_revision, base_hash, идемпотентностью и result_hash;
- интерфейсы importer, matcher, solver, verifier и exporter;
- нейтральный EvidenceBundle для обмена и архивирования.

В ядро не входят OCR, homography, ICP/SLAM, правовые правила, медицинская
обработка, CAD-операции, AST-анализ, игровые правила и конкретные UI-сцены.
Это доменный код соответствующих проектов.

## Что делать с существующим кодом

Легенда:

- **Reuse** — перенести почти без изменения после тестов и проверки лицензии;
- **Adapt** — сохранить контракт или алгоритмический паттерн, изменить модель;
- **Rewrite** — реализовать заново для нового домена;
- **Research** — новая гипотеза, требующая датасета и измерения.

### GeoWeave

| Компонент | Решение | Причина |
|---|---|---|
| canonical_json, canonical_hash, сериализация | **Reuse** | Доменно-независимый детерминизм |
| MapDelta, SceneStore, replay | **Adapt** | Механика пригодна, но Feature и линейная история слишком картографичны |
| stable ID, provenance, confidence, alternatives | **Reuse/Adapt** | Это основа семейства |
| matching.py и mutual top-k | **Adapt** | Паттерн общий, признаки и калибровка доменные |
| assembly.py | **Rewrite** | Ограничения 2D-размещения не универсальны |
| MapFragment, BoundarySignature, MapSceneSpec | **Rewrite** | Не должны становиться псевдоуниверсальными классами |
| scene.py, GeoJSON, CRS и SVG-карта | Оставить в GeoWeave | Это картографическая специализация |
| API и web viewer | **Adapt** | Можно повторить оболочку, но read-модели и действия различаются |

### meta2

Прямо полезны только проверяемые математические части и паттерны:

- segmentation/contour preprocessing, keypoints, DLT/RANSAC homography —
  прежде всего для HeritageWeave и BioWeave;
- compatibility graph, mutual top-k, greedy baseline и beam search как
  сравнимые baseline-алгоритмы;
- раздельные каналы признаков и UI сравнения альтернатив.

Обязательно переписать или исправить:

- identity: локальный edge_id нельзя считать глобальным;
- признаки должны считаться отдельно для каждого края;
- B_virtual нельзя использовать как фактическую геометрию;
- rank-based объединение score требует замены калиброванной моделью;
- solvers должны работать с доменными ограничениями и сохранять объяснение;
- gamma_optimizer не входит ни в один MVP до исправления objective и
  независимого benchmark.

### infon

Полезны концепции «meaning, not pixels», локального рендеринга,
keyframe + semantic delta, ACK/gap-fill, позднего подключения, replay и
content-addressed assets.

Схему SceneDelta нельзя переносить без изменений: адресация по позиции массива
заменяется стабильными ID, добавляются базовая ревизия, хеш, идемпотентность,
provenance и проверка результата. Ray tracer и симуляция полезны WorldWeave или
раннему TwinWeave, но не общему ядру. Video, voice и Q6/hexagrams не являются
зависимостями портфеля.

Прямое копирование кода из meta2 или infon допускается только после проверки
лицензии конкретного файла и сохранения attribution. Если лицензия неоднозначна,
переносится идея и пишется новая реализация с собственными тестами.

## Матрица проектов

| Проект | Что адаптируется | Что пишется заново | Инновационное ядро | Волна |
|---|---|---|---|---:|
| HeritageWeave | 2D matching, homography, top-k, evidence UI | IIIF/OCR, reading order, бумага/чернила/старение | Обратимая многоверсионная реставрация с независимыми каналами доказательств | 1 |
| IncidentWeave | evidence graph, delta/replay, альтернативы | clock-drift, entity resolution, causal DAG | Одновременный replay наблюдений и конкурирующих root-cause сценариев | 1 |
| SystemWeave | graph, provenance, validators, timeline | AST, SBOM, IaC, OpenTelemetry, contract analysis | BlastRadiusDelta с доказательствами влияния изменения | 2 |
| ArtifactWeave | candidate graph, solver contracts, provenance | 3D fracture descriptors, SE(3), ICP, collision physics | Counterfactual fit: стык проверяется геометрией, материалом и физикой | 2 |
| TwinWeave | semantic deltas, 3D evidence relations, history | point clouds, SLAM/ICP, sensor fusion, units | Двойник хранит наблюдаемое, предполагаемое и прогнозируемое как разные ветви | 2 |
| KnowledgeWeave | почти весь evidence contract | entity resolution, RDF-star/PROV-O, belief revision | Паранепротиворечивый граф без принудительного выбора одной «истины» | 2 |
| CADWeave | stable IDs, replay, low-bandwidth delivery | B-Rep/NURBS, constraints, exact units, merge | IntentDelta: передаётся операция и её ограничения, а не mesh-diff | 2 |
| EvidenceWeave | provenance, bundles, branches, immutable log | подписи, chain of custody, ABAC/RBAC, redaction, WORM | Proof-carrying delta, неприменимая без основания и политики доступа | 3 |
| BioWeave | image registration, confidence, verification | OME-TIFF/DICOM, channels/stains, biomedical QC | Цепочка преобразований сохраняет неопределённость каждого шага | 3 |
| WorldWeave | SceneSpec, semantic delta, local render, replay | ECS, procedural rules, engine exporters | Генерация выдаёт сертификат соблюдения ограничений и воспроизводимый seed | Labs |
| ResearchWeave | evidence lineage, replay, ветви повторений | workflow sandbox, DOI/ORCID, statistics, research package | Replayable Claim связывает утверждение с исполняемым протоколом и точными данными | 2 |
| ModelWeave | provenance, eval replay, SystemWeave lineage | model/dataset adapters, eval harness, drift/risk policy | Proof-carrying DeploymentDelta блокирует выпуск без требуемых доказательств | 2 |
| ArgumentWeave | claims, citations, alternatives, branch comparison | argument schemes, assumption graph, review UI | Минимальные наборы допущений объясняют различие выводов | 1 |
| SupplyWeave | custody, causal branches, blast-radius analysis | EPCIS/GS1, lot transforms, disclosure, recall policy | Counterfactual Recall Graph разделяет доказанный и предосторожный отзыв | 3 |
| PolicyWeave | provenance, system impact, competing interpretations | temporal jurisdiction, controls, exceptions, evidence freshness | PolicyDelta переносит затронутые controls и evidence gaps | 3 |

## Волны разработки

1. **Wave 1 — проверка общего контракта.** HeritageWeave проверяет изображения,
   IncidentWeave — время и причинность, ArgumentWeave — claims и связи
   поддержки/возражения. Вместе с GeoWeave эти домены проверяют геометрию,
   время и аргументацию.
2. **Wave 2 — специализированные движки.** ArtifactWeave, TwinWeave,
   KnowledgeWeave и CADWeave добавляют 3D, знания и совместную геометрию;
   SystemWeave, ResearchWeave и ModelWeave проверяют программные графы,
   воспроизводимость и model governance.
3. **Wave 3 — повышенная ответственность и межорганизационные данные.**
   EvidenceWeave, BioWeave, SupplyWeave и PolicyWeave начинаются только после
   threat model, политики данных и независимой предметной валидации.
4. **Labs.** WorldWeave развивается отдельно и не определяет производственные
   контракты семейства.

## Когда выделять репозиторий

Проект отделяется, когда одновременно выполнены условия:

1. Есть самостоятельный пользователь и сквозной сценарий от импорта до
   проверяемого результата.
2. Есть минимум два реалистичных датасета, ground truth или экспертный
   протокол, baseline и пороги приёмки.
3. Доменный код использует опубликованный контракт, а не импортирует внутренние
   модули GeoWeave.
4. Схемы, миграции, лицензии данных и кода определены явно.
5. Есть отдельные CI, threat model, roadmap, release cadence и maintainer.
6. Доменная логика стала существенно больше адаптера к общему ядру.

При отделении сохраняется история папки, добавляются contract-тесты, а
инкубаторная карточка остаётся в GeoWeave как короткое описание, ссылка на
новый репозиторий, совместимые версии протокола и статус интеграции.

Код между репозиториями не копируется. После появления трёх подтверждённых
потребителей общий код публикуется как версионированный evidence-kernel, а
проекты зависят только от его публичных схем и интерфейсов.

## Дополнительные проекты, переведённые в charter

Пять первоначальных backlog-идей теперь имеют собственные минимальные проектные
карточки и входят в основной каталог:

- [ResearchWeave](../incubator/researchweave/README.md) — воспроизводимые
  научные claims, протоколы, datasets, код и результаты повторений;
- [ModelWeave](../incubator/modelweave/README.md) — lineage, evals, риски,
  regressions и решения о развёртывании ML-моделей;
- [ArgumentWeave](../incubator/argumentweave/README.md) — карты утверждений,
  возражений, цитат и ветвящихся допущений;
- [SupplyWeave](../incubator/supplyweave/README.md) — прослеживаемость партий,
  конкурирующие причины дефекта и доказательный радиус отзыва;
- [PolicyWeave](../incubator/policyweave/README.md) — версии правил, controls,
  исключения, затронутые системы и evidence gaps.

Папка означает статус charter, а не готовый runtime. До реализации каждому
проекту всё ещё нужны владелец, первый dataset, baseline и измеримый порог
приёмки.

## Запрещённые сокращения

- Не создавать один класс UniversalFragment для документов, событий, CAD и
  биомедицины.
- Не смешивать confidence разных каналов простым средним без калибровки.
- Не удалять проигравшие альтернативы после выбора основной версии.
- Не считать AI-вывод источником истины: он создаёт гипотезу с моделью, версией
  и исходными данными.
- Не объявлять готовность по синтетическому demo без независимого датасета.
- Не публиковать будущие GitHub URL до фактического создания репозитория.
