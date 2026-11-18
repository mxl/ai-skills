#!/usr/bin/env python3
"""Docker resource review and explicitly approved, journaled teardown."""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time

import audit_runtime


ID = re.compile(r"^(?:sha256:)?[0-9a-f]{64}$")
NAME = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*$")
CONTAINER_FORMAT = ('{"id":{{json .Id}},"name":{{json .Name}},'
                    '"image":{{json .Image}},"state":{{json .State.Status}},'
                    '"project":{{json (index .Config.Labels "com.docker.compose.project")}},'
                    '"volumes":['
                    '{{range $i, $m := .Mounts}}{{if $i}},{{end}}'
                    '{"type":{{json $m.Type}},"name":{{if eq $m.Type "volume"}}{{json $m.Name}}{{else}}null{{end}}}{{end}}]}')
VOLUME_FORMAT = ('{"name":{{json .Name}},"driver":{{json .Driver}},'
                 '"created":{{json .CreatedAt}},'
                 '"project":{{json (index .Labels "com.docker.compose.project")}}}')
IMAGE_FORMAT = ('{"id":{{json .Id}},"created":{{json .Created}},'
                '"size_bytes":{{json .Size}},"tags":{{json .RepoTags}}}')


class Unavailable(Exception):
    pass


OWNER_LIMIT = 256 * 1024


def command_env() -> dict[str, str]:
    """Pass only Docker configuration and ordinary process settings."""
    keys = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "USER", "LOGNAME", "SHELL", "TERM",
            "DOCKER_CERT_PATH", "DOCKER_CONFIG", "DOCKER_CONTEXT", "DOCKER_HOST", "DOCKER_TLS_VERIFY",
            "XDG_CONFIG_HOME")
    env = {key: value for key in keys if (value := os.environ.get(key))
           and not any(ord(char) < 32 or ord(char) == 127 for char in value)}
    env.setdefault("PATH", os.defpath)
    env.setdefault("HOME", "/")
    return env


def owner(args: list[str], *, timeout: float = 60) -> str:
    executable = shutil.which("docker")
    if not executable or not os.path.isabs(executable):
        raise Unavailable("Docker inventory unavailable or incomplete")
    try:
        with tempfile.TemporaryDirectory(prefix="macos-cleanup-docker-") as directory:
            stdout = Path(directory) / "out"
            result = audit_runtime.run_command(
                [executable, *args], timeout=timeout, stdout_path=stdout,
                stderr_path=Path(directory) / "err", env=command_env(),
                max_output_bytes=OWNER_LIMIT, guarded=True)
            if result.outcome != "finished" or result.returncode != 0:
                raise Unavailable("Docker inventory unavailable or incomplete")
            with stdout.open("rb") as stream:
                raw = stream.read(OWNER_LIMIT + 1)
            if len(raw) > OWNER_LIMIT:
                raise Unavailable("Docker inventory output exceeded limit")
            return raw.decode("utf-8", errors="replace").strip()
    except Unavailable:
        raise
    except Exception as exc:
        raise Unavailable("Docker inventory unavailable or incomplete") from exc


def lines(text: str) -> list[str]:
    return [line for line in text.splitlines() if line]


def capacity(context: str) -> list[dict] | None:
    """Optional aggregate df telemetry; never retain unrecognized owner output."""
    try:
        text = owner(["--context", context, "system", "df", "--format", "json"], timeout=30)
        records = [json.loads(line) for line in text.splitlines() if line]
        result = []
        for record in records:
            if not isinstance(record, dict) or record.get("Type") not in ("Images", "Containers", "Local Volumes", "Build Cache"):
                return None
            size, reclaim = record.get("Size"), record.get("Reclaimable")
            pattern = r"\s*\d+(?:[.,]\d+)?\s*(?:B|kB|MB|GB|TB|PB|KiB|MiB|GiB|TiB|PiB)(?:\s*\(\d+(?:\.\d+)?%\))?\s*"
            if any(not isinstance(v, str) or not re.fullmatch(pattern, v) for v in (size, reclaim)):
                return None
            result.append({"type": record["Type"], "size": size, "reclaimable": reclaim})
        return result or None
    except (Unavailable, ValueError, TypeError):
        return None


