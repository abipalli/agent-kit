import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import validate as v


def write(root, rel, text):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def doc(fm):
    return "---\n" + "\n".join(v.emit(fm)) + "\n---\nbody\n"


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for name, val in (("ROOT", self.root), ("VENDORED", {})):
            old = getattr(v, name)
            setattr(v, name, val)
            self.addCleanup(setattr, v, name, old)
        v.errors.clear()
        v.external.clear()
        self.addCleanup(v.errors.clear)
        self.addCleanup(v.external.clear)
        (self.root / "skills").mkdir()
        (self.root / "agents").mkdir()

    def skill(self, name, **fm):
        fm = {"name": name, "description": "Does a thing.", **fm}
        write(self.root, f"skills/{name}/SKILL.md", doc(fm))

    def agent(self, name, access="worktree", **fm):
        fm = {"name": name, "description": "A role.", "metadata": {"access": access}, **fm}
        write(self.root, f"agents/{name}/AGENTS.md", doc(fm))

    def assertErr(self, text):
        self.assertTrue(any(text in e for e in v.errors), v.errors)


class Checks(Base):
    def test_valid_skill(self):
        self.skill("good", model="opus")
        v.check_skills()
        self.assertEqual(v.errors, [])

    def test_non_canonical_frontmatter(self):
        write(self.root, "skills/s/SKILL.md", "---\nname: s\ndescription: 'x'\n---\n")
        v.check_skills()
        self.assertErr("portable style")

    def test_name_mismatch(self):
        self.skill("s")
        write(self.root, "skills/s/SKILL.md", doc({"name": "other", "description": "d"}))
        v.check_skills()
        self.assertErr("must equal the directory name")

    def test_call_lowers_tier(self):
        self.skill("low", model="sonnet")
        self.skill("high", model="opus", metadata={"calls": ["low"]})
        v.check_skills()
        self.assertErr("whose tier is lower")

    def test_unknown_call_is_external(self):
        self.skill("s", metadata={"calls": ["elsewhere"]})
        v.check_skills()
        self.assertEqual(v.errors, [])
        self.assertIn("elsewhere", v.external)

    def test_agent_bad_access(self):
        self.agent("a", access="root")
        v.check_agents({})
        self.assertErr("metadata.access")

    def test_agent_ok(self):
        self.agent("a")
        v.check_agents({})
        self.assertEqual(v.errors, [])

    def test_pipeline_missing_agent(self):
        stage = {"id": "s1", "agent": "ghost", "skill": "worker"}
        self.skill("worker")
        self.skill("pipe", metadata={"calls": ["worker"], "pipeline": {"stages": [stage]}})
        skills = v.check_skills()
        v.check_pipelines(skills, v.check_agents(skills))
        self.assertErr("agent 'ghost' is not in agents/")


class Evals(Base):
    def test_evals(self):
        ok = {"skill_name": "a", "evals": [{"id": 1, "prompt": "p", "expected_output": "o"}]}
        write(self.root, "skills/a/evals/ok.json", json.dumps(ok))
        write(self.root, "skills/a/evals/empty.json", json.dumps({"skill_name": "a", "evals": []}))
        write(self.root, "skills/a/evals/name.json", json.dumps({**ok, "skill_name": "b"}))
        write(self.root, "skills/a/evals/list.json", "[1]")
        write(self.root, "skills/a/evals/bad.json", "{")
        v.check_evals()
        self.assertEqual(len(v.errors), 4)
        self.assertErr("empty.json: evals must be a non-empty list")
        self.assertErr("name.json: skill_name 'b'")
        self.assertErr("list.json: eval file must be an object")
        self.assertErr("bad.json: bad JSON")


class Manifest(Base):
    def manifest(self, data):
        write(self.root, ".claude-plugin/plugin.json", json.dumps(data))
        v.check_manifest()

    def test_absent(self):
        v.check_manifest()
        self.assertEqual(v.errors, [])

    def test_valid(self):
        self.manifest({"name": "agent-skills", "version": "1.2.3"})
        self.assertEqual(v.errors, [])

    def test_marketplace(self):
        write(self.root, ".claude-plugin/marketplace.json", json.dumps({"plugins": [{"name": "x"}]}))
        self.manifest({"name": "agent-skills", "version": "1.2.3"})
        self.assertErr("no plugin entry named 'agent-skills'")
        v.errors.clear()
        write(self.root, ".claude-plugin/marketplace.json", json.dumps({"plugins": [{"name": "agent-skills"}]}))
        v.check_manifest()
        self.assertEqual(v.errors, [])

    def test_bad_name_and_version(self):
        self.manifest({"name": "other", "version": "1.2"})
        self.assertEqual(len(v.errors), 2)


if __name__ == "__main__":
    unittest.main()
