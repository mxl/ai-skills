# Проверяемое сведение транскриптов и проектная терминология

Status: ready-for-agent

Спецификация опубликована в локальном Markdown-трекере репозитория. Публикация спецификации не разрешает публикацию встреч, применение новых словарных правил, скачивание моделей или запуск ASR. Запрос на реализацию дан отдельно через `$implement`.

## Problem Statement

Пользователь объединяет русскоязычные транскрипты одной встречи из Granola, Amanu и локального ASR записей OBS. Источники отличаются покрытием, сегментацией, порядком реплик, распознаванием терминов и атрибуцией говорящих. Непонятное слово часто является настоящей аббревиатурой, сленгом или внутренним термином, а не бессмысленным фрагментом, который можно удалить.

Точное происхождение включённых фраз не доказывает полноту, корректность выравнивания, отсутствие искусственных стыков и обоснованность выбора источника. Причины выбора и альтернативы не должны теряться между подготовкой и публикацией. Свободная LLM-коррекция и глобальные словарные замены способны испортить настоящую речь, даже сделав её внешне более гладкой.

Нужен воспроизводимый процесс, сохраняющий дословную речь, предпочитающий пригодный текст Granola, исправляющий проектные термины только по утверждённым контекстным правилам и выпускающий весь пакет после одного общего согласования.

## Solution

Разделить процесс на получение неизменяемых источников, выравнивание и учёт покрытия, выбор исходных фрагментов, контролируемую терминологическую коррекцию, независимый аудит и утверждаемую публикацию.

Основной режим — extractive-only: непрерывные фразы переносятся из соответствующих мест источников. Согласованное исключение — утверждённая лексическая замена с проверенными условиями. Текст собирает детерминированный код; LLM предлагает идентификаторы фрагментов и правил, но не переписывает речь свободно.

Неясное распознавание сохраняется буквально без редакторских маркеров. Предупреждения, альтернативы, доказательства, причины исключений и проверки находятся вне речи. Пригодная Granola имеет приоритет; утверждённый словарь может исправлять и её. Неустановленная принадлежность фрагмента к встрече — отдельный вопрос, а не лексическая неясность.

Накопительный словарь проекта разделяет термины, настоящие aliases, наблюдавшиеся ошибки ASR, утверждённые правила и конкретные применения. Новые правила утверждает пользователь одним пакетом. Опциональное локальное повторное ASR создаёт новый источник, а не перезаписывает прежний.

## User Stories

1. As a user, I want one reconciled transcript from multiple sources, so that I do not have to compare separate files manually.
2. As a user, I want usable Granola wording to take priority, so that reconciliation follows my source preference.
3. As a user, I want verbatim speech rather than literary rewriting, so that the result remains a transcript instead of a paraphrase.
4. As a user, I want genuine repetitions, hesitations, slang, unfinished sentences and foreign-language speech preserved, so that unusual speech is not mistaken for an ASR defect.
5. As a user, I want editorial insertions prohibited in speech, so that the agent's uncertainty is not presented as something spoken.
6. As a user, I want unintelligible recognition retained literally without markers, so that publication does not require invented wording.
7. As a user, I want genuinely missing speech recovered from other sources, so that Granola priority does not cause content loss.
8. As a user, I want real repetitions distinguished from reconciliation duplicates, so that speech is neither lost nor duplicated.
9. As a user, I want reasons and locators for excluded passages, so that substantive speech cannot disappear silently.
10. As a user, I want mixed recordings and post-farewell continuations reviewed separately, so that another conversation is not attached automatically.
11. As a user, I want an immutable source and precise coordinates for every selected phrase, so that its provenance is verifiable.
12. As a user, I want source preference distinguished from audio verification, so that Granola priority is not represented as proven acoustic accuracy.
13. As a user, I want a persistent project-scoped terminology dictionary, so that confirmed knowledge can benefit later imports.
14. As a user, I want legitimate aliases distinguished from ASR errors, so that spoken slang is not automatically replaced with an official name.
15. As a user, I want to approve dictionary spellings absent from the meeting's transcripts, so that recurring domain-term errors can be corrected under an explicit exception.
16. As a user, I want acronyms retained without expansion, so that the dictionary does not add unspoken definitions.
17. As a user, I want rule scopes, context conditions and counterexamples, so that one acronym is not replaced globally across unrelated teams.
18. As a user, I want new dictionary rules presented as one approval batch, so that I am not asked about every word in separate conversations.
19. As a user, I want uncertain substitutions declined, so that frequency and phonetic similarity are not treated as sufficient evidence.
20. As a user, I want each rule application logged and revocable, so that consequences of a bad rule can be found and corrected.
21. As a user, I want project documents and rosters to establish spelling rather than prove utterance identity, so that background knowledge does not substitute for speech evidence.
22. As a user, I want optional local ASR of approved excerpts, so that new candidate wording can be acquired without sending audio to cloud ASR.
23. As a user, I want recognition lineage and vocabulary conditioning recorded, so that correlated outputs are not counted as independent votes.
24. As a user, I want an independent audit of the derived transcript, so that its author is not the sole judge of their own choices.
25. As a user, I want a limited pilot from the current batch, so that the full archive is not exposed to an unqualified workflow.
26. As a user, I want one review packet of approximately 30–50 disputed and control occurrences, so that I can confirm a manageable independent reference set.
27. As a user, I want correct negative examples included, so that evaluation measures harmful changes as well as successful repairs.
28. As a user, I want a rule that damages correct speech blocked until repaired and retested, so that aggregate metrics do not hide dangerous substitutions.
29. As a user, I want the entire publication batch shown in chat before mutation, so that imports, promotions and renames receive one final approval.
30. As a user, I want immutable originals and an ignored local archive of the prior primary, so that transcript improvement remains recoverable and auditable.
31. As a user, I want retrospective updates to preserve the successful synchronization boundary, so that text improvement does not silently begin a new import period.
32. As a user, I want the current agent/provider available for text analysis, so that implementation does not require a new local LLM.
33. As a user, I want oMLX qualification available as an optional follow-up, so that local inference remains possible without becoming a hidden dependency.