def inspect_batch(context: str, kind: str, template: str, resources: list[str], key: str) -> list[dict]:
    """Inspect bounded groups; reject partial, duplicated or substituted results."""
    values = []
    for offset in range(0, len(resources), 32):
        chunk = resources[offset:offset + 32]
        try:
            text = owner(["--context", context, kind, "inspect", "--format", template, *chunk])
            batch = [json.loads(line) for line in text.splitlines() if line]
            if (any(not isinstance(item, dict) for item in batch)
                    or len(batch) != len(chunk)
                    or sorted(item.get(key) for item in batch) != sorted(chunk)):
                raise ValueError()
        except (ValueError, TypeError) as exc:
            raise Unavailable("invalid or incomplete Docker inventory") from exc
        values.extend(batch)
    return sorted(values, key=lambda item: item[key])


def inventory(context: str) -> dict:
    if not NAME.fullmatch(context):
        raise Unavailable("invalid explicit Docker context")
    prefix = ["--context", context]
    try:
        daemon = json.loads(owner(prefix + ["info", "--format", "{{json .ID}}"], timeout=300))
    except ValueError as exc:
        raise Unavailable("daemon identity unavailable") from exc
    if not isinstance(daemon, str) or not daemon.strip():
        raise Unavailable("daemon identity unavailable")
    container_ids = lines(owner(prefix + ["container", "ls", "--all", "--quiet", "--no-trunc"]))
    volume_names = lines(owner(prefix + ["volume", "ls", "--quiet"]))
    image_ids = lines(owner(prefix + ["image", "ls", "--all", "--quiet", "--no-trunc"]))
    if (any(not ID.fullmatch(x) for x in container_ids + image_ids)
            or any(not NAME.fullmatch(x) for x in volume_names)):
        raise Unavailable("invalid Docker resource identity")
    containers = []
    for value in inspect_batch(context, "container", CONTAINER_FORMAT, sorted(set(container_ids)), "id"):
        if not ID.fullmatch(str(value.get("image", ""))):
            raise Unavailable("container identity changed during inventory")
        if not isinstance(value.get("volumes"), list) or not isinstance(value.get("name"), str):
            raise Unavailable("incomplete container inventory")
        # Never include bind sources or mount options.
        value["volumes"] = sorted(m["name"] for m in value["volumes"]
                                  if m.get("type") == "volume" and isinstance(m.get("name"), str))
        if any(not NAME.fullmatch(x) for x in value["volumes"]):
            raise Unavailable("invalid volume reference")
        value["name"] = value["name"].lstrip("/")
        value["size_bytes"] = None
        containers.append(value)
    volumes = []
    for value in inspect_batch(context, "volume", VOLUME_FORMAT, sorted(set(volume_names)), "name"):
        resource = value["name"]
        if not value.get("driver") or not value.get("created"):
            raise Unavailable("volume identity unavailable or changed")
        value["size_bytes"] = None
        value["references"] = [c["id"] for c in containers if resource in c["volumes"]]
        volumes.append(value)
    if any(v not in volume_names for c in containers for v in c["volumes"]):
        raise Unavailable("volume inventory changed")
    images = []
    for value in inspect_batch(context, "image", IMAGE_FORMAT, sorted(set(image_ids)), "id"):
        resource = value["id"]
        value["references"] = [c["id"] for c in containers if c["image"] == resource]
        images.append(value)
    if any(c["image"] not in image_ids for c in containers):
        raise Unavailable("image inventory changed")
    return {"context": context, "daemon_id": daemon, "containers": containers,
            "volumes": volumes, "images": images,
            "estimated_reclaimable_bytes": None}


