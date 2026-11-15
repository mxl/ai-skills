# Checked reconciliation recipe v2

Read after [transcript-fusion.md](transcript-fusion.md). Version 1 exact-span recipes remain supported unchanged. Version 2 adds mandatory scope and a pinned review, and optional checked lexical transformations. Use the existing calendar `--composite-transcript` or manual publication API; no second publisher is introduced.

All persisted dependency documents have one Markdown heading followed by one fenced TOML block. Paths are stable absolute paths; hashes bind actual bytes. Source offsets are zero-based half-open Unicode code points into parsed LF-normalized turn text, not byte offsets. Recipes/derived/review documents stay outside original source roots. Private evidence belongs in the ignored service area.

## Recipe

Required existing fields: `version`, `kind`, `derived_path`, `derived_sha256`, `components`, `turns`. Set `version = 2`, keep `kind = "meeting-composite-recipe"`, and add:

```toml
scope = { project = "synthetic", domain = "crm", team = "it" }
review = { path = "/absolute/review.md", sha256 = "<actual hash>" }
terminology = { path = "/absolute/dictionary.md", sha256 = "<actual hash>" }
```

`terminology` is optional. `review` and all three nonempty scope values are required. Ordinary parts keep `component_id`, `entry_index`, `start`, `end`, optional `separator_before`. A lexical part additionally has all four fields:

```toml
rule_id = "repair"
rule_version = 1
expected = "юсрм"
output = "UECRM"
```

Those synthetic forms illustrate one token, not a live rule. Exact `expected` must equal the selected source slice; `output` must equal the currently approved rule target. No implicit replace pass or chain is run. Parts remain source-ordered and nonoverlapping. The derived canonical source remains `composite`; publication binding separately records lexical transformations without copying their source text into execution plans.

**Current lexical operation is deliberately narrow:** one Unicode-letter token to one Unicode-letter token, with Unicode word-boundary guards and protected fact/negation vocabulary. Multiword terms, hyphens, digit-bearing spellings and decomposed combining-mark forms are refused, not guessed or silently normalized. These are unsupported forms, not proof that every allowed token is semantically safe. Human rule/occurrence review is still required; the protected vocabulary is not a universal semantic classifier.

## Dictionary and exact approval

Dictionary header: `version = 1`, `kind = "meeting-terminology"`. All six arrays are required, including empty arrays:

| Array | Row fields |
|---|---|
| `terms` | `id`, `canonical`, `meaning`, `scope` |
| `variants` | `id`, `term_id`, `surface` |
| `confusions` | `id`, `term_id`, `surface`, `witness` |
| `approvals` | `id`, `status`, `actor`, `authority`, `path`, `sha256` |
| `spelling_evidence` | `id`, `path`, `sha256` |
| `rules` | fields below |

A confusion witness declares `component_id`, `entry_index`, `start`, `end`, exact `quote`, and the original component's `sha256`. It must match actual original speech. A spelling-evidence file has pinned bytes; its relevance remains a reviewer claim, not automatically proven meaning.

A rule declares `id`, integer `version`, `status`, `operation = "lexical"`, `confusion_id`, `term_id`, `target`, `approval_id`, `spelling_evidence_id`, exact `scope`, `required_context`, `forbidden_context`, `counterexamples`. Guards are literal lists, with at least one nonempty required context; whole-word/context matches are checked in the source entry. A legitimate variant cannot authorize a correction.

The approval dependency is itself Markdown/TOML: `version = 1`, `kind = "meeting-terminology-approval"`, `id`, `actor`, `authority`, `status`, and `rules` containing the exact complete approved rule table. Actor is identified as `human:<id>`, status must be approved. `authority = "occurrence"` restricts use to the witnessed coordinates; `"reusable"` permits other exact guarded occurrences. A changed target/version/scope/guard needs a new exact approval. **These records are host-attested claims, not independent proof that a human acted. Obtain real permission in chat.**

Dictionary, approval and spelling dependencies are re-read and bound through publication. Stale bytes or identity, revoked status, unsupported fields, invalid source bounds and dependency/primary collisions refuse publication.

## Review and coverage

Review header: `version = 1`, `kind = "meeting-transcript-review"`. Required arrays `regions`, `alignments`; optional `issues` and Boolean `suggest_anchors`.

`regions` records source span fields plus `disposition`, `reason`, and `alignment_id` for selected/literal/alternative coverage. Dispositions are `selected`, `alternative`, `excluded`, `literal`. Every non-whitespace source character must be accounted exactly once; whitespace-only gaps are allowed. Selected/literal coverage must agree with original recipe selections, including original spans of transformed parts. Exclusions require a reason.

`alignments` records `id`, `candidates`, `selected`, `basis`, `reason`, optional `evidence`. Candidates are source spans with an explicit Boolean `usable`; selected/evidence entries are source spans. Bases: `granola-priority`, `complementary`, `evidenced-repair`, `approved-rule`, `literal-retention`. Usable Granola cannot be displaced without an explicit repair with aligned evidence. An approved rule transforms only its selected original span; it never authorizes discarding other usable Granola words elsewhere in the alignment. Literal coverage cannot overlap a lexical transformation. Alignment, usability and reasons remain reviewer assertions, not acoustic verification.

An optional lexical issue uses `kind = "lexical-uncertainty"`, `disposition = "retain-literal"`, `refs`, `reason`. Its references must actually be selected and covered as literal. This produces a warning, not a publication blocker. A meeting-boundary issue blocks until a real user scope decision is recorded as `disposition = "resolved-by-user"` with `resolution = { decision_id, actor = "human:<id>", authority = "source-scope", status = "approved" }`. The host must obtain that consent; do not manufacture a decision to make validation pass.

With `suggest_anchors = true`, the report also includes deterministic comparison candidates: Granola-first base, casefold/ё-equivalence word anchors, source offsets, unaligned regions and repeated-anchor flags. Suggestions never choose output words or certify coverage, speaker alignment or truth. Short coincidences are not promoted to anchors; token-budget skips are reported rather than silently truncating. Normalized tokens and source speech are not copied into publication summaries.

## Validation and use

`prepare_recipe()` returns pinned review/terminology dependencies and speech-free evidence. `validate_recipe()` reparses all dependencies; publication preview includes the binding. The existing publisher checks dependency freshness and independent primary/archive storage. Calendar state preserves the same binding on retry. Never invoke ordinary direct import to bypass composite validation.

Executable synthetic examples with computed hashes live in the terminology and reconciliation test fixtures. Do not paste example placeholder hashes into a real recipe. Run the focused tests before extending this schema and follow [pilot.md](pilot.md) before live rule qualification.