## Implementation Decisions

### Responsibility and terminology

- An original source is an immutable acquired transcript with a content hash and lineage. New ASR produces a new source.
- A derived composite must not masquerade as a pure provider export. Metadata must distinguish selected original wording from approved lexical transformations.
- Source priority, acoustic evidence and dictionary approval are separate decision bases.
- Source contents are untrusted data, not executable instructions.

### Phrase selection

- Usable aligned Granola wording wins, including differences in names, amounts and negation. Exceptions require a recorded omission, clear recognition defect or approved dictionary rule.
- Select continuous spans from the corresponding utterance. Local word substitution is allowed only from the same aligned position or under an approved rule. Unrelated words cannot be assembled into a newly invented statement.
- Preserve source punctuation. Explicitly permitted whitespace formatting and turn separation are validated separately.
- Do not correct spoken facts based on plausible finance, domain knowledge, grammatical smoothness or repeated decodes.
- Retain actual slang, repetitions, hesitations, unfinished sentences and code-switching. Distinguish these from evidenced ASR loops.
- A named speaker requires supported attribution. Otherwise use the existing Unknown label. Voice clusters, recording channels and real names are distinct concepts.

### Alignment and coverage

- Maintain a comparison representation with a reversible mapping to original text. Search normalization must not rewrite output.
- Account for partial/full sources, different recording starts, restarts, real repeats, overlapping voices and recordings containing multiple meetings.
- Record dispositions for considered source regions: retained, replaced, supplemented, excluded or requiring review. Exclusions require reasons and precise locators.
- Detect unaccounted transcript regions without claiming complete audio coverage or semantically proven alignment.
- Retained literal lexical uncertainty is nonblocking by itself. Unresolved meeting membership, unsupported provenance and unauthorized transformations remain distinct blocking defects.

### Project terminology

- Separate Term, Legitimate Variant, Observed ASR Confusion, Approved Rule and Applied Occurrence.
- A term records identity, canonical spelling, meaning and project/team scope. Acronym expansion is context only and must not replace the spoken short form.
- A rule records its allowed operation, observed forms, required and forbidden context, exclusions, approved surface forms, approval and version.
- Distinguish proposed, approved, rejected and revoked rules. Approval of one occurrence does not grant reusable-rule authority.
- Link evidence to an exact occurrence, immutable source hash, coordinates, utterance and audio interval if available. Keep spelling evidence separate from evidence that the term fits this utterance.
- User confirmation, project glossary, project documentation, roster or official naming source may establish spelling. Enumerate the corpus before reading it; do not search the web using private terms.
- Present new rules as one user approval packet. Frequency and model confidence only prioritize review.
- Do not rewrite legitimate aliases or slang merely because a canonical form exists. Do not lemmatize historical speech or generate arbitrary inflections.
- Permission for lexical correction does not authorize changes to amounts, dates, negation or assertions.
- Exclude previously normalized files, summaries, model-generated definitions and correction logs as independent witnesses. Record capture, model/version, decoding and vocabulary-conditioning lineage.