def make_plan(data: dict, volumes: list[str], unused: bool, prefixes: list[str]) -> dict:
    if any(not NAME.fullmatch(v) for v in volumes + prefixes):
        raise Unavailable("invalid scope")
    known = {v["name"] for v in data["volumes"]}
    if set(volumes) - known:
        raise Unavailable("selected volume not found")
    scoped = lambda name: any(name.startswith(p) for p in prefixes)
    selected_volumes = {v["name"] for v in data["volumes"]
                        if v["name"] in volumes or (unused and not v["references"]) or scoped(v["name"])
                        or scoped(v.get("project") or "")}
    containers = {c["id"]: c for c in data["containers"]}
    anchors = {v["project"] for v in data["volumes"] if v["name"] in selected_volumes and v.get("project")}
    anchors |= {c["project"] for c in data["containers"] if c.get("project") and scoped(c["project"])}
    named_projects = {c["project"] for c in data["containers"] if scoped(c["name"]) and c.get("project")}
    if not anchors and len(named_projects) == 1:
        anchors = named_projects
    chosen = set()
    excluded = []
    for c in data["containers"]:
        if not (scoped(c["name"]) or scoped(c.get("project") or "")):
            continue
        project = c.get("project")
        if project and ((anchors and project not in anchors) or (not anchors and len(named_projects) > 1)):
            excluded.append({"container": c["id"], "volume": None, "reason": "conflicting or ambiguous project"})
        else:
            chosen.add(c["id"])
    projects = {containers[c]["project"] for c in chosen if containers[c].get("project")}
    for v in data["volumes"]:
        if v["name"] not in selected_volumes:
            continue
        for ref in v["references"]:
            c = containers[ref]
            if ref in chosen:
                continue
            if prefixes and c.get("project") and c["project"] in projects and c["project"] == v.get("project"):
                chosen.add(ref)
            else:
                excluded.append({"container": ref, "volume": v["name"], "reason": "outside or ambiguous project"})
    selected_images = {containers[c]["image"] for c in chosen} | {
        image["id"] for image in data["images"]
        if any(scoped(tag) for tag in (image.get("tags") or []))}
    images = [i for i in data["images"] if i["id"] in selected_images
              and set(i["references"]) <= chosen]
    blocked_images = sorted(i["id"] for i in data["images"] if i["id"] in selected_images
                            and not set(i["references"]) <= chosen)
    blocked_volumes = [v["name"] for v in data["volumes"] if v["name"] in selected_volumes
                       and not set(v["references"]) <= chosen]
    created_at = int(time.time())
    return {"version": 1, "created_at": created_at, "expires_at": created_at + 3600,
            "inventory": data, "scope": {"volumes": sorted(set(volumes)), "unused_volumes": unused,
                                         "prefixes": sorted(set(prefixes))},
            "candidates": {"containers": sorted(chosen),
                           "volumes": sorted(selected_volumes - set(blocked_volumes)),
                           "images": sorted(i["id"] for i in images)},
            "blocked_volumes": sorted(blocked_volumes), "blocked_images": blocked_images,
            "excluded_dependencies": excluded,
            "executable": True}


def encoded(value: dict) -> bytes:
    return (json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


LIMIT = 8 * 1024 * 1024


def private_open(path: str, flags: int, mode: int = 0o600):
    fd = os.open(path, flags | os.O_NOFOLLOW | os.O_NONBLOCK, mode)
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.geteuid()
            or info.st_nlink != 1 or stat.S_IMODE(info.st_mode) != 0o600
            or info.st_size > LIMIT):
        os.close(fd)
        raise Unavailable("unsafe private file")
    return os.fdopen(fd, "r+b" if flags & os.O_RDWR else "rb", buffering=0)


