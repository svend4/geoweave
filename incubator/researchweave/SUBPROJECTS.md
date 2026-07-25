# ResearchWeave — технические подпроекты

Все модули сначала живут в одном ResearchWeave-репозитории. Отдельный сервис
или пакет появляется только при независимом runtime и втором потребителе.

## Карта зависимостей

~~~text
SourceVault -> StudyModel -> ClaimExtractor -> SynthesisEngine
     |                                              |
     +--------------> ReproCapsule ----------------+
                                                    |
                                                    v
                                               LivingReview
~~~

| Модуль | Ответственность | Общее | Доменное |
|---|---|---|---|
| SourceVault | DOI, публикации, datasets, версии и hashes | SourceArtifact, provenance, access labels | Crossref/PubMed/DataCite, лицензии, corrections/retractions |
| StudyModel | Структура исследования | Claim/Observation envelopes | дизайн исследования, cohorts, endpoints, inclusion/exclusion |
| ClaimExtractor | Точный claim-to-source span | proposal event, model/version provenance | таблицы, статистические результаты, citation context |
| ReproCapsule | Код, данные, environment и повторный запуск | content hashes, replay, verification | containers/notebooks, seeds, numerical tolerances |
| SynthesisEngine | Сравнение исследований и повторений | alternatives, confidence statements | effect sizes, heterogeneity, risk of bias |
| LivingReview | Обновляемая evidence projection | semantic delta, ACK/gap-fill | PRISMA flow, evidence grading, publication alerts |

## Что может стать самостоятельным продуктом

- SourceVault — инфраструктура научных источников, но не менеджер библиографии.
- ReproCapsule — sandboxed reproducibility runner для ResearchWeave и ModelWeave.
- LivingReview — постоянно обновляемый обзор с evidence-aware diff.
- SynthesisEngine — отдельный статистический пакет только после независимой
  проверки формул и второго предметного профиля.

## Первый порядок реализации

1. SourceVault и неизменяемые references.
2. ReproCapsule для одного notebook.
3. StudyModel и ручные claims.
4. ClaimExtractor как suggestion-only plugin.
5. SynthesisEngine и LivingReview после двух воспроизводимых studies.

AI не принимает claim и не меняет synthesis скрыто. Любое автоматическое
извлечение сохраняет source selector, model digest и reviewer decision.

## Навигация

[Карточка проекта](README.md) ·
[Черновик evidence-kernel](../../docs/EVIDENCE_KERNEL_DRAFT.md) ·
[Roadmap репозиториев](../../docs/REPOSITORY_ROADMAP.md)
