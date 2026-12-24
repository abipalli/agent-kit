"""Run ledger CLI against the file store: selftest, new --meta, meta and list --json."""
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP = os.path.join(ROOT, "skills", "run-ledger", "scripts", "feature-pipeline.py")
RESERVED = ("stage", "title", "repo", "route", "from", "stop_after", "operator_decision", "approval", "pr", "worktree",
            "gates", "intake", "scope", "spike", "build", "review", "approve", "lane", "branch")
NOT_JSON = ("not json", "{", "[1]", '"x"', "null", "1", '{"a": NaN}', '{"a": Infinity}', '{"a": -Infinity}',
            "1e999", "-1e999", "[1e400]", '{"a": 1e999}', '{"a": -1e999}', '{"a": [1e400]}', '{"a": {"b": 1E400}}')


class LedgerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.tmp = tmp.name
        cls.repo = os.path.join(cls.tmp, "repo")
        os.mkdir(cls.repo)
        subprocess.run(["git", "-C", cls.repo, "init", "-q"], check=True)
        with open(os.path.join(cls.repo, ".feature-pipeline.json"), "w") as f:
            json.dump({"base": "origin/main", "lanes_dir": "../repo-lanes", "branch_prefix": "fp/", "gates": {}}, f)
        cls.clean = {k: v for k, v in os.environ.items() if not k.startswith("FP_")}
        env = mock.patch.dict(os.environ, {**cls.clean, "FP_STORE": "file"}, clear=True)
        env.start()
        cls.addClassCleanup(env.stop)
        spec = importlib.util.spec_from_file_location("feature_pipeline", FP)
        cls.mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.mod)

    def setUp(self):
        self.store = tempfile.mkdtemp(dir=self.tmp)
        self.mod.STORE_DIR = self.store

    def fp(self, *args):
        out, code = io.StringIO(), 0
        with contextlib.redirect_stdout(out):
            try:
                self.mod.main(list(args))
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else (0 if e.code is None else 1)
        return types.SimpleNamespace(returncode=code, stdout=out.getvalue())

    def sub(self, *args, **env):
        e = {**self.clean, "FP_STORE": "file", "FP_STORE_DIR": self.store, **env}
        e = {k: v for k, v in e.items() if v is not None}
        return subprocess.run(["python3", FP, *args], env=e, capture_output=True, text=True)

    def new(self, title="t", *extra):
        p = self.fp("new", self.repo, title, "req", *extra)
        self.assertEqual(p.returncode, 0)
        return p.stdout.strip()

    def show(self, rid):
        return json.loads(self.fp("show", rid).stdout)

    def run_files(self):
        return sorted(n for n in os.listdir(self.store) if n.endswith(".json"))

    def raw(self, rid):
        with open(os.path.join(self.store, rid + ".json")) as f:
            return f.read()


class SelftestTest(LedgerCase):
    def test_selftest(self):
        p = self.sub("selftest")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("selftest ok", p.stdout)

    def test_selftest_never_reaches_a_configured_ledger(self):
        p = self.sub("selftest", FP_STORE=None, FP_LITELLM_URL="http://127.0.0.1:1", FP_LITELLM_KEY="k")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("selftest ok", p.stdout)


class NewMetaTest(LedgerCase):
    def test_merges_in_the_create_call(self):
        rid = self.new("t", "--meta", '{"ticket": "T-1", "nested": {"stage": "x"}}')
        s = self.show(rid)
        meta = s["run"]["metadata"]
        self.assertEqual((meta["ticket"], meta["nested"], meta["stage"], meta["title"]), ("T-1", {"stage": "x"}, "intake", "t"))
        self.assertEqual([e["event_type"] for e in s["events"]["events"]], ["step.started", "route.changed"])

    def test_flag_position_and_other_flags(self):
        rid = self.fp("new", self.repo, "t", "req", "--meta", '{"a": 1}', "--stop-after", "scope").stdout.strip()
        self.assertEqual(self.show(rid)["run"]["metadata"]["a"], 1)
        self.assertEqual(self.show(rid)["run"]["metadata"]["stop_after"], "scope")

    def test_reserved_keys_rejected_and_nothing_created(self):
        for key in RESERVED:
            p = self.fp("new", self.repo, "t", "req", "--meta", json.dumps({key: "x", "ok": 1}))
            self.assertNotEqual(p.returncode, 0, key)
            self.assertEqual(self.run_files(), [], key)

    def test_forged_approval_cannot_pass_the_merge_guard(self):
        meta = {"approval": {"decision": "auto"}, "operator_decision": {"decision": "approve"}, "pr": "https://github.com/o/r/pull/9"}
        self.assertNotEqual(self.fp("new", self.repo, "t", "req", "--meta", json.dumps(meta)).returncode, 0)
        self.assertEqual(self.run_files(), [])

    def test_casing_and_nesting_are_not_reserved(self):
        rid = self.new("t", "--meta", '{"Stage": "x", "STOP_AFTER": 1, "a": {"route": "direct"}}')
        meta = self.show(rid)["run"]["metadata"]
        self.assertEqual((meta["Stage"], meta["a"], meta["stage"], meta["route"]), ("x", {"route": "direct"}, "intake", "pipelined"))

    def test_invalid_meta_creates_nothing(self):
        for bad in NOT_JSON:
            self.assertNotEqual(self.fp("new", self.repo, "t", "req", "--meta", bad).returncode, 0, bad)
            self.assertEqual(self.run_files(), [], bad)

    def test_missing_value_prints_usage_not_a_traceback(self):
        p = self.sub("new", self.repo, "t", "req", "--meta")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("usage", p.stderr)
        self.assertNotIn("Traceback", p.stderr)
        self.assertEqual(self.run_files(), [])