def valid_snapshot(data: dict) -> None:
    if not isinstance(data, dict) or not isinstance(data.get("context"), str) or not NAME.fullmatch(data["context"]):
        raise Unavailable("invalid inventory")
    if not isinstance(data.get("daemon_id"), str) or not data["daemon_id"].strip():
        raise Unavailable("invalid daemon")
    for key in ("containers", "volumes", "images"):
        if not isinstance(data.get(key), list) or any(not isinstance(x, dict) for x in data[key]):
            raise Unavailable("invalid inventory")
    ids = set()
    for c in data["containers"]:
        if (not isinstance(c.get("id"), str) or not ID.fullmatch(c["id"]) or c["id"] in ids
                or not isinstance(c.get("image"), str) or not ID.fullmatch(c["image"])
                or not isinstance(c.get("name"), str) or not NAME.fullmatch(c["name"])
                or not isinstance(c.get("state"), str) or not c["state"]
                or (c.get("project") is not None and not isinstance(c["project"], str))
                or not isinstance(c.get("volumes"), list)
                or any(not isinstance(v, str) or not NAME.fullmatch(v) for v in c["volumes"])):
            raise Unavailable("invalid container")
        ids.add(c["id"])
    names = set()
    for v in data["volumes"]:
        if (not isinstance(v.get("name"), str) or not NAME.fullmatch(v["name"]) or v["name"] in names
                or not isinstance(v.get("driver"), str) or not v["driver"]
                or not isinstance(v.get("created"), str) or not v["created"]
                or (v.get("project") is not None and not isinstance(v["project"], str))
                or not isinstance(v.get("references"), list)
                or sorted(v["references"]) != sorted(c["id"] for c in data["containers"] if v["name"] in c["volumes"])):
            raise Unavailable("invalid volume")
        names.add(v["name"])
    if any(v not in names for c in data["containers"] for v in c["volumes"]):
        raise Unavailable("missing volume")
    ids = set()
    for image in data["images"]:
        tags = image.get("tags")
        if (not isinstance(image.get("id"), str) or not ID.fullmatch(image["id"]) or image["id"] in ids
                or not isinstance(image.get("created"), str) or not image["created"]
                or not (tags is None or isinstance(tags, list) and all(isinstance(t, str) for t in tags))
                or not isinstance(image.get("references"), list)
                or sorted(image["references"]) != sorted(c["id"] for c in data["containers"] if c["image"] == image["id"])):
            raise Unavailable("invalid image")
        ids.add(image["id"])
    if any(c["image"] not in ids for c in data["containers"]):
        raise Unavailable("missing image")


def load_plan(path: str, context: str, digest: str | None = None, *, expiry: bool = True) -> tuple[dict, str]:
    with private_open(path, os.O_RDONLY) as f:
        payload = f.read(LIMIT + 1)
    actual = hashlib.sha256(payload).hexdigest()
    if len(payload) > LIMIT or (digest is not None and digest != actual):
        raise Unavailable("plan digest mismatch")
    try:
        plan = json.loads(payload)
        if not isinstance(plan, dict) or encoded(plan) != payload:
            raise ValueError()
        if set(plan) != {"version", "created_at", "expires_at", "inventory", "scope", "candidates",
                         "blocked_volumes", "blocked_images", "excluded_dependencies", "executable"}:
            raise ValueError()
        if plan["version"] != 1 or plan["executable"] is not True:
            raise ValueError()
        if (type(plan["created_at"]) is not int or type(plan["expires_at"]) is not int
                or plan["expires_at"] - plan["created_at"] != 3600
                or plan["created_at"] > time.time() + 60
                or (expiry and time.time() >= plan["expires_at"])):
            raise ValueError()
        valid_snapshot(plan["inventory"])
        if plan["inventory"]["context"] != context:
            raise ValueError()
        scope = plan["scope"]
        if (not isinstance(scope, dict) or set(scope) != {"volumes", "unused_volumes", "prefixes"}
                or type(scope["unused_volumes"]) is not bool
                or not isinstance(scope["volumes"], list) or not isinstance(scope["prefixes"], list)
                or any(not isinstance(v, str) for v in scope["volumes"] + scope["prefixes"])
                or sum(bool(x) for x in (scope["volumes"], scope["unused_volumes"], scope["prefixes"])) != 1):
            raise ValueError()
        expected = make_plan(plan["inventory"], scope["volumes"], scope["unused_volumes"], scope["prefixes"])
        if any(plan[k] != expected[k] for k in ("scope", "candidates", "blocked_volumes", "blocked_images", "excluded_dependencies")):
            raise ValueError()
    except (ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        raise Unavailable("invalid plan") from exc
    return plan, actual


def action_list(plan: dict) -> list[tuple[str, str]]:
    result = []
    containers = {c["id"]: c for c in plan["inventory"]["containers"]}
    for resource in plan["candidates"]["containers"]:
        if containers[resource]["state"] == "running":
            result.append(("stop", resource))
        result.append(("container_rm", resource))
    result += [("volume_rm", name) for name in plan["candidates"]["volumes"]]
    result += [("image_rm", image) for image in plan["candidates"]["images"]]
    return result


def command(context: str, action: str, resource: str) -> list[str]:
    if not NAME.fullmatch(context):
        raise Unavailable("invalid context")
    if action == "volume_rm" and NAME.fullmatch(resource):
        return ["--context", context, "volume", "rm", resource]
    if ID.fullmatch(resource):
        if action == "stop":
            return ["--context", context, "container", "stop", "--timeout", "60", resource]
        if action == "container_rm":
            return ["--context", context, "container", "rm", resource]
        if action == "image_rm":
            return ["--context", context, "image", "rm", "--no-prune", resource]
    raise Unavailable("invalid action")


def dispatch(args: list[str]) -> str:
    executable = shutil.which("docker")
    if not executable or not os.path.isabs(executable):
        return "failed"
    try:
        with tempfile.TemporaryDirectory(prefix="macos-cleanup-docker-") as directory:
            result = audit_runtime.run_command([executable, *args], timeout=120,
                stdout_path=os.path.join(directory, "out"), stderr_path=os.path.join(directory, "err"),
                env=command_env(), max_output_bytes=OWNER_LIMIT, guarded=True)
            if result.outcome != "finished":
                return "uncertain"
            return "succeeded" if result.returncode == 0 else "failed"
    except Exception:
        return "uncertain"


def journal_open(path: str, digest: str, *, create: bool):
    if create:
        f = private_open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL)
    else:
        f = private_open(path, os.O_RDWR)
    try:
        fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        raw = f.read(LIMIT + 1)
        if len(raw) > LIMIT or (raw and not raw.endswith(b"\n")):
            raise Unavailable("incomplete journal")
        records = [json.loads(line) for line in raw.splitlines()]
        if create:
            journal_append(f, {"type": "header", "digest": digest})
            # The journal name must survive a crash before the first dispatch.
            parent = os.open(os.path.dirname(os.path.abspath(path)), os.O_RDONLY)
            try:
                os.fsync(parent)
            finally:
                os.close(parent)
        elif not records or records[0] != {"type": "header", "digest": digest}:
            raise Unavailable("journal plan mismatch")
        return f, records
    except Exception:
        f.close()
        raise


