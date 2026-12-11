# Docker review and approved teardown

Use `scripts/docker_cleanup.py` only after reviewing the Docker context, data
recovery and backup implications. Volume data may be irreplaceable. The calling
agent must obtain explicit approval of the exact plan; the digest is a file
fingerprint, **not** proof of approval. Treat the terminal output, plan and
journal as private: they contain resource names, image tags and project labels.
Resolve `<skill>` to the installed skill directory and run from the user's
active project. Store plans and journals in that project's private run directory.
Replace the placeholders in the examples before running them.

```sh
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT review
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT prepare --volume NAME --output <private-run-dir>/plan.json
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT prepare --unused-volumes --output <private-run-dir>/plan.json
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT prepare --scope-prefix PREFIX --output <private-run-dir>/plan.json
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT execute --plan <private-run-dir>/plan.json --confirm-digest SHA256
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT status --plan <private-run-dir>/plan.json
python3 <skill>/scripts/docker_cleanup.py --context CONTEXT execute --plan <private-run-dir>/plan.json --confirm-digest SHA256 --resume
```

`--volume` and `--scope-prefix` may be repeated; selection modes are exclusive.
The plan path must be fresh; the private 0600 plan expires after one hour.
Review the full plan, including excluded dependencies and blocked volumes,
including blocked images, before approving its digest. Prefix selection matches container and volume names,
Compose project labels and image tags, including standalone tagged images.
Stopped containers count as references. Containers mounting scoped volumes are
surfaced; different or unknown project ownership is excluded and blocks the
volume. Explicit and unused volume modes do not select containers. Images with
references outside selected containers are excluded. Image IDs, tags and all
planned targets are visible in the plan.

Execution rereads the canonical plan and inventory before each action, checks
context, daemon, target identity and dependencies, and uses fixed commands:
conditional `container stop --timeout 60`, `container rm` without volume or force
flags, `volume rm` only with no references, and `image rm --no-prune` without
force. Docker can refuse deletion for other dependencies. This helper covers
containers, volumes and images only; it never touches host binds, networks,
BuildKit or build cache. Build-cache cleanup (`docker builder prune`, `docker
buildx prune`) has no bundled executor, so it is review-only or a
[fallback](cleanup-action-workflow.md#owner-command-fallback) command approved
on its own exact argv.
Inventory and mutation are not atomic: another Docker client may race the
checks; Docker's own refusal is an additional safeguard, not a transaction.
Inspection is batched in groups of at most 32 resources; incomplete or
oversized owner output fails closed.

Execution creates `plan.json.journal` exclusively as a locked 0600 file and
fsyncs a dispatch record **before** each command. Results are recorded in the
journal and printed as JSON with remaining, blocked, excluded, not-dispatched
and newly discovered resources. Exit status 2 indicates a partial result; 1
indicates a safe failure. `status` is read-only reconciliation, including after
expiry. `--resume` requires the same unchanged, unexpired plan and digest, and
continues only actions never dispatched. Previously dispatched actions are
never retried automatically, even if their outcome is uncertain. Inspect the
observed state before making a new plan. A corrupt or unavailable journal fails
closed; do not delete it to force a retry. If expiry occurs after reservation,
the journal marks the action `not_dispatched_expired`; it is not retried.

Container and volume sizes are unknown; image size is Docker-reported, not a
reclaim estimate. Optional aggregate `system df` telemetry is read into a
private bounded transient probe and reduced to allowlisted size/reclaim fields;
an unsupported format yields null. Before/after capacity is not a destructive
gate. The no-hydration
guard must be available. This helper has fake-command tests only; live Docker
integration has not been verified.
