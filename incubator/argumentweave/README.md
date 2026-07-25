# ArgumentWeave

- Status: charter
- Planned repository: svend4/argumentweave — not created yet
- Extraction wave: 1

## Что это за проект

ArgumentWeave извлекает и редактирует карты аргументации: claims, основания,
возражения, допущения и определения. Он не выбирает «победителя», а позволяет
увидеть, почему разные исходные допущения порождают разные выводы.

## Какими продуктами он может стать

- карта научной дискуссии по корпусу публикаций;
- рабочая среда для literature review;
- карта общественных консультаций и policy debate;
- журнал архитектурных и инженерных решений;
- учебный инструмент критического мышления;
- comparison tool для конкурирующих объяснений сложного события.

## Что переиспользовать и что создать

Упоминания других Weave-проектов ниже означают повторное использование
публичного контракта, перенос проверенного паттерна с собственной реализацией
или обмен через `EvidenceBundle`; исходный код одного продукта другим не
импортируется.
- **Reuse:** Claim/EvidenceRelation, provenance, alternatives и replay из
  KnowledgeWeave/evidence-kernel.
- **Adapt:** entity/citation resolution и branch comparison.
- **Rewrite:** argument schemes, support/attack semantics, scope/definition
  tracking, fallacy/omission validators и collaborative review.
- **New:** explicit assumption graph и минимальные наборы допущений для вывода.

AI может предложить фрагмент аргумента, но сохраняет цитату, модель, версию и
confidence; человек подтверждает границы и тип связи.

## Инновационное ядро

Branching Assumptions создаёт несколько логически явных карт из одного корпуса.
Система показывает минимальный набор допущений, определений или disputed claims,
который отличает два вывода, не скрывая опровергающие источники.

## Минимальный MVP

Импортировать 20 открытых документов, выделить 50–150 claims, вручную проверить
support/attack/qualify links, построить две assumption branches, показать
цитаты и contradiction witnesses, экспортировать Argument EvidenceBundle.

Метрики: claim/link precision, citation coverage, reviewer agreement,
assumption completeness, contradiction recall и human correction rate.

## Техническая декомпозиция

[Технические подпроекты](SUBPROJECTS.md) описывают модули, зависимости и
возможные самостоятельные продукты.

## Навигация

[Каталог инкубатора](../README.md) ·
[Архитектура портфеля](../../docs/PROJECT_PORTFOLIO.md)