def journal_append(f, record: dict) -> None:
    f.seek(0, os.SEEK_END)
    payload = encoded(record)
    if f.tell() + len(payload) > LIMIT or f.write(payload) != len(payload):
        raise Unavailable("journal full")
    f.flush()
    os.fsync(f.fileno())


def journal_attempts(records: list, actions: list[tuple[str, str]]) -> dict:
    attempts = {}
    finished = set()
    allowed = set(actions)
    for record in records[1:]:
        if not isinstance(record, dict):
            raise Unavailable("invalid journal")
        if record.get("type") == "result":
            continue
        key = (record.get("action"), record.get("resource"))
        if key not in allowed:
            raise Unavailable("invalid journal action")
        if record.get("type") == "dispatch" and key not in attempts:
            attempts[key] = "uncertain"
        elif (record.get("type") == "finished" and attempts.get(key) == "uncertain" and key not in finished
              and record.get("outcome") in ("succeeded", "failed", "uncertain", "not_dispatched_expired")):
            attempts[key] = record["outcome"]
            finished.add(key)
        else:
            raise Unavailable("invalid journal order")
    return attempts


def map_resources(data: dict, kind: str) -> dict:
    key = "name" if kind == "volumes" else "id"
    return {item[key]: item for item in data[kind]}


def check_action(plan: dict, current: dict, attempts: dict, action: str, resource: str) -> str | None:
    baseline = plan["inventory"]
    if current["context"] != baseline["context"] or current["daemon_id"] != baseline["daemon_id"]:
        return "context or daemon changed"
    kind = "containers" if action in ("stop", "container_rm") else "volumes" if action == "volume_rm" else "images"
    before = map_resources(baseline, kind).get(resource)
    now = map_resources(current, kind).get(resource)
    if not before or not now:
        return "target missing"
    fields = {"containers": ("id", "name", "image", "project", "volumes"),
              "volumes": ("name", "driver", "created", "project"),
              "images": ("id", "created", "tags")}[kind]
    if any((sorted(before.get(field) or []) != sorted(now.get(field) or []) if field == "tags"
            else before.get(field) != now.get(field)) for field in fields):
        return "identity or dependencies changed"
    if kind == "containers":
        for volume in before["volumes"]:
            old_volume = map_resources(baseline, "volumes").get(volume)
            new_volume = map_resources(current, "volumes").get(volume)
            if (not old_volume or not new_volume or
                    any(old_volume.get(field) != new_volume.get(field) for field in ("name", "driver", "created", "project"))):
                return "volume dependency changed"
            expected_refs = {ref for ref in old_volume["references"]
                             if not (("container_rm", ref) in attempts and ref not in map_resources(current, "containers"))}
            if set(new_volume["references"]) != expected_refs:
                return "volume references changed"
        old_image = map_resources(baseline, "images").get(before["image"])
        new_image = map_resources(current, "images").get(before["image"])
        if old_image and (not new_image or old_image["created"] != new_image["created"]
                          or sorted(old_image.get("tags") or []) != sorted(new_image.get("tags") or [])):
            return "image dependency changed"
        if old_image:
            expected_refs = {ref for ref in old_image["references"]
                             if not (("container_rm", ref) in attempts and ref not in map_resources(current, "containers"))}
            if set(new_image["references"]) != expected_refs:
                return "image references changed"
        initial = before["state"]
        state = now["state"]
        if action == "stop":
            return None if state == "running" else "container state changed"
        if initial == "running":
            prior = attempts.get(("stop", resource))
            if prior not in ("succeeded", "uncertain") or state not in ("exited", "created", "dead"):
                return "stop not confirmed"
        elif state != initial or state not in ("exited", "created", "dead"):
            return "container state changed or unsupported"
    else:
        # Only removal attempts already dispatched can explain disappeared refs.
        expected = {ref for ref in before["references"]
                    if not (("container_rm", ref) in attempts
                            and ref not in map_resources(current, "containers"))}
        if set(now["references"]) != expected:
            return "references changed"
        if now["references"]:
            return "container references remain"
    return None


