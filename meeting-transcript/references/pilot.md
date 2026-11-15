# Qualify reconciliation and terminology before rollout

Read before the first real-data dictionary pilot or a claim that transcript quality improved. A synthetic passing test establishes software behavior, not acoustic truth. No live pilot is started merely by editing this skill.

## Corpus and leakage boundary

Prepare one manifest for a limited subset of the already prepared 21 meetings. Target about eight varied meetings: technical demonstration, work sync, finance discussion, partial/multiple-source capture and overlap/mixed boundaries. List exact meeting/source IDs, hashes and authorized supporting documents in ignored service Markdown before reading/mining.

Assign development and heldout groups before extracting aliases or tuning rules. Keep all recordings, channels, decodes, normalized copies and model outputs of a meeting in the same group. Do not mine heldout corrections or aliases, tune prompts/rules on its gold, or silently promote heldout into development. Record the frozen dictionary and baseline versions.

## Human reference packet

Present one consolidated packet of approximately 30–50 disputed and control occurrences in chat. For each include meeting ID, source variants, exact locators, audio position when available, proposed operation/reason and whether the example is a positive correction or a keep-control. The user may choose correct, keep or not established. Preserve legitimate alternatives rather than forcing every example into one gold target.

Include ordinary homophones, similar names, different acronym meanings, out-of-project terms, actual slang, correct inflections, mixed scripts, repeated occurrences, partial words and speech with no dictionary term. Synthetic stress tests supplement but do not replace observed examples. Do not put private gold or quotations into tracked fixtures or public tracker documents.

## Baselines

Compare on the same qualified examples:

1. Original Granola when available; state explicitly when absent.
2. Exact-span source-only merge with no lexical normalization.
3. Merge with only user-approved lexical rules.

Optional local re-ASR with scoped vocabulary or an oMLX selector is a separate experiment. State the scope, model/runtime version, conditioning, resource limits and approval before running. Do not make optional backends a hidden dependency or treat repeated/conditioned outputs as independent evidence.

## Score repair and damage separately

Report actual denominators, raw counts and review limits:

- Correct versus incorrect accepted lexical replacements; precision.
- Originally correct checked spans damaged; harmful-change rate.
- Repairable errors recovered; recall, distinguishing unavailable evidence.
- Term/entity identity versus exact surface spelling, case/script and inflection.
- Names, amounts, dates, units, negation and changed assertions as distinct risks.
- Speech omitted/duplicated/reordered and incorrect speaker attribution.
- Unestablished references and abstentions, not fake zero errors.
- Human review workload and relevant runtime/memory observations.

WER/CER are supplementary. Specify raw versus normalized scoring, insertion/deletion/substitution counts and reference scope. Distance from Granola is change volume, not accuracy. Source-union coverage is not complete audio coverage. Group observations by meeting when reporting uncertainty; repeated terms in one capture are not independent samples.

## Gate

Any harmful change to correct speech in the verified sample blocks the corresponding rule until it is fixed and retested. A better aggregate metric cannot override this condition. Hold out the final test from tuning and report remaining limitations; passing it does not prove zero future risk.

Return one pilot report covering the entire agreed sample. Ask separately whether the qualified workflow should be enabled for real publication. Preserve the existing whole-batch exact approval, archive/rollback controls and original synchronization boundary. Never roll the pilot out over the whole imported archive automatically.

## Optional oMLX qualification

Only if separately needed and authorized: fix runtime/checkpoint/quantization, use local inference and inspect sensitive logs/cache behavior. Verify actual grammar enforcement, reject unsupported schema or best-effort fallback rather than pretending strict JSON guarantees, and validate allowed candidate IDs, exact quotes and offsets independently. Evaluate Russian keep/correct decisions, memory and latency on the same qualified task. A supported architecture or valid JSON is not proof of correct terminology. Audio stays local; current-agent text processing remains allowed by the user's provider policy.
