# TwinWeave

- Status: charter
- Planned repository: svend4/twinweave — not created yet
- Extraction wave: 2

## Назначение и граница

TwinWeave совмещает 3D-сканы оборудования, проектную модель, сенсоры и историю
обслуживания в версионируемый цифровой двойник. В отличие от ArtifactWeave,
объект продолжает изменяться, а наблюдения имеют время, единицы и срок годности.

## Доменная модель

- AssetIdentity: физический объект, component hierarchy и alias history.
- CoordinateFrame: преобразование, calibration, units и uncertainty.
- ObservationEpoch: scan/sensor snapshot с source time и ingestion time.
- StateClaim: наблюдаемое, выведенное или прогнозируемое состояние.
- AlignmentHypothesis: связь scan-to-model или sensor-to-component.
- TwinBranch: согласованный граф состояния на выбранный момент.

## Решения о коде

- **Reuse:** semantic deltas, replay, stable IDs, provenance и hash-addressed
  assets из GeoWeave/infon.
- **Adapt:** validator registry, reconciliation alternatives и score calibration.
- **Rewrite:** ICP/SLAM, frame graph, unit-safe quantities, sensor fusion,
  telemetry ordering, IFC/STEP/glTF adapters и dynamic state estimation.
- **Research:** online uncertainty propagation и безопасное прогнозирование.

Ray tracer infon годится для раннего viewer, но не для геометрического ядра и
не для метрической проверки.

## Инновационное ядро

Один twin хранит три явно разделённые ветви: observed, inferred и predicted.
Каждый визуальный пиксель можно проследить до scan, sensor или model claim.
Uncertainty budget показывает вклад calibration, registration, sensor drift и
model assumptions в итоговое отклонение.

## Первый вертикальный MVP

1. Один узел оборудования, 2–5 scan epochs и поток нескольких датчиков.
2. Импорт E57/PLY/glTF и CSV/MQTT replay с единицами и calibration metadata.
3. ICP baseline, frame graph и ручные control points.
4. Versioned alignment, deviation heatmap и observed/inferred split.
5. Semantic state deltas между двумя клиентами без повторной передачи mesh.
6. EvidenceBundle с воспроизводимым состоянием на заданный timestamp.

## Метрики и отделение

Измеряются registration RMSE, state-estimation RMSE/NIS, drift-detection delay,
data freshness, constraint violations, bytes per update и replay determinism.
До отделения нужны независимый scan benchmark, unit/frame property tests,
threat model для telemetry и запрет на управление реальным оборудованием из
непроверенной ветви.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