def report(plan: dict, current: dict, attempts: dict, blocked: list) -> dict:
    original = plan["inventory"]
    new = {kind: sorted(set(map_resources(current, kind)) - set(map_resources(original, kind)))
           for kind in ("containers", "volumes", "images")}
    return {"attempts": [{"action": k[0], "resource": k[1], "status": v} for k, v in attempts.items()],
            "not_dispatched": [{"action": k[0], "resource": k[1]} for k in action_list(plan)
                               if k not in attempts or attempts[k] == "not_dispatched_expired"],
            "blocked": blocked, "excluded_dependencies": plan["excluded_dependencies"],
            "blocked_volumes": plan["blocked_volumes"], "blocked_images": plan["blocked_images"], "new_resources": new,
            "remaining": {kind: sorted(set(map_resources(current, kind)) & set(plan["candidates"][kind]))
                          for kind in ("containers", "volumes", "images")}}


def execute(plan: dict, digest: str, path: str, resume: bool) -> dict:
    actions = action_list(plan)
    f, records = journal_open(path + ".journal", digest, create=not resume)
    with f:
        attempts = journal_attempts(records, actions)
        blocked = []
        for action, resource in actions:
            if (action, resource) in attempts:
                continue
            if time.time() >= plan["expires_at"]:
                blocked.append({"action": action, "resource": resource, "reason": "plan expired"})
                continue
            # Re-read the approved bytes before every mutation; no saved command is run.
            load_plan(path, plan["inventory"]["context"], digest)
            current = inventory(plan["inventory"]["context"])
            valid_snapshot(current)
            reason = check_action(plan, current, attempts, action, resource)
            if reason:
                blocked.append({"action": action, "resource": resource, "reason": reason})
                continue
            load_plan(path, plan["inventory"]["context"], digest)
            journal_append(f, {"type": "dispatch", "action": action, "resource": resource})
            attempts[(action, resource)] = "uncertain"
            if time.time() >= plan["expires_at"]:
                journal_append(f, {"type": "finished", "action": action, "resource": resource,
                                   "outcome": "not_dispatched_expired"})
                attempts[(action, resource)] = "not_dispatched_expired"
                blocked.append({"action": action, "resource": resource, "reason": "plan expired before dispatch"})
                continue
            outcome = dispatch(command(plan["inventory"]["context"], action, resource))
            if outcome not in ("succeeded", "failed", "uncertain"):
                raise Unavailable("invalid dispatch result")
            journal_append(f, {"type": "finished", "action": action, "resource": resource, "outcome": outcome})
            attempts[(action, resource)] = outcome
        current = inventory(plan["inventory"]["context"])
        valid_snapshot(current)
        result = report(plan, current, attempts, blocked)
        result["capacity_before"] = plan["inventory"].get("capacity")
        result["capacity_after"] = capacity(plan["inventory"]["context"])
        journal_append(f, {"type": "result", "result": result})
        return result