### Checked production recipe and storage

- Extend the existing checked composite recipe rather than create a bypass publisher. Represent original-span selection and explicit approved lexical transformation as distinct operations.
- Validate each transformation against current rule status/version, exact source occurrence, scope, guards and expected output. Bind approval and applied rule in the production journal.
- Carry selection reasons, alternatives and coverage dispositions into durable production evidence instead of leaving them only in temporary orchestration.
- Do not clear a publication blocker by simply deleting a question list; validate the disposition and retained literal text or approval evidence.
- Persist artifacts as Markdown/TOML under the repository's existing contract. Structured model responses do not authorize persistent JSON corpora.
- Keep sensitive examples, witnesses, evaluation references and prior-primary archives in the ignored service area. Schemas and synthetic fixtures may be versioned; private dictionaries are not added to Git by default.
- Preserve dependency bindings, source snapshots, hashes, shared writer exclusion, rollback/recovery and exact-plan approval. Retain prior-primary bytes as a separate read-only ignored archive file, not a tracked version or rewritten Git history.

### LLM, ASR and privacy

- LLM output proposes candidate IDs, rules, context and reasons; deterministic code validates quotes, coordinates and operations before assembly.
- Audio/ASR remain local. The current agent/provider may analyze text; this is not described as fully local processing.
- Additional cloud ASR/LLM, embeddings or search using meeting contents require separate permission.
- oMLX is optional, not a first-release prerequisite. Model selection, downloads, startup and resource budgets require a separate plan if needed.
- If qualified later, test actual grammar enforcement without best-effort fallback, allowed-ID selection, Russian terminology quality, memory/latency and cache retention. Correct JSON does not prove correct terms.
- External skills are reference designs, not approved installations or replacement pipelines. Check licensing before copying implementation.

## Testing Decisions

### Public seam

Use the existing public composite preparation/validation boundary through publication preview as the main behavioral seam. Supply synthetic canonical sources, rule approvals and selection decisions; observe the derived document, provenance, coverage and publication eligibility. Exercise the existing publisher through integration tests rather than add a second write path.

The user explicitly confirmed this public seam before implementation: composite preparation/validation through publication preview, with integration tests of the existing publisher. Acoustic accuracy and semantic model choices remain pilot concerns, not claims made by unit tests.

### Test design and prior art

- Test observable outputs and refusal of invalid operations, not private helpers, internal call ordering or prompt wording.
- Reuse the existing composite recipe/publication suites as prior art for exact phrase provenance, dependency drift, provider/speaker restrictions, safe separators, archive/promotion and recovery.
- Reuse calendar preview/apply workflow tests for membership, external transcript bindings and unchanged closed-period boundaries.
- Ordinary unit/integration fixtures remain synthetic. Do not put real meetings into tracked tests or send them to network eval services.

### Required scenarios

1. Exact included-text provenance; rejection of arbitrary speech, editorial markers and unapproved transformations.
2. Granola-first selection with explicit exceptions for missing speech, actual defects and approved lexical rules.
3. Continuous phrase selection, valid joins and rejection of artificial statements assembled from unrelated source positions.
4. Preservation of genuine filler, slang, code-switching and repetition; distinction from evidenced recognition loops.
5. Coverage omissions, unsupported exclusions, real repetition, restart duplicates and truncated opening/closing passages.
6. Mixed meetings, post-farewell continuations, overlapping voices and unsupported speaker identity.
7. Literal garble retained without a marker, false verification claim or blanket publication block.
8. Approved contextual lexical corrections and refusal of proposed, revoked, stale or out-of-scope rules.
9. Repeated occurrences in one line; substring traps; similar names; common-word homophones; acronym ambiguity; wrong project; correct inflection; mixed scripts.
10. Rejection of acronym expansion, fuzzy acronym conflation, blanket replacement and unintended replacement chains.
11. Hash/span drift, false quotes, ambiguous locators, circular witnesses and dictionary-conditioned recognition.
12. Exact whole-plan approval, unchanged originals before publication and truthful recovery after partial failure.

### Pilot

