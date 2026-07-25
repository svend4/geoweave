# ResearchWeave

- Status: charter
- Planned repository: svend4/researchweave — not created yet
- Extraction wave: 2

## Что это за проект

ResearchWeave связывает научное утверждение с публикацией, протоколом,
исходными данными, кодом, вычислительной средой и результатами повторений.
Главный результат — не просто PDF или notebook, а проверяемая история того,
каким способом был получен конкретный вывод.

## Какими продуктами он может стать

- реестр воспроизводимости статей и вычислительных экспериментов;
- лабораторный журнал с версиями протоколов и образцов;
- система сравнения оригинального исследования и независимых повторений;
- evidence layer для systematic review и meta-analysis;
- архив отрицательных результатов и неудачных попыток воспроизведения;
- средство публикации исполняемого research package.

## Что переиспользовать и что создать

Упоминания других Weave-проектов ниже означают повторное использование
публичного контракта, перенос проверенного паттерна с собственной реализацией
или обмен через `EvidenceBundle`; исходный код одного продукта другим не
импортируется.
- **Reuse:** stable IDs, content hashes, provenance, alternatives, EvidenceDelta
  и replay из общего evidence-подхода.
- **Adapt:** ветви гипотез KnowledgeWeave и воспроизведение среды SystemWeave.
- **Rewrite:** DOI/ORCID/ROR adapters, workflow runner, statistical validation,
  dataset licensing, specimen/sample lineage и citation resolution.
- **New:** sandboxed execution, RO-Crate-like package, environment lock и
  различение reported result, reproduced result и reviewer decision.

## Инновационное ядро

Replayable Claim: каждое научное утверждение связано с исполняемым протоколом,
точной версией данных и среды. Повторение не перезаписывает оригинал, а создаёт
новую evidence branch с измеренным расхождением и возможным объяснением.

## Минимальный MVP

Импортировать одну открытую статью, dataset и notebook; воспроизвести вычисление
в изолированной среде; сравнить ключевую таблицу/метрику; показать lineage,
расхождения и две версии claim; экспортировать Research EvidenceBundle.

Метрики: replay success, hash equality входов, numerical tolerance, provenance
coverage, environment build time и доля шагов, требующих ручного уточнения.

## Техническая декомпозиция

[Технические подпроекты](SUBPROJECTS.md) описывают модули, зависимости и
возможные самостоятельные продукты.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
