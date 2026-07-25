# ModelWeave — технические подпроекты

ModelWeave хранит evidence о модели, а не сами большие checkpoints внутри
kernel. Артефакты находятся в content-addressed storage и адресуются digest.

## Карта зависимостей

~~~text
ArtifactRegistry -> LineageGraph --------+
       |                                  v
       +-----------> EvalLedger -> BehaviorDelta -> ReleaseGate
                              |                         |
                              +-------------------------+-> RouteLab
~~~

| Модуль | Ответственность | Общее | Доменное |
|---|---|---|---|
| ArtifactRegistry | Веса, adapters, prompts, tokenizer и runtime | ArtifactRef, hashes, immutable versions | ONNX/Safetensors, quantization, checkpoint formats |
| LineageGraph | Train/fine-tune/distill/merge ancestry | provenance DAG | datasets, hyperparameters, training runs |
| EvalLedger | Неизменяемые eval results | Observation, VerificationResult, replay | benchmarks, slices, leakage, latency/cost |
| BehaviorDelta | Семантическое различие версий | EvidenceDelta envelope | regressions, capabilities, safety shifts, output distributions |
| ReleaseGate | Проверяемое решение о выпуске | PolicyDecision, signatures | thresholds, red-team suites, model-card requirements |
| RouteLab | Выбор модели для профиля задачи | local projection, alternatives | quality/cost/latency routing, ensemble calibration |

## Что может стать самостоятельным продуктом

- EvalLedger — общий eval service после подтверждения ResearchWeave.
- BehaviorDelta — comparison engine для моделей и prompt/application profiles.
- ReleaseGate — policy-controlled model registry без функций обучения.
- RouteLab — отдельный optimizer только с независимой calibration моделью.

## Первый порядок реализации

ArtifactRegistry -> EvalLedger -> BehaviorDelta -> ReleaseGate. LineageGraph
добавляется параллельно; RouteLab откладывается до реальных deployment данных.
Proof-carrying DeploymentDelta подписывает решение, но не объявляет модель
«безопасной вообще»: область применения и loss profile обязательны.

## Навигация

[Карточка проекта](README.md) ·
[Черновик evidence-kernel](../../docs/EVIDENCE_KERNEL_DRAFT.md) ·
[Roadmap репозиториев](../../docs/REPOSITORY_ROADMAP.md)
