# Multi-source transcript fusion

Read when two or more transcripts cover the same meeting, including an existing imported transcript plus newly acquired OBS, Amanu or Granola speech. Produce one reconciled transcript with **Granola-first phrase priority**, complementary coverage and evidence-based repairs; do not replace the entire process with a wholesale provider copy or a summary.

## 1. Preserve and establish coverage

Keep every source transcript, recording, speaker map and ASR result byte-identical. Work on a separate derived canonical document; retain component paths, input hashes, providers and available recording/segment times. Canonical inputs must remain available at stable paths for retries.

Confirm that sources describe the same meeting from inspected speech, not title or time proximity alone. Distinguish full recordings, partial excerpts, restarts and files spanning several meetings. Align overlapping speech monotonically using textual anchors and reliable source timings where available. Calendar times are cross-checks, not speech timestamps. Keep mixed-meeting boundaries explicit; do not paste another meeting's introduction into the current meeting.

## 2. Reconcile phrases faithfully

- Granola-first: select usable aligned Granola wording when available, including differing names, amounts and negation. Record the basis as user provider priority, not audio verification. Preserve alternative readings in local provenance. For example, prefer Granola's «тысяч семьдесят» over OBS «1 070», and Granola's 100 ₽ over OBS 1,000 ₽.
- Supplement Granola with genuinely missing speech and clearly evidenced repairs of dropped spans, hallucinated loops or language drift. Keep complete source-supported phrases verbatim; smoother prose, a more plausible number or repeated decodes alone do not justify replacing usable Granola wording. Where Granola is absent or unusable, compare the other sources with the same source-faithfulness safeguards. Detection-language confidence is not phrase-recognition confidence; correlated local re-recognitions are not independent votes.
- Add genuinely missing speech only where coverage/order is established. Do not duplicate the same utterance because two recognizers worded it differently; do not concatenate alternatives into a newly invented claim.
- Preserve meaning-bearing words, qualifications and negation. Check names, owners, amounts, dates, deadlines and differing decisions against the recording or corroborating evidence. A roster or calendar can suggest a reading, but cannot prove which words were spoken.
- Preserve speaker identities only where supported by source mappings or verified alignment. Do not equate arbitrary speaker labels across providers. Use `Unknown` for unresolved identity rather than assigning a plausible participant.
- Keep natural speech and order. This operation creates no decisions, action items, interpretation or `summary.md` and adds no synthetic segment IDs to visible speech.

Apply the agreed Granola priority before collecting residual questions: readable aligned Granola-versus-other differences are provider-priority selections, not unanswered user choices. Truly garbled or missing speech, unclear meeting boundaries and conflicts without usable Granola remain subject to evidence review. Collect genuine residual cases across the whole batch into one question set, showing short attributed alternatives. Wait for choices or explicit acceptance of unresolved passages; preserve supported wording rather than inventing a third reading. Editorial markers such as `[неразборчиво]` require explicit user acceptance; asking for examples or choosing Granola priority is not that acceptance.

## 3. Validate the derived result

Check source coverage, utterance order, duplicate removal and speaker consistency. Every included phrase must be traceable to source speech; record component hashes and material selection/resolution evidence in Markdown provenance, without exposing raw speech in execution plans. Keep the reconciliation evidence distinct from a meeting summary.

The derived transcript must declare truthful composite provenance, not masquerade as a pure Granola, Amanu or OBS transcript to pass an adapter. Use a supported composite import/publication path that binds all relevant inputs and the derived hash; if the CLI lacks it, extend and test that path or report the blocker before publication. Do not manufacture producer sidecars or edit synchronization state by hand.

## 4. Publish only with the whole batch

For a new meeting, propose the reconciled document as its canonical `transcript.md`. For an already imported meeting, the default publication policy is an explicitly approved primary replacement with its previous bytes retained only in the local ignored archive `.meeting-transcript/transcript-archive/<meeting-key>/<SHA-256>/transcript.md`. Ensure this archive is ignored before writing any backup; do not add tracked `versions/` copies inside meeting folders. Preserve every original source. Include this policy in the whole-batch plan instead of asking the same publication question again; ask only if the user changes it. Never silently replace an imported transcript merely because a new ASR result exists.

Existing Git history is unchanged: ignoring new backups does not remove an earlier primary from past commits. Do not rewrite history or untrack existing user files without explicit authorization. The local archive is retained source data, not a disposable cache.

Carry existing user decisions into one complete in-chat batch plan. State which meetings receive a composite transcript, where earlier versions remain, and which sources contribute complementary or corrected speech. Keep unresolved quality/identity cases visible. Ask for one consolidated final approval after preparation; do not execute a ready subset while the rest of the batch is being reconciled unless explicitly requested.

If an approved primary changes, retain its previous hash/version and identify existing summaries as needing separate re-verification; do not rewrite summaries or create tasks automatically. Recheck component hashes and prior-primary bytes before mutation, refuse collisions/stale inputs, and preserve recoverable per-meeting progress on failure.
