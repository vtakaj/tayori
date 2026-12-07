"""このリポジトリの決まりごとの検査。公開しているので、作者の環境の値や秘密を入れない。"""
import json
import re
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_files():
    try:
        out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return [ROOT / p for p in out.decode("utf-8").split("\0") if p and (ROOT / p).is_file()]


class ConventionsTest(unittest.TestCase):
    def setUp(self):
        self.files = tracked_files()
        if self.files is None:
            self.skipTest("git の管理下にない")

    def texts(self):
        for path in self.files:
            try:
                yield path.relative_to(ROOT), path.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue

    def test_no_author_specific_values(self):
        # ホームディレクトリのパスと、個人の Vault の名前を配るものに残さない
        pattern = re.compile("/" + "Users/|/" + "home/[a-z]|vtakaj/" + "haru")
        hits = [f"{p}:{n}" for p, text in self.texts()
                for n, line in enumerate(text.splitlines(), 1) if pattern.search(line)]
        self.assertEqual(hits, [])

    def test_no_secrets(self):
        pattern = re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|sk-[A-Za-z0-9_-]{30,}"
                             r"|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----")
        self.assertEqual([str(p) for p, text in self.texts() if pattern.search(text)], [])

    def test_local_config_is_not_tracked(self):
        names = [str(p.relative_to(ROOT)) for p in self.files]
        self.assertNotIn("config.json", names)
        self.assertNotIn(".claude/settings.local.json", names)
        example = json.loads((ROOT / "config.example.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(example), ["daily_notes", "state_dir", "template", "vault"])

    def test_profile_urls_are_https(self):
        for path in (ROOT / "profiles").glob("*.json"):
            for url in re.findall(r'"url":\s*"([^"]*)"', path.read_text(encoding="utf-8")):
                self.assertTrue(url.startswith("https://"), f"{path.name}: {url}")

    def test_workflows_pin_actions_and_limit_permissions(self):
        for path in (ROOT / ".github" / "workflows").glob("*.yml"):
            text = path.read_text(encoding="utf-8")
            self.assertIn("permissions:\n  contents: read\n", text, path.name)
            for ref in re.findall(r"uses:\s*(\S+)", text):
                self.assertRegex(ref, r"@[0-9a-f]{40}$", f"{path.name}: {ref} を SHA で固定する")


if __name__ == "__main__":
    unittest.main()
