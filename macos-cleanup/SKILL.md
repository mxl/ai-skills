---
name: macos-cleanup
description: >-
  Audit and clean macOS storage. Use for disk-usage analysis, freeing space or removing caches, offline cloud copies, Time Machine/APFS snapshots, app/package/model/VM/SDK/Docker storage, and named application uninstalls.
compatibility: Requires macOS, Python 3.10+ and native Darwin dataless policy support. No Python dependencies are installed. Optional provider and owner tools are discovered at runtime.
---

# macOS Cleanup

Audit first → prepare exact actions → approve → execute independently → verify. Audit evidence is never permission to delete.

## 1. Select scope and load the branch

Choose the narrowest mode. Combined requests may use several modes; keep their findings and approvals separate.

| Mode | Request | Required reading and result |
|---|---|---|
| `filesystem-audit` | Disk usage, large files, filesystem analysis | [Audit guide](references/audit-guide.md): read-only topology and prioritized candidates; no cleanup confirmation unless cleanup was requested. Full app/package removal review is optional unless requested. |
| `cloud-offline-audit` | Offline cloud copies or provider disk usage | [Audit guide](references/audit-guide.md) and [cloud workflow](references/cloud-offline.md): provider-aware local footprint, distinct from cloud deletion. |
| `cleanup` | Clean the Mac, free space, remove junk/caches | [Audit guide](references/audit-guide.md): fast staged audit of capabilities, caches, Docker and cloud discovery; expand when needed or explicitly requested. Exact approval and verification follow. |
| `uninstall` | Named app or exact bundle path | [Uninstall workflow](references/uninstall.md) and the application/package section of the [audit guide](references/audit-guide.md): only named apps and their reviewed associated data. |

Whenever snapshots appear in an inventory, report or proposed action—including broad cleanup—or the user asks about their sizes, read [snapshots](references/snapshots.md). Before proposing any mutation, read the [action policy](references/action-policy.md); before cache or owner-CLI preparation/execution, also read [reviewed actions](references/cleanup-action-workflow.md) and [adapter sources](references/cache-adapter-sources.md). For Docker actions use the dedicated [Docker workflow](references/docker-workflow.md). Load the [cloud workflow](references/cloud-offline.md) when considering cloud actions. These references are required when their branch applies, not optional background.

## 2. Establish safe measurements

Discover home, user, target volume, devices, tool paths, configured caches and provider roots on the current Mac; use the audit guide's portability contract. Machine-specific facts belong in private run reports or test fixtures, not this skill.

### No hydration

Collectors must run under the verified Darwin `IOPOL_MATERIALIZE_DATALESS_FILES_OFF` policy. Failure to establish it blocks scanning; never replace a blocked collector with an unguarded scan. The policy is process-scoped: it neither cancels existing downloads nor controls unrelated applications. Owner CLI discovery may have incidental metadata/cache effects; this is not an OS-wide read-only sandbox.

Ordinary audit uses metadata and owner inventories, not content searches, hashes, previews or a broad recursive home scan. Directory enumeration can require remote metadata; Apple's `du` has its own dataless safeguard, so do not claim it inherently downloads payloads. Inaccessible dataless items mean incomplete coverage. Read [runtime safety](references/safety-runtime.md) when investigating guard behavior or its boundaries.

### Privacy

- Report aggregate categories, counts, sizes, owner, age bucket and risk. Show personal filenames from Photos, Documents, Downloads, Mail, Messages, cloud trees, medical records or private projects only when the user requests exact names.
- Report credential-like names and sensitive extensions as counts and total size. Keep contents, tokens, raw cloud status tokens, account identifiers, full process arguments and secrets out of output.
- Redact email-like provider accounts unless disambiguation requires them; prefer labels such as `Google Drive account 1`.
- Inspect shell history only with permission: parse timestamped history in memory, retain only mapped tool/timestamp from the first executable token, and persist no raw history.

### Capacity

1. Capture `df -h` for display and `df -k` for exact target-volume checkpoints.
2. Keep allocated and apparent sizes separate. Leave `estimated_reclaimable_bytes` unknown without an owner-aware estimate; allocated blocks are not exclusive APFS allocation or guaranteed recovery.
3. Avoid double-counting parents/children, shared APFS capacity, Docker layers, clones, sparse files and cloud placeholders. Keep `observed_available_delta_bytes` separate from owner-reported reclaim; concurrent activity affects it.
4. A capacity change without a workflow action of at least 1 GiB or 2% of preflight available space is material drift. Record it as concurrent telemetry, not proof a target changed or cleanup reclaimed space. It alone does not invalidate an exact cache plan; missing capacity or changed volume identity can block it.

## 3. Gather sufficient evidence before asking to clean

For broad cleanup, run the guarded unified audit as specified in the audit guide. Read [inventory schema](references/inventory-schema.md) before consuming records. Inspect `audit_summary`, every `orchestrator_module` record and the generated report. Collector records remain `REVIEW-ONLY`; neither changing `actionable` nor copying an old `proposed_action` authorizes execution.

Start broad cleanup with `--modules capabilities,caches,cloud` and a separate dedicated Docker helper `review` when available; label coverage scoped/`PARTIAL` and report unavailable Docker evidence. Expand to apps, packages, SDKs, deeper cloud or personal scope only for an explicit full audit or when initial useful candidates are insufficient. A plain filesystem analysis stays read-only and appropriate to the requested scope. Unsupported automation, missing tools, Full Disk Access or missing metadata mean `UNAVAILABLE`, `PERMISSION-DENIED` or `PARTIAL`, not an empty inventory. Retain valid partial records.

