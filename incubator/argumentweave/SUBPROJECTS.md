# ArgumentWeave — технические подпроекты

Вычисленный статус аргумента является проекцией выбранной логики и набора
допущений, а не универсальной истиной.

## Карта зависимостей

~~~text
PropositionRegistry -> EvidenceBinder -> ArgumentGraph
                                         |          |
                                         v          v
                                  DialogueEngine  SemanticsSolver
                                         |          |
                                         +----+-----+
                                              v
                                      ExplanationReplay
~~~

| Модуль | Ответственность | Общее | Доменное |
|---|---|---|---|
| PropositionRegistry | Тезисы, определения и версии | Claim identity, supersession | logical form, terminology, quantifiers |
| EvidenceBinder | Claim-to-source binding | provenance, selectors, confidence | relevance, quotation context, burden rules |
| ArgumentGraph | support/attack/rebuttal/undercut | versioned relations, branches | warrants, schemes, fallacy diagnostics |
| DialogueEngine | Ходы и обязательства участников | actor events, replay, signatures | dialogue protocols, burden of proof |
| SemanticsSolver | Принимаемые множества аргументов | deterministic solver port | Dung/defeasible/paraconsistent semantics |
| ExplanationReplay | Почему статус изменился | history, alternative comparison | minimal justification/counterargument paths |

## Что может стать самостоятельным продуктом

- Literature Argument Mapper для научных корпусов.
- Decision Record Graph для инженерных и архитектурных решений.
- Deliberation Workspace для консультаций и обсуждения политики.
- SemanticsSolver как библиотека только после поддержки нескольких приложений.

## Первый порядок реализации

Ручной PropositionRegistry и EvidenceBinder -> ArgumentGraph -> один
SemanticsSolver -> ExplanationReplay. AI extractor добавляется позже и создаёт
только proposals. DialogueEngine нужен после подтверждения одиночного workflow.

## Навигация

[Карточка проекта](README.md) ·
[Черновик evidence-kernel](../../docs/EVIDENCE_KERNEL_DRAFT.md) ·
[Roadmap репозиториев](../../docs/REPOSITORY_ROADMAP.md)