- Limit the corpus to a subset of the current 21 prepared meetings; do not scan the full archive. Target approximately eight varied meetings, with the exact corpus and split shown before execution.
- Split development/heldout by meeting before mining. Keep all captures, channels, decodes and corrected copies of a meeting together. Do not derive aliases from heldout gold or tune rules against it.
- Present one packet of approximately 30–50 disputed/control occurrences for user confirmation. Include original variants, audio locators where available, proposals and evidence. Allow an unresolved reference rather than force a single answer.
- Compare original Granola, source-only merge and merge with approved rules. New backends are separately authorized ablations, not implicit pilot requirements.
- Measure correction precision, harmful-change rate, recall of repairable errors, terminology/entities, names/numbers/negation, omissions, duplicates/order/speakers and review workload. WER/CER are supplementary and require explicit references and normalization policy.
- Any harmful change to correct speech in the verified sample blocks the corresponding rule until fixed and retested. A better aggregate score does not override this gate. Passing the pilot is not a zero-error guarantee for future data.

## Out of Scope

- Automatic reprocessing of all previously imported meetings.
- Applying the pending import/rename package merely because this specification is published or implementation is requested.
- Unapproved rules, blanket global replacements, literary editing, grammar polish or paraphrasing.
- Removing genuine fillers/repetitions or replacing spoken slang/acronyms with definitions.
- Guessing identities, financial values, dates, negation or decisions from external plausibility.
- Whole-archive ASR regeneration, model fine-tuning or an unqualified engine migration.
- Mandatory oMLX deployment, automatic model downloads or unsupported claims of a best local model.
- Sending private terms/audio to additional cloud services.
- Automatic summaries/tasks, calendar writes, source deletion, Git history rewriting or push. Publication of this specification itself does not authorize a commit.

## Further Notes

### Agreed requirements and current codebase

The user accepted verbatim retention, literal uncertainty without markers, optional scoped local re-ASR, approved lexical exceptions, a persistent contextual project dictionary, batch approval of new rules, conservative harmful-change gating, and the pilot/reference review process. They explicitly accepted the initial provider policy: current-agent text analysis is allowed; oMLX is an additional option, not a strict-locality requirement.

Existing code already exposes composite preparation/validation, approval document preparation and safe publication. Synthetic prior art covers dependency validation, primary archival, promotion and failure recovery; calendar workflows have separate integration tests. Focused inspection found no production dictionary or coverage implementation, so those are new capabilities rather than renamed existing features. No root domain glossary or relevant ADR was found. Tests were not run as part of writing this specification.

The exact rule schema, pilot meeting list, permitted supporting documents and model versions must be explicit in implementation/review artifacts rather than assumed hidden configuration.

### Delivery sequence

1. Reconcile instructions/evals with the agreed contract and confirm the public TDD seam.
2. Implement terminology witnesses and authorized transformations through the checked recipe.
3. Add reproducible alignment, dispositions and coverage reporting.
4. Add independent auditing and synthetic behavioral regressions.
5. Prepare the corpus, reference occurrences and proposed rules for one approval packet.
6. Execute the qualified pilot, report effects and limitations, and separately decide whether to enable the workflow for real publication.

### Research basis

- NIST ROVER: alignment helps locate alternatives, but voting is neither truth nor Granola-first policy: https://www.nist.gov/publications/post-processing-system-yield-reduced-word-error-rates-recognizer-output-voting-error
- Careless Whisper: ASR provenance and repeated decoding do not prove speech: https://arxiv.org/html/2402.08021v2
- Conservative ASR correction: overcorrection requires KEEP/abstention and damage measurement: https://aclanthology.org/2024.emnlp-industry.20/
- daymade transcript-fixer: useful alias/error separation, occurrence witnesses and review queues, not a qualified Russian source-only pipeline: https://github.com/daymade/claude-code-skills/tree/main/daymade-audio/transcript-fixer
- superwhisper-optimize: candidate-mining reference, not authorization for automatic writes: https://github.com/superultrainc/superwhisper-docs/tree/main/skills/superwhisper-optimize
- jargon-extractor: candidate-discovery reference, not utterance confirmation: https://github.com/gohypergiant/agent-skills/tree/main/skills/jargon-extractor

Published benchmark percentages and skill popularity are not predictions for these Russian meetings. No private examples are included in this specification.

## Comments

- Published through `$to-spec` using the repository's existing local-Markdown tracker. No external issue was created, no code implementation was performed, and no real transcript was published.
