import importlib.util
import copy
import hashlib
import io
import json
import os
import pathlib
import stat
import sys
import tempfile
from contextlib import redirect_stderr
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SCRIPTS = pathlib.Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("docker_cleanup", SCRIPTS / "docker_cleanup.py")
docker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(docker)

A = "a" * 64
B = "b" * 64
IMAGE = "sha256:" + "c" * 64


def fixture():
    return {"context": "desktop", "daemon_id": "daemon", "containers": [
        {"id": A, "name": "proj-web", "image": IMAGE, "state": "exited", "project": "proj", "volumes": ["proj-data"]},
        {"id": B, "name": "unrelated", "image": IMAGE, "state": "exited", "project": "other", "volumes": ["proj-data"]},
    ], "volumes": [{"name": "proj-data", "driver": "local", "created": "now", "project": "proj", "references": [A, B]}],
        "images": [{"id": IMAGE, "created": "now", "tags": ["proj-web:latest"], "references": [A, B]}]}


class DockerCleanupTests(unittest.TestCase):
    def test_guard_failure_precedes_any_probe(self):
        with patch.object(sys, "argv", ["docker_cleanup.py", "--context", "desktop", "review"]), \
                patch.object(docker.audit_runtime, "enable_no_hydration", side_effect=docker.audit_runtime.GuardUnavailable()), \
                patch.object(docker, "owner") as owner, redirect_stderr(io.StringIO()):
            self.assertEqual(docker.main(), 1)
        owner.assert_not_called()

    def test_probe_is_guarded_bounded_private_and_uses_allowlisted_environment(self):
        seen = {}
        def fake_run(argv, **kwargs):
            seen.update(kwargs)
            self.assertEqual(stat.S_IMODE(os.stat(kwargs["stdout_path"].parent).st_mode), 0o700)
            kwargs["stdout_path"].write_text("safe metadata\n")
            kwargs["stderr_path"].write_text("private error text")
            return SimpleNamespace(outcome="finished", returncode=0)
        with patch.dict(os.environ, {"PATH": "/bin", "HOME": "/home/test", "DOCKER_CONFIG": "/cfg", "SECRET_TOKEN": "secret"}, clear=True), \
                patch.object(docker.shutil, "which", return_value="/bin/docker"), \
                patch.object(docker.audit_runtime, "run_command", side_effect=fake_run):
            self.assertEqual(docker.owner(["info"]), "safe metadata")
        self.assertTrue(seen["guarded"])
        self.assertEqual(seen["max_output_bytes"], 256 * 1024)
        self.assertEqual(seen["env"]["DOCKER_CONFIG"], "/cfg")
        self.assertNotIn("SECRET_TOKEN", seen["env"])
        self.assertFalse(seen["stdout_path"].parent.exists())

    def test_probe_refuses_output_limit_without_returning_raw_output(self):
        with patch.object(docker.shutil, "which", return_value="/bin/docker"), \
                patch.object(docker.audit_runtime, "run_command", return_value=SimpleNamespace(outcome="output-limit", returncode=1)):
            with self.assertRaises(docker.Unavailable):
                docker.owner(["info"])

    def test_stopped_container_protects_unused_volume(self):
        plan = docker.make_plan(fixture(), [], True, [])
        self.assertEqual(plan["candidates"]["volumes"], [])
        self.assertTrue(plan["executable"])

    def test_non_prefix_dependency_and_shared_resources_are_preserved(self):
        plan = docker.make_plan(fixture(), [], False, ["proj-"])
        self.assertEqual(plan["candidates"]["containers"], [A])
        self.assertEqual(plan["blocked_volumes"], ["proj-data"])
        self.assertEqual(plan["excluded_dependencies"][0]["container"], B)
        self.assertEqual(plan["candidates"]["images"], [])
        self.assertEqual(plan["blocked_images"], [IMAGE])

    def test_explicit_volume_does_not_select_container(self):
        plan = docker.make_plan(fixture(), ["proj-data"], False, [])
        self.assertEqual(plan["candidates"]["containers"], [])
        self.assertEqual(plan["candidates"]["volumes"], [])

    def test_fake_inventory_uses_only_allowlisted_templates_and_all_containers(self):
        calls = []
        def fake(args, **kwargs):
            calls.append(args)
            if args[2:4] == ["info", "--format"]:
                return json.dumps("daemon")
            if args[2:4] == ["container", "ls"]:
                return A
            if args[2:4] == ["volume", "ls"]:
                return "proj-data"
            if args[2:4] == ["image", "ls"]:
                return IMAGE
            if args[2:4] == ["container", "inspect"]:
                return json.dumps({"id": A, "name": "/proj-web", "image": IMAGE,
                    "state": "exited", "project": "proj", "size_bytes": 5,
                    "volumes": [{"type": "volume", "name": "proj-data"}, {"type": "bind", "name": ""}]})
            if args[2:4] == ["volume", "inspect"]:
                return json.dumps({"name": "proj-data", "driver": "local", "created": "now", "project": "proj", "size_bytes": None})
            if args[2:4] == ["image", "inspect"]:
                return json.dumps({"id": IMAGE, "created": "now", "size_bytes": 7, "tags": []})
            raise AssertionError(args)
        with patch.object(docker, "owner", side_effect=fake):
            data = docker.inventory("desktop")
        self.assertEqual(data["volumes"][0]["references"], [A])
        self.assertIn("--all", calls[1])
        self.assertEqual(data["containers"][0]["volumes"], ["proj-data"])
        templates = " ".join(" ".join(call) for call in calls)
        for forbidden in (".Env", ".Args", ".Options", ".Source", ".UsageData", ".SizeRw", ".Parent", "--size", "--force", "--prune"):
            self.assertNotIn(forbidden, templates)

    def test_mount_name_template_only_reads_named_volumes(self):
        self.assertIn('{{if eq $m.Type "volume"}}{{json $m.Name}}{{else}}null{{end}}',
                      docker.CONTAINER_FORMAT)
        self.assertEqual(docker.CONTAINER_FORMAT.count("$m.Name"), 1)
        self.assertNotIn("$m.Source", docker.CONTAINER_FORMAT)
        self.assertNotIn("$m.Options", docker.CONTAINER_FORMAT)

    def test_inventory_failure_does_not_create_plan(self):
        with patch.object(docker, "owner", side_effect=docker.Unavailable):
            with self.assertRaises(docker.Unavailable):
                docker.inventory("desktop")

    def test_volume_inventory_is_batched(self):
        names = [f"volume-{i:03}" for i in range(101)]
        calls = []
        def fake(args, **kwargs):
            calls.append(args)
            if args[2:4] == ["info", "--format"]:
                return json.dumps("daemon")
            if args[2:4] == ["container", "ls"] or args[2:4] == ["image", "ls"]:
                return ""
            if args[2:4] == ["volume", "ls"]:
                return "\n".join(names)
            if args[2:4] == ["volume", "inspect"]:
                return "\n".join(json.dumps({"name": name, "driver": "local", "created": "now", "project": None})
                                  for name in args[6:])
            raise AssertionError(args)
        with patch.object(docker, "owner", side_effect=fake):
            result = docker.inventory("desktop")
        self.assertEqual(len(result["volumes"]), 101)
        inspections = [args for args in calls if args[2:4] == ["volume", "inspect"]]
        self.assertEqual(len(inspections), 4)
        self.assertTrue(all(len(args[6:]) <= 32 for args in inspections))

    def test_incomplete_batch_fails_closed(self):
        with patch.object(docker, "owner", return_value='{"name":"one"}'):
            with self.assertRaises(docker.Unavailable):
                docker.inspect_batch("desktop", "volume", "template", ["one", "two"], "name")

    def test_capacity_keeps_only_aggregate_allowlist(self):
        raw = json.dumps({"Type": "Images", "Size": "5GB", "Reclaimable": "2GB (40%)", "Command": "secret"})
        with patch.object(docker, "owner", return_value=raw):
            result = docker.capacity("desktop")
        self.assertEqual(result, [{"type": "Images", "size": "5GB", "reclaimable": "2GB (40%)"}])
        with patch.object(docker, "owner", return_value="unrecognized table"):
            self.assertIsNone(docker.capacity("desktop"))

    def test_project_labels_and_standalone_tagged_images(self):
        data = fixture()
        data["containers"][0]["name"] = "other-name"
        data["containers"][1]["project"] = "elsewhere"
        data["images"].append({"id": "sha256:" + "d" * 64, "created": "now", "tags": ["proj-mail:latest"], "references": []})
        plan = docker.make_plan(data, [], False, ["proj"])
        self.assertIn(A, plan["candidates"]["containers"])
        self.assertIn("sha256:" + "d" * 64, plan["candidates"]["images"])

    def test_prefix_does_not_override_conflicting_project_ownership(self):
        data = fixture()
        data["containers"][1]["name"] = "proj-sidecar"
        plan = docker.make_plan(data, [], False, ["proj-"])
        self.assertNotIn(B, plan["candidates"]["containers"])
        self.assertEqual(plan["blocked_volumes"], ["proj-data"])
        self.assertTrue(any(item["container"] == B for item in plan["excluded_dependencies"]))


class FakeExecutorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "plan.json")
        self.data = fixture()
        self.data["containers"] = self.data["containers"][:1]
        self.data["containers"][0]["state"] = "running"
        self.data["volumes"][0]["references"] = [A]
        self.data["images"][0]["references"] = [A]
        self.plan = docker.make_plan(copy.deepcopy(self.data), [], False, ["proj-"])
        payload = docker.encoded(self.plan)
        with open(self.path, "wb") as f:
            f.write(payload)
        os.chmod(self.path, 0o600)
        self.digest = hashlib.sha256(payload).hexdigest()
        self.calls = []

    def snapshot(self, context):
        data = copy.deepcopy(self.data)
        for v in data["volumes"]:
            v["references"] = [c["id"] for c in data["containers"] if v["name"] in c["volumes"]]
        for image in data["images"]:
            image["references"] = [c["id"] for c in data["containers"] if c["image"] == image["id"]]
        return data

    def mutate(self, args):
        self.calls.append(args)
        action, resource = args[2:4], args[-1]
        if action == ["container", "stop"]:
            self.data["containers"][0]["state"] = "exited"
        elif action == ["container", "rm"]:
            self.data["containers"] = [c for c in self.data["containers"] if c["id"] != resource]
        elif action == ["volume", "rm"]:
            self.data["volumes"] = [v for v in self.data["volumes"] if v["name"] != resource]
        elif action == ["image", "rm"]:
            self.data["images"] = [i for i in self.data["images"] if i["id"] != resource]
        return "succeeded"

    def run_fake(self, resume=False):
        with patch.object(docker, "inventory", side_effect=self.snapshot), patch.object(docker, "dispatch", side_effect=self.mutate), patch.object(docker, "capacity", return_value=[{"type": "Images", "size": "9GB", "reclaimable": "0B (0%)"}]):
            return docker.execute(self.plan, self.digest, self.path, resume)

    def test_fixed_exact_commands_and_order(self):
        plan, _ = docker.load_plan(self.path, "desktop", self.digest)
        self.assertEqual(plan, self.plan)
        result = self.run_fake()
        self.assertEqual(self.calls, [
            ["--context", "desktop", "container", "stop", "--timeout", "60", A],
            ["--context", "desktop", "container", "rm", A],
            ["--context", "desktop", "volume", "rm", "proj-data"],
            ["--context", "desktop", "image", "rm", "--no-prune", IMAGE]])
        self.assertFalse(result["blocked"])
        self.assertTrue(all(not x for x in result["remaining"].values()))

    def test_identity_change_blocks_target(self):
        self.data["daemon_id"] = "different"
        result = self.run_fake()
        self.assertFalse(self.calls)
        self.assertTrue(result["blocked"])

    def test_volume_recreated_blocks_container_and_volume(self):
        self.data["volumes"][0]["created"] = "later"
        result = self.run_fake()
        self.assertNotIn(["--context", "desktop", "container", "rm", A], self.calls)
        self.assertNotIn(["--context", "desktop", "volume", "rm", "proj-data"], self.calls)
        self.assertTrue(result["blocked"])

    def test_image_tag_change_blocks_dependencies(self):
        self.data["images"][0]["tags"] = ["other:latest"]
        result = self.run_fake()
        self.assertFalse(self.calls)
        self.assertTrue(result["blocked"])

    def test_new_reference_blocks_volume_and_image(self):
        self.data["containers"].append({"id": B, "name": "other", "image": IMAGE,
                                       "state": "exited", "project": "other", "volumes": ["proj-data"]})
        result = self.run_fake()
        self.assertNotIn(["--context", "desktop", "volume", "rm", "proj-data"], self.calls)
        self.assertNotIn(["--context", "desktop", "image", "rm", "--no-prune", IMAGE], self.calls)
        self.assertTrue(result["blocked"])
        self.assertEqual(result["new_resources"]["containers"], [B])

    def test_interrupted_dispatched_action_not_repeated(self):
        f, _ = docker.journal_open(self.path + ".journal", self.digest, create=True)
        with f:
            docker.journal_append(f, {"type": "dispatch", "action": "stop", "resource": A})
        self.data["containers"][0]["state"] = "exited"
        result = self.run_fake(resume=True)
        self.assertNotIn(["--context", "desktop", "container", "stop", "--timeout", "60", A], self.calls)
        self.assertEqual(result["attempts"][0]["status"], "uncertain")
        self.assertEqual(len(self.calls), 3)

    def test_expiry_during_journal_reservation_never_dispatches(self):
        clock = [self.plan["created_at"] + 1]
        original_append = docker.journal_append
        def append_and_expire(f, record):
            original_append(f, record)
            if record.get("type") == "dispatch":
                clock[0] = self.plan["expires_at"]
        with patch.object(docker.time, "time", side_effect=lambda: clock[0]), \
                patch.object(docker, "inventory", side_effect=self.snapshot), \
                patch.object(docker, "dispatch") as dispatch, \
                patch.object(docker, "capacity", return_value=None), \
                patch.object(docker, "journal_append", side_effect=append_and_expire):
            result = docker.execute(self.plan, self.digest, self.path, False)
        dispatch.assert_not_called()
        self.assertEqual(result["attempts"][0]["status"], "not_dispatched_expired")
        self.assertEqual(result["blocked"][0]["reason"], "plan expired before dispatch")
        f, records = docker.journal_open(self.path + ".journal", self.digest, create=False)
        with f:
            attempts = docker.journal_attempts(records, docker.action_list(self.plan))
        self.assertEqual(attempts[("stop", A)], "not_dispatched_expired")

    def test_status_reconciles_uncertain_removal_without_dispatch(self):
        f, _ = docker.journal_open(self.path + ".journal", self.digest, create=True)
        with f:
            docker.journal_append(f, {"type": "dispatch", "action": "container_rm", "resource": A})
        self.data["containers"] = []
        with patch.object(docker, "inventory", side_effect=self.snapshot), patch.object(docker, "dispatch") as dispatch, patch.object(docker, "capacity", return_value=None):
            result = docker.status(self.plan, self.digest, self.path)
        self.assertEqual(result["attempts"][0]["observed"], "absent")
        self.assertEqual(result["attempts"][0]["status"], "uncertain")
        dispatch.assert_not_called()

    def test_resume_rejects_changed_plan(self):
        f, _ = docker.journal_open(self.path + ".journal", self.digest, create=True)
        f.close()
        changed = copy.deepcopy(self.plan)
        changed["inventory"]["daemon_id"] = "different"
        payload = docker.encoded(changed)
        with open(self.path, "wb") as f:
            f.write(payload)
        digest = hashlib.sha256(payload).hexdigest()
        with self.assertRaises(docker.Unavailable):
            docker.execute(changed, digest, self.path, True)
        self.assertFalse(self.calls)

    def test_size_drift_is_not_a_blocker(self):
        self.data["volumes"][0]["size_bytes"] = 999999
        self.data["images"][0]["size_bytes"] = 999999
        result = self.run_fake()
        self.assertEqual(len(self.calls), 4)
        self.assertFalse(result["blocked"])
        self.assertEqual(result["capacity_after"][0]["size"], "9GB")

    def test_fixed_commands_stay_non_force_and_scoped_to_containers_volumes_images(self):
        # The teardown helper covers containers, volumes and images only. Every
        # command it can build is non-force and scoped to that resource class,
        # so a forcing or build-cache action cannot come out of this plan.
        for action, resource in (
            ("container_rm", A),
            ("image_rm", IMAGE),
            ("volume_rm", "proj-data"),
            ("stop", A),
        ):
            with self.subTest(action=action):
                args = docker.command("desktop", action, resource)
                self.assertNotIn("--force", args)
                self.assertNotIn("-f", args)
                self.assertNotIn("--volumes", args)

        for resource in (A, IMAGE, "proj-data"):
            for action in ("builder_prune", "buildx_prune", "system_prune"):
                with self.subTest(action=action, resource=resource), \
                        self.assertRaises(docker.Unavailable):
                    docker.command("desktop", action, resource)

        for extra in ("--force", "-f", "-a", "-af"):
            forced = copy.deepcopy(self.plan)
            forced["candidates"]["containers"].append(extra)
            payload = docker.encoded(forced)
            pathlib.Path(self.path).write_bytes(payload)
            os.chmod(self.path, 0o600)
            with self.subTest(extra=extra), self.assertRaises(docker.Unavailable):
                docker.load_plan(
                    self.path, "desktop", hashlib.sha256(payload).hexdigest()
                )
        self.assertFalse(self.calls)

    def test_plan_with_arbitrary_action_is_rejected(self):
        self.plan["action"] = "docker builder prune -af"
        payload = docker.encoded(self.plan)
        with open(self.path, "wb") as f:
            f.write(payload)
        with self.assertRaises(docker.Unavailable):
            docker.load_plan(self.path, "desktop", hashlib.sha256(payload).hexdigest())
        self.assertFalse(self.calls)


if __name__ == "__main__":
    unittest.main()
