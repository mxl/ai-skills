# Implementation: checked reconciliation and terminology

Status: implemented-pilot-pending

## Scope and approvals

- User invoked `$implement` and explicitly confirmed public TDD seam: composite recipe preparation/validation → publication preview, plus integration tests of the existing publisher.
- User chose two commits: preserve the pre-existing meeting-transcript baseline first, then commit the current feature separately. Unrelated repository work is excluded.
- Baseline commit: `19572f166eadca99ec062e1526b68533151bcf7d`.
- A byte-hash source snapshot was captured before edits in the approved local OpenCode temporary area; it is not a shipped artifact.
- No real meeting publication, source rename, dictionary approval, ASR, model download or external API is authorized by this implementation run.

## Delivery slices

1. Backward-compatible checked recipe extension for human-approved scoped lexical transformations and immutable evidence dependencies.
2. Alignment candidates and coverage/Granola-first review validation through the same public recipe boundary.
3. Instructions, terminology lifecycle, pilot protocol and model eval definitions.
4. Focused tests, syntax/typechecking where configured, one full suite, independent code review and isolated feature commit.

## Pilot boundary

The real-data pilot remains pending: list the limited corpus and split before mining, obtain one 30–50 occurrence reference/rule approval packet, then qualify outcomes. Do not claim a pilot or independently proven ASR improvement from synthetic tests.

## Checks

- Vertical red → green tests cover scoped lexical correction, exact approval, guards, literal-retention safety and unrelated-rule Granola displacement.
- Focused terminology + reconciliation run: 30 tests passed after sparse coverage changes.
- Calendar CLI integration: 7 tests passed, including persisted v2 binding, fresh dependencies, boundary/literal distinctions and unchanged synchronization period.
- Resource regression at public prepare_recipe: 181 groups / 120,906 source characters; old peak 67,414,760 bytes, sparse implementation approximately 1.6 MB in focused runs (20 MiB budget).
- First Standards review: no documented-standard violations; mask scaling and duplicated envelope parsing addressed.
- First Spec review: literal/transformed misclassification, unrelated-rule priority bypass and mask scaling addressed with red → green regressions.
- Repeat review on immutable candidate `59ea611bf33b708219de59466b7448ff527bc649`: Standards 2/2 prior findings resolved, 0 outstanding/new; Spec 3/3 prior findings resolved, 0 outstanding/new. Read-only reviewers did not independently execute tests.
- Six changed/new Python modules parse; 23 eval definitions have unique IDs and valid JSON; documentation links and whitespace checked.
- Final full suite: `python3 -m unittest discover -s meeting-transcript/tests` — 216 tests passed in 123.177 seconds. Scaling peak: 1,568,794 bytes for 181 groups and 120,906 source characters. This was the parent's single final full-suite run.
- Additional parser regression ensures malformed terminology UTF-8/TOML is refused as a domain error before publication.

Model eval definitions are not executed eval results. No area-specific type-checker configuration was found; syntax parsing is not a typechecking claim.

## Delivery limitations

- Lexical transformations deliberately support only one Unicode-letter token → one Unicode-letter token. Multiword/hyphen/digit-bearing/combining-mark forms fail closed; they are not silently corrected.
- Alignment, usability, evidence relevance, boundary decisions and human-labelled authority records remain operator/host assertions, not independent proof of audio truth or human consent.
- The real-data pilot and reference approval packet remain pending. A private metadata-only corpus proposal records four development and four heldout meetings, with prior-exposure limitations; no mining or scoring performed.
