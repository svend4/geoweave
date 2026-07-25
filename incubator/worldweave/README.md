# WorldWeave

- Status: charter
- Planned repository: svend4/worldweave — not created yet
- Extraction wave: Labs

## Назначение и граница

WorldWeave создаёт генеративные игровые миры, в которых ограничения, источники
и история генерации проверяемы. Это лабораторный самостоятельный проект; он не
задаёт контракты производственных evidence-систем.

## Доменная модель

- WorldSeed: seed, generator/version, rule set и asset manifest.
- Entity/Region: stable identity, components и spatial ownership.
- Constraint: hard invariant или soft objective с verifier.
- GenerationClaim: почему объект создан и какие входы использованы.
- WorldBranch: replayable результат генерации/редактирования.
- ConstraintCertificate: результаты проверок и контрпример при нарушении.

## Решения о коде

- **Reuse/Adapt:** Region, SceneSpec, semantic delta, local render, replay,
  persistence и ACK/gap-fill из infon после перехода на stable IDs/hashes.
- **Reuse:** evidence history и alternatives pattern из GeoWeave.
- **Adapt:** compatibility graph и hierarchical solver contracts из meta2.
- **Rewrite:** ECS, procedural generation, rule engine, streaming/sharding,
  permissions, moderation и engine exporters.

Недоверенная scene/generator specification выполняется только в ограниченной
среде с бюджетами ресурсов; AI-генератор не может обходить hard constraints.

## Инновационное ядро

Генерация возвращает не только world state, но и ConstraintCertificate:
проверенные инварианты, версии verifier-ов, counterexamples и replay seed.
Игрок или дизайнер может ветвить мир и сравнивать, какие ограничения или
источники привели к различиям.

## Первый вертикальный MVP

1. Детерминированный 2D/простое 3D world generator с 5–10 hard constraints.
2. Stable entity IDs, versioned rules и content-addressed assets.
3. Seeded generation, certificate и deterministic replay на двух клиентах.
4. Semantic region deltas вместо видеопотока или полного scene snapshot.
5. Branch comparison и conflict inspector для двух offline edits.
6. Экспорт glTF/JSON и адаптер одного игрового engine.

## Метрики и отделение

Измеряются invariant satisfaction, replay hash equality, bytes per update,
generation latency, counterexample quality и human override rate. Проект может
отделиться из Labs после sandbox/threat model, воспроизводимости на двух
платформах, независимого rule set и отсутствия зависимости production-проектов
от его экспериментальных схем.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
