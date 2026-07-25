# IncidentWeave

- Status: charter
- Planned repository: svend4/incidentweave — not created yet
- Extraction wave: 1

## Назначение и граница

IncidentWeave строит проверяемую временную и причинную реконструкцию инцидента
из логов, traces, метрик, фотографий, сообщений и телеметрии. Он отличает
наблюдаемую последовательность от предполагаемой причины и не выдаёт
корреляцию за причинность.

## Доменная модель

- SourceStream: система-источник, clock domain, retention и hash/подпись.
- EventObservation: исходное и нормализованное время, интервал ошибки, entity.
- TemporalClaim: before/after/concurrent с основанием и confidence.
- CausalClaim: возможное влияние, механизм, контрфактическая проверка.
- ScenarioBranch: непротиворечивый partial-order DAG одной версии инцидента.
- ContradictionWitness: минимальный набор событий, нарушающий ограничение.

## Решения о коде

- **Reuse:** canonical hash, immutable asset references, event log, replay и
  idempotent delivery из GeoWeave/infon.
- **Adapt:** candidate graph, top-k alternatives, validator registry и сравнение
  сборок из GeoWeave/meta2.
- **Rewrite:** clock-skew/drift estimation, deduplication, entity resolution,
  temporal interval algebra и causal DAG solver.
- **Research:** причинный score и counterfactual validation; learned extractor
  может только предлагать claim с версией модели и исходными событиями.

Линейный MapDelta становится EvidenceDelta над событиями и claim-ами, а история
ветвится: исправление часов не должно стирать ранее рассмотренную версию.

## Инновационное ядро

Dual replay синхронно показывает:

1. что действительно наблюдали источники;
2. как каждая конкурирующая root-cause версия объясняет эти наблюдения.

Time-warp model хранит поправку и дрейф отдельно для каждого clock domain.
Любой causal edge содержит механизм, supporting evidence, opposing evidence и
статус человеческой проверки.

## Первый вертикальный MVP

1. Импорт OpenTelemetry traces, JSON logs и одной ленты сообщений.
2. Нормализация схем, content hashes, entity resolution и оценка clock drift.
3. Temporal candidate graph и partial-order solver с hard/soft constraints.
4. Три сценария: observed-only, best-supported и reviewer-selected.
5. Timeline, causal graph, contradiction witnesses и revision replay.
6. Экспорт EvidenceBundle и машиночитаемого incident report.

## Метрики, безопасность и отделение

Измеряются event-link F1, temporal MAE, causal-edge precision, contradiction
coverage, critical-path stability и time-to-triage. До отделения нужны два
анонимизированных инцидента с ground truth, модель доступа, политика удаления
секретов/PII и тест, доказывающий, что исправление clock model воспроизводимо,
а исходные timestamps не меняются.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
