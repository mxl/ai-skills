# Multi-source transcript reconciliation

Read when multiple transcripts cover a meeting, or when an imported primary receives a newly confirmed source. Reconciliation produces a derived transcript, not a summary. Its two permitted operations are exact source-span selection and explicitly approved lexical correction. Read [terminology.md](terminology.md) before proposing or applying dictionary rules.

## 1. Freeze sources and establish meeting scope

Preserve every original transcript, recording, speaker map and ASR result byte-for-byte. Use stable canonical components with hashes; keep dependencies available for revalidation. A new local ASR run creates another immutable source, not a replacement of its parent.

Confirm meeting membership from inspected speech, not calendar/title/time proximity alone. Identify full versus partial coverage, restarts, overlap and files spanning different meetings. Treat a post-farewell continuation as a scope question, not automatically a new meeting or automatically part of the preceding one.

Record lineage separately: capture, channel/preprocessing, model/version, decode, postprocessing and vocabulary conditioning when known. Unknown lineage stays unknown. Repeated decodes of one capture are correlated checks, not independent votes. A dictionary-conditioned decode cannot independently certify that same dictionary.

## 2. Align without rewriting

Use an auxiliary normalized representation to locate shared anchors and candidate differences; retain reversible Unicode offsets into original parsed speech. Normalization for comparison never becomes a silent output edit. Timings, where available, locate passages; alignment success does not prove acoustic accuracy.

Select continuous phrases from corresponding utterances. A local lexical repair must refer to the same aligned location or an approved dictionary rule. A collection of individually sourced words cannot be assembled into an unsupported new assertion. Preserve original punctuation; only documented whitespace joins and turn separation may be standardized.

Account for considered source regions as retained, replaced, supplemented, alternative, excluded or requiring review. Record reasons and locators for exclusions. Another recognizer's omission is not sufficient evidence that a substantive utterance is hallucinated. Real repetition, restart duplication and simultaneous speech require different dispositions.

## 3. Granola-first selection

- Prefer usable aligned Granola wording, including names, amounts, dates and negation. Record `user provider priority`, not verified audio truth. Preserve alternate readings outside the speech.
- Other sources supply genuinely missing speech and evidenced repairs of clear recognition defects. Fluency, financial plausibility, language confidence or repeated model agreement do not authorize replacement of usable Granola.
- An approved, applicable lexical dictionary rule may correct Granola. This is an explicit transformation, not a claim the normalized spelling appeared in that original.
- Without usable Granola, compare other source wording conservatively. If no justified correction exists, retain the selected literal recognition instead of inventing a third reading.
- Preserve real repetitions, fillers, false starts, unfinished sentences, unusual terms, slang and code-switching. Exclude only supported recognition artifacts or out-of-scope speech, with evidence and coverage disposition.
- Preserve source-supported speaker labels only. Do not equate diarization IDs across providers or infer identities from topic, role, direct address or prose style. Use `Unknown` when attribution is unsupported.

## 4. Preserve lexical uncertainty outside the speech

Never add `[неразборчиво]`, `[unclear]`, bracketed guesses, explanatory expansions or other editorial insertions to canonical speech. This prohibition is not an invitation to request marker approval.

A damaged word may be an acronym, slang or project term. Keep its literal source spelling unless a supported source selection or approved lexical rule repairs it. Store uncertainty, alternatives and reasons in service evidence, not in the spoken body. Actual speaker uncertainty such as alternative years remains exactly spoken; do not resolve the speaker's facts.

Literal lexical uncertainty alone does not block publication. Unsupported provenance, unauthorized transformation or unresolved meeting membership are distinct blocking conditions. Record a checked literal-retention disposition rather than emptying an unresolved list without explanation.

## 5. Validate provenance and coverage

The derived document declares truthful composite provenance. Its [checked v2 recipe](recipe-v2.md) binds original components, selected spans, explicit transformations and their dependencies. Legacy v1 remains exact-span only and does not gain v2 coverage/policy checks implicitly. Every spoken output fragment must be explained by a selected source span plus permitted formatting, or by an approved lexical rule applied to that exact occurrence.

Keep selection basis, alternative spans, dictionary approval/version, coverage dispositions and review evidence through production publication; a temporary draft is not the only evidence store. Validate hashes, span bounds/order, attribution, rule guards and resulting output. Source traceability is not proof of semantic alignment, full audio coverage or recognition accuracy.

An independent read-only pass compares the assembled result to the sources and accounted regions. Review omitted speech, joins, duplicates, speaker transitions, names, amounts, negation and every rule application. Do not merely repeat the authoring model's conclusion or inspect a few random snippets. Missing/ambiguous evidence is reported honestly.

## 6. Obtain one whole-batch approval

Present the entire agreed batch directly in chat: meeting identities, contributing sources, additions/promotions, original renames, limitations and scope questions. Carry earlier user decisions forward instead of repeating them or approving ready subsets separately. Local machine plans and dependency evidence supplement, not replace, the in-chat review.

Dictionary approval, scoped ASR permission, native recorder idle attestation and final publication approval are separate permissions. None implies the others. Do not create summaries/tasks or write calendar data as part of reconciliation.

For an approved primary replacement, archive previous bytes only under `.meeting-transcript/transcript-archive/<meeting-key>/<SHA-256>/transcript.md`. Ensure Git ignores the archive before copying; keep a separate read-only inode. Do not add tracked `versions/`, delete original sources or rewrite Git history. Preserve existing writer exclusion, fresh dependency checks, rollback/recovery and the successful boundary during retrospective review. Existing summaries need a separate re-verification cycle, not automatic rewriting.

## Processing boundary

Audio/ASR stays local. Text may be analyzed by the current agent/provider; call that policy accurately rather than claiming the entire workflow is local. Additional cloud ASR/LLM/embeddings or search containing private excerpts require explicit permission. oMLX is an optional separately qualified backend, not a prerequisite or authorization to download/start models. Current structured output must still pass deterministic quote/ID/rule validation.

Use [pilot.md](pilot.md) before enabling new dictionary rules or claiming quality improvement. Implementation approval is not permission to mutate the actual meeting archive.