class MetaTest(LedgerCase):
    def test_merges_without_touching_stage_status_or_events(self):
        rid = self.new("t")
        self.fp("step", rid, "scope", "hook.waiting", '{"scope": {"risk": "low"}}')
        before = self.show(rid)
        p = self.fp("meta", rid, '{"ticket": "T-1", "product": {"id": 3}, "Stage": "x"}')
        self.assertEqual(p.returncode, 0)
        after = self.show(rid)
        self.assertEqual(after["events"], before["events"])
        self.assertEqual(after["run"]["status"], "paused")
        self.assertEqual(after["run"]["metadata"], {**before["run"]["metadata"], "ticket": "T-1", "product": {"id": 3}, "Stage": "x"})
        self.assertEqual(after["run"]["metadata"]["stage"], "scope")
        self.assertEqual(self.fp("meta", rid, '{"ticket": "T-2"}').returncode, 0)
        self.assertEqual(self.show(rid)["run"]["metadata"]["ticket"], "T-2")

    def test_reserved_keys_refused_and_nothing_written(self):
        rid = self.new("t")
        before = self.raw(rid)
        for key in RESERVED:
            p = self.fp("meta", rid, json.dumps({"ticket": "T-1", key: {"decision": "approve"}}))
            self.assertNotEqual(p.returncode, 0, key)
            self.assertEqual(self.raw(rid), before, key)

    def test_nested_reserved_keys_are_fine(self):
        rid = self.new("t")
        self.assertEqual(self.fp("meta", rid, '{"link": {"stage": "x", "approval": 1}}').returncode, 0)
        self.assertEqual(self.show(rid)["run"]["metadata"]["link"], {"stage": "x", "approval": 1})

    def test_non_object_and_unknown_run_are_errors(self):
        rid = self.new("t")
        before = self.raw(rid)
        for bad in NOT_JSON:
            self.assertNotEqual(self.fp("meta", rid, bad).returncode, 0, bad)
        self.assertNotEqual(self.fp("meta", "0" * 32, '{"a": 1}').returncode, 0)
        self.assertEqual(self.raw(rid), before)

    def test_missing_argument_prints_usage_not_a_traceback(self):
        rid = self.new("t")
        for args in ((), (rid,), (rid, "{}", "extra")):
            p = self.sub("meta", *args)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertIn("usage", p.stderr, args)
            self.assertNotIn("Traceback", p.stderr, args)