def status(plan: dict, digest: str, path: str) -> dict:
    try:
        f, records = journal_open(path + ".journal", digest, create=False)
    except FileNotFoundError:
        records = []
    else:
        f.close()
    attempts = journal_attempts(records, action_list(plan)) if records else {}
    current = inventory(plan["inventory"]["context"])
    valid_snapshot(current)
    last_result = next((r.get("result") for r in reversed(records)
                        if isinstance(r, dict) and r.get("type") == "result"), None)
    blocked = last_result.get("blocked", []) if isinstance(last_result, dict) else []
    result = report(plan, current, attempts, blocked)
    result["capacity_before"] = plan["inventory"].get("capacity")
    result["capacity_after"] = capacity(plan["inventory"]["context"])
    # Reconciliation is observation only; it never changes the attempt state.
    for item in result["attempts"]:
        kind = "containers" if item["action"] in ("stop", "container_rm") else "volumes" if item["action"] == "volume_rm" else "images"
        observed = map_resources(current, kind).get(item["resource"])
        item["observed"] = ("unknown-different-daemon" if current["daemon_id"] != plan["inventory"]["daemon_id"] else
                            "absent" if observed is None else
                            observed["state"] if item["action"] == "stop" else "present")
    result["daemon_matches"] = current["daemon_id"] == plan["inventory"]["daemon_id"]
    result["expired"] = time.time() >= plan["expires_at"]
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--context", required=True, help="explicit Docker context")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("review")
    prep = sub.add_parser("prepare")
    group = prep.add_mutually_exclusive_group(required=True)
    group.add_argument("--volume", action="append", default=[])
    group.add_argument("--unused-volumes", action="store_true")
    group.add_argument("--scope-prefix", action="append", default=[])
    prep.add_argument("--output", required=True)
    run = sub.add_parser("execute")
    run.add_argument("--plan", required=True)
    run.add_argument("--confirm-digest", required=True)
    run.add_argument("--resume", action="store_true")
    inspect = sub.add_parser("status")
    inspect.add_argument("--plan", required=True)
    args = parser.parse_args()
    try:
        audit_runtime.enable_no_hydration()
        if args.command == "review":
            data = inventory(args.context)
            valid_snapshot(data)
            data["capacity"] = capacity(args.context)
            print(encoded(data).decode(), end="")
        elif args.command == "prepare":
            data = inventory(args.context)
            valid_snapshot(data)
            data["capacity"] = capacity(args.context)
            plan = make_plan(data, args.volume, args.unused_volumes, args.scope_prefix)
            payload = encoded(plan)
            # Require a fresh path rather than reopening even an empty file.
            fd = os.open(args.output, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, "wb") as output:
                os.fchmod(output.fileno(), 0o600)
                output.write(payload)
                output.flush()
                os.fsync(output.fileno())
            print(json.dumps({"plan": args.output, "sha256": hashlib.sha256(payload).hexdigest(),
                              "executable": True}))
        elif args.command == "execute":
            plan, digest = load_plan(args.plan, args.context, args.confirm_digest)
            result = execute(plan, digest, args.plan, args.resume)
            print(encoded(result).decode(), end="")
            if result["blocked"] or result["blocked_volumes"] or result["blocked_images"] or result["excluded_dependencies"] or result["remaining"] != {"containers": [], "volumes": [], "images": []} or any(
                    attempt["status"] != "succeeded" for attempt in result["attempts"]):
                return 2
        else:
            plan, digest = load_plan(args.plan, args.context, expiry=False)
            print(encoded(status(plan, digest, args.plan)).decode(), end="")
        return 0
    except (Unavailable, OSError, ValueError, TypeError, audit_runtime.GuardUnavailable):
        print(json.dumps({"error": "operation failed safely; plan, inventory, journal or private output unavailable"}), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