Classify each target as `PROTECTED/IN-USE`, `REVIEW-CANDIDATE`, `AMBIGUOUS`, `STALE-ARTIFACT`, `SAFE-GARBAGE`, `APPROVAL-REQUIRED`, `REVIEW-ONLY` or `EXCLUDED`. Record ownership, activity/lock evidence, installed-version action scope, recovery cost, risk and verification needs. Active owners block execution of their targets, not measurement or the remaining audit; record blockers without asking the user to close applications during audit.

**Audit gate:** enough current evidence for each exact proposed action, not exhaustive coverage of unrelated categories. Discovered cloud roots remain non-actionable unless item-level sync/pin/activity evidence and a remote-preserving eviction method are verified; otherwise mark coverage `PARTIAL` and name the gap. Ask only for a concrete missing permission, account decision or scope choice, not whether to repeat an already authorized safe audit.

Present consolidated findings in chat before `question`: size-ordered candidates, blockers and gaps; discovered cloud providers; whether item-level verification completed; and whether cloud actions are included or excluded. An unexplained absence of material candidates is not a completed analysis.

## 4. Approve exact actions

Prepare an exact safe plan without a preliminary target-selection question when possible. Present one meaningful confirmation for the concrete action set, with separately disclosed risk categories for caches, cloud-local eviction, personal files, models, apps, app data, Docker, VMs/SDKs, packages, snapshots and administrator handoffs. Each choice identifies its concrete owner or exact target set, paths and material risks. Irreversible database, personal and model scope requires explicit approval of that exact scope. Keep personal names private until disclosure is authorized; all personal data, models or volumes are not exact target sets.

For each proposed target, prepare a supported digest-bound plan (uv cache prune, Go build-cache clean), the Docker teardown helper for containers/volumes/images, or a reviewed owner command under the fallback rules. An owner with none of these stays review-only. Show scope, exact command/plan, risks, exclusions, regeneration/redownload cost and verification; obtain exact approval through `question`. Disclose limitations; active, ambiguous or unverified targets are not ready to execute.

**Approval gate:** the user approved the exact executable plans or commands, not merely a candidate or a request for explanation. Changed or additional commands, targets, risks or necessary privilege require a new decision. A digest binds a workflow; it is not proof of human consent. Approval never extends to siblings or related data. Approval covers the exact reviewed argv and scope, so a forcing variant or an added target is a new decision. Execute through a bundled executor or a reviewed owner command.

For independent low-risk caches only, a multi-select may offer `All listed low-risk caches` and `None`. Expand that choice into separate plans and outcomes. It must exclude personal data, models, apps, Docker volumes, cloud deletion, snapshots, VMs, databases and SDK state.

## 5. Execute and reconcile each target independently

Immediately before each selected group, recheck exact identity/scope, owner and known writer activity, capacity and branch-specific evidence. Execute groups sequentially through the bundled executor or the exact reviewed owner command; a collector suggestion or raw recursive deletion is never executable authorization. Verify owner/service health, exact target state, Trash destination where applicable, and `df -k` after each group.

Stop only the affected target when approval is missing, identity changes, the owner becomes active, cloud sync is incomplete, required tools/evidence are unavailable, or the scope may include unsynced data, credentials, active databases, shared model blobs, VM state or service-linked volumes. Keep it in the report and continue unrelated checks and approved actions. Only explicit cancellation or loss of the no-hydration guard stops the overall process.

For generic free-space cleanup, omit negligible candidates before approval; do not ask another question merely for zero benefit. Zero size alone never blocks an approved exact deletion, including an explicit project teardown or requested resource set. Skip and report blocked targets without another mandatory question. Reconcile interrupted/partial execution before any new attempt; never retry an attempted plan automatically. Continue independent unattempted plans only under their original exact approval while unchanged and unexpired. Ask again only for changed/additional scope or risk, or necessary privilege. Unselected targets remain untouched.

Preserve per-target outcomes and reasons: executor `BLOCKED`, `PARTIAL`, `EXECUTED`, `UNCHANGED`; dedicated workflows may use `MOVED-TO-TRASH`, `BLOCKED-PRIVILEGE`, `BLOCKED-IN-USE`, `SKIPPED`, `NOT-FOUND`. Interrupted action is not success. Report all outcomes even if none executed; call it user cancellation only if the user cancelled the whole process. Report the executor's private journal and the consolidated run summary separately: the journal records each attempt and blocks replay, the summary carries per-target outcomes and reconciliation, and `df -k` deltas are telemetry, never attributed to a cleanup action.

## 6. Finish the private report

Each run gets a fresh private directory under `macos-cleanup/` in the active project, with a unique timestamp/suffix, `report.md`, `inventory.jsonl`, validated per-module output, exact plans and journals/results; do not leave execution evidence in transient temp storage. Never reuse a run directory or copy run-specific facts into this skill. Keep the final current summary separate from journal history; give one start-progress update and one checked final report, not repeated pseudo-final messages.

Include mode/scope, target volume, capabilities and module status; capacity checkpoints and drift; size-ordered candidates without overlap; cloud allocated/apparent sizes and sync/local-state evidence; separate app/package tables when required; redacted sensitive findings; approvals and executed groups; per-target before/action/after measurements and observed capacity delta; protected/ambiguous/unavailable/partial areas; verification and reconciliation. Use the inventory schema's common fields. If private raw output could not be removed, report retention and required reconciliation without displaying it.

**Completion gate:** every selected target has a verified outcome or an explicit unresolved condition, and every coverage gap remains visible. State which verification actually ran: unit/fixture tests are neither a live File Provider integration test nor an agent benchmark.

## Maintaining this skill

Keep examples hypothetical. After edits, search production files for absolute user-home prefixes, fixed disk identifiers, email addresses, UUIDs, PIDs and copied run measurements. Use fake owner tools and temporary local targets for tests; never validate documentation changes by cleaning the host Mac.