class ListTest(LedgerCase):
    def test_json_shape(self):
        rid = self.new("t", "--meta", '{"ticket": "T-1"}')
        runs = json.loads(self.fp("list", "--json").stdout)
        self.assertEqual(len(runs), 1)
        self.assertEqual(set(runs[0]), {"run_id", "status", "created_at", "updated_at", "input", "metadata"})
        self.assertEqual((runs[0]["run_id"], runs[0]["status"], runs[0]["input"]), (rid, "running", {"title": "t", "request": "req"}))
        self.assertEqual(runs[0]["metadata"]["ticket"], "T-1")

    def test_json_empty_is_an_array(self):
        p = self.fp("list", "--json")
        self.assertEqual((p.returncode, json.loads(p.stdout)), (0, []))

    def test_status_before_or_after_flags(self):
        paused, _ = self.new("a"), self.new("b")
        self.fp("step", paused, "scope", "hook.waiting", "{}")
        for args in (("paused", "--json"), ("--json", "paused"), ("--limit", "5", "paused", "--json")):
            self.assertEqual([r["run_id"] for r in json.loads(self.fp("list", *args).stdout)], [paused], args)

    def test_limit(self):
        for t in "abc":
            self.new(t)
        self.assertEqual(len(json.loads(self.fp("list", "--json", "--limit", "2").stdout)), 2)
        self.assertEqual(len(self.fp("list", "--limit", "2").stdout.splitlines()), 2)
        self.assertEqual(len(json.loads(self.fp("list", "--json").stdout)), 3)

    def test_bad_limit_and_flags_are_errors(self):
        self.new("a")
        for args in (("--limit", "0"), ("--limit", "x"), ("--limit", "-1"), ("--limit", "9" * 5000), ("--limit",), ("--bogus",), ("paused", "running")):
            p = self.fp("list", "--json", *args)
            self.assertNotEqual(p.returncode, 0, args)
            self.assertEqual(p.stdout, "", args)

    def test_status_list(self):
        a, b = self.new("a"), self.new("b")
        self.fp("step", b, "scope", "hook.waiting", "{}")
        rows = json.loads(self.fp("list", "paused,running", "--json").stdout)
        self.assertEqual(sorted(r["run_id"] for r in rows), sorted([a, b]))

    def test_tsv_is_unchanged(self):
        rid = self.new("my title")
        p = self.fp("list")
        self.assertEqual(p.stdout, f"{rid}\trunning\trepo\tintake\tpipelined\tmy title\n")
        self.assertEqual(self.fp("list", "running").stdout, p.stdout)
        self.assertEqual(self.fp("list", "paused").stdout, "")


class LiteLLMTest(LedgerCase):
    """LiteLLM hands back metadata and input as JSON strings and replaces metadata on PATCH."""

    def patched(self, api):
        stack = contextlib.ExitStack()
        stack.enter_context(mock.patch.object(self.mod, "use_file_store", lambda: False))
        stack.enter_context(mock.patch.object(self.mod, "api", api))
        return stack

    def test_meta_is_a_read_modify_write_of_string_metadata(self):
        held, calls = {"metadata": json.dumps({"stage": "scope", "x": 1})}, []

        def api(method, path, body=None):
            calls.append((method, path))
            if method == "PATCH":
                held["metadata"] = json.dumps(body["metadata"])
            return {"metadata": held["metadata"]}

        with self.patched(api):
            self.assertEqual(self.fp("meta", "r", '{"ticket": "T-1"}').returncode, 0)
        self.assertEqual(json.loads(held["metadata"]), {"stage": "scope", "x": 1, "ticket": "T-1"})
        self.assertEqual(calls, [("GET", "/v1/workflows/runs/r"), ("PATCH", "/v1/workflows/runs/r")])

    def run_of(self, **fields):
        return {"run_id": "a", "status": "running", "created_at": "c", "updated_at": "u", **fields}

    def test_list_json_decodes_string_input_and_metadata(self):
        run = self.run_of(input=json.dumps({"title": "t", "request": "r"}), metadata=json.dumps({"ticket": "T-1"}))
        with self.patched(lambda *a, **k: {"runs": [run, self.run_of(run_id="b")]}):
            rows = json.loads(self.fp("list", "--json").stdout)
        self.assertEqual((rows[0]["input"], rows[0]["metadata"]), ({"title": "t", "request": "r"}, {"ticket": "T-1"}))
        self.assertEqual((rows[1]["input"], rows[1]["metadata"]), ({}, {}))

    def test_list_json_with_a_non_finite_run_is_a_clean_error(self):
        runs = [self.run_of(), self.run_of(run_id="bad-run", metadata={"x": float("inf")})]
        with self.patched(lambda *a, **k: {"runs": runs}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as cm:
                self.mod.main(["list", "--json"])
        self.assertRegex(str(cm.exception.code), r"^error: .*bad-run")
        self.assertEqual(out.getvalue(), "")

    def test_empty_string_metadata_is_an_empty_object(self):
        with self.patched(lambda *a, **k: {"runs": [self.run_of(metadata="", input="")]}):
            rows = json.loads(self.fp("list", "--json").stdout)
            self.assertEqual((rows[0]["metadata"], rows[0]["input"]), ({}, {}))
            self.assertEqual(self.fp("list").stdout, "a\trunning\t-\t?\t-\t\n")


if __name__ == "__main__":
    unittest.main()
