# CADWeave

- Status: charter
- Planned repository: svend4/cadweave — not created yet
- Extraction wave: 2

## Назначение и граница

CADWeave — низкоскоростная совместная доска параметрического проектирования.
Клиенты передают намерение и ограничения, а геометрию детерминированно строят
локально. Это отдельный CAD-проект, а не 3D-режим GeoWeave.

## Доменная модель

- DesignDocument: units, kernel version и immutable imported assets.
- FeatureNode: sketch, constraint, extrusion, fillet или boolean operation.
- GeometryReference: стабильная topological identity, а не индекс face/edge.
- IntentDelta: операция, preconditions, dependencies, author и inverse intent.
- ConstraintConflict: минимальный несовместимый subgraph.
- DesignBranch: воспроизводимое feature tree состояние.

## Решения о коде

- **Reuse:** stable IDs, canonical hashing, optimistic revision, idempotent
  delta/replay и ACK/gap-fill из GeoWeave/infon.
- **Adapt:** keyframe + semantic P-frame policy и alternative branch UI.
- **Rewrite:** exact geometry kernel, B-Rep/NURBS, constraint solver, persistent
  naming, units/tolerances, STEP import/export и merge semantics.
- **Research:** intent-aware merge и conflict isolation.

Mesh-diff не является источником истины. Полноценный multi-author CRDT не входит
в первую версию: сначала branch + deterministic merge и явный conflict.

## Инновационное ядро

IntentDelta передаёт «выдавить профиль на 12 mm» вместе с зависимостями и
ограничениями, а не миллионы изменившихся вершин. При конфликте система
вычисляет минимальный затронутый constraint subgraph и сохраняет обе ветви,
вместо last-write-wins над геометрией.

## Первый вертикальный MVP

1. Sketches, dimensional constraints, extrusion и boolean union/subtract.
2. Два клиента одной версии deterministic geometry kernel.
3. Initial snapshot один раз, затем signed/hashed IntentDelta.
4. Offline branch, reconnect, deterministic merge и conflict inspector.
5. Локальная регенерация, history scrubber и inverse operation.
6. STEP/glTF preview и EvidenceBundle/operation log export.

## Метрики и отделение

Измеряются replay hash equality, constraint residual, bytes per operation,
merge success rate, conflict precision, regeneration latency и remaining DOF.
До отделения нужны property tests единиц/допусков, одинаковый результат на двух
платформах, threat model недоверенных операций и отдельная лицензия CAD-kernel.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
