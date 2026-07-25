# SystemWeave

- Status: charter
- Planned repository: svend4/systemweave — not created yet
- Extraction wave: 2

## Назначение и граница

SystemWeave восстанавливает архитектуру программной системы из репозиториев,
SBOM, IaC, Kubernetes-манифестов, API-схем, traces и логов. Он показывает
разницу между заявленной, статически выведенной и реально наблюдаемой
архитектурой.

## Доменная модель

- SourceSnapshot: commit, artifact digest, deployment revision или trace window.
- ComponentIdentity: repository/service/package/runtime workload с alias history.
- InterfaceClaim: API, topic, table, import или network edge.
- ArchitectureHypothesis: версия графа с provenance каждого узла и ребра.
- ContractVerification: schema, policy, security и runtime observations.
- BlastRadiusDelta: изменение и доказанный/предполагаемый радиус влияния.

## Решения о коде

- **Reuse:** canonical hash, stable ID, versioned delta/replay, alternatives и
  provenance из GeoWeave.
- **Adapt:** compatibility matrix, candidate ranking, validators и сравнение
  альтернатив из meta2; ACK/gap-fill из infon для распределённого сбора.
- **Rewrite:** AST/import analysis, SBOM/IaC/OpenTelemetry adapters, schema and
  contract checks, graph queries и temporal service identity.
- **Research:** evidence-weighted architecture inference и оценка blast radius.

Геометрическая assembly здесь не используется. Layout графа является только
визуализацией и никогда не влияет на истинность dependency claim.

## Инновационное ядро

BlastRadiusDelta не просто перечисляет изменённые файлы. Он переносит цепочку
доказательств от изменения через интерфейсы к затронутым сервисам, тестам,
политикам и владельцам. Для каждого пути показывается, наблюдался ли он в
runtime, выведен статически или только объявлен конфигурацией.

## Первый вертикальный MVP

1. Два небольших polyrepo-примера и один OpenTelemetry trace dataset.
2. Импорт Git commit, Python/TypeScript imports, OpenAPI, container/SBOM и
   deployment manifests.
3. Entity resolution компонентов и versioned dependency graph.
4. Validator-ы несовместимой версии API, цикла, отсутствующего owner и
   declared-vs-observed divergence.
5. Architecture diff, provenance inspector и BlastRadiusDelta для одного PR.
6. Экспорт JSON/GraphML, EvidenceBundle и отчёта contract checks.

## Метрики и пороги отделения

Измеряются dependency precision/recall, entity-resolution F1, contract-test
pass rate, change-impact precision, число подтверждённых противоречий и время
обновления после commit. Отделение возможно после двух стеков/языков, публичной
schema plugin API, threat model для исходного кода и контрактных тестов с
будущим evidence-kernel.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
