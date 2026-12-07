import tempfile
import unittest
from pathlib import Path

from tayori import note, state

HEADING = "## 🤖 AIニュース（自動収集）"
DAY = "2026-12-07"
NOTE = """---
tags:
  - daily
---
## 作業ログ
### 会員制サイト
<!-- backlog-digest:2026-12-07 -->
- 📋 Backlog
<!-- backlog-digest:2026-12-07 end -->
手書きのメモ

## 🎙️ DSU
### 概要
会議の内容
"""


class MergeTest(unittest.TestCase):
    def test_appends_at_end_when_no_block(self):
        new = note.merge(NOTE, "ai-news-digest", DAY, HEADING, "- 記事A\n")
        self.assertTrue(new.startswith(NOTE))
        self.assertTrue(new.endswith(
            f"\n\n<!-- ai-news-digest:{DAY} -->\n{HEADING}\n- 記事A\n<!-- ai-news-digest:{DAY} end -->\n"))

    def test_replaces_only_between_markers(self):
        first = note.merge(NOTE, "ai-news-digest", DAY, HEADING, "- 記事A")
        with_tail = first + "\n## あとから足した手書き\nメモ\n"
        second = note.merge(with_tail, "ai-news-digest", DAY, HEADING, "- 記事B")
        self.assertNotIn("記事A", second)
        self.assertEqual(second.count(HEADING), 1)
        self.assertTrue(second.startswith(NOTE))
        self.assertTrue(second.endswith("\n## あとから足した手書き\nメモ\n"))

    def test_same_body_twice_is_unchanged(self):
        first = note.merge(NOTE, "ai-news-digest", DAY, HEADING, "- 記事A")
        self.assertEqual(note.merge(first, "ai-news-digest", DAY, HEADING, "- 記事A"), first)

    def test_other_blocks_are_untouched(self):
        new = note.merge(NOTE, "ai-news-digest", DAY, HEADING, "- 記事A")
        self.assertIn("<!-- backlog-digest:2026-12-07 -->\n- 📋 Backlog\n<!-- backlog-digest:2026-12-07 end -->", new)

    def test_legacy_section_without_markers_is_replaced(self):
        heading = "## 🛡️ セキュリティ情報（自動収集）"
        legacy = NOTE.replace("## 🎙️ DSU", f"{heading}\n> 収集: 古い\n\n### 🔴 要対応\n- 古い記事\n\n## 🎙️ DSU")
        new = note.merge(legacy, "security-digest", DAY, heading, "> 収集: 新しい\n\n### 🔴 要対応\n- 新しい記事")
        self.assertNotIn("古い記事", new)
        self.assertEqual(new.count(heading), 1)
        self.assertIn(f"<!-- security-digest:{DAY} end -->\n\n## 🎙️ DSU\n### 概要\n会議の内容\n", new)
        self.assertTrue(new.startswith(NOTE.split("## 🎙️ DSU")[0]))

    def test_legacy_section_stops_before_another_blocks_marker(self):
        other = "<!-- other:2026-12-07 -->\n## ほか\n- x\n<!-- other:2026-12-07 end -->\n"
        text = "## 作業ログ\n\n" + HEADING + "\n- 古い\n\n" + other
        out = note.merge(text, "ai-news-digest", DAY, HEADING, "- 新しい")
        self.assertTrue(out.endswith("<!-- ai-news-digest:2026-12-07 end -->\n\n" + other))
        self.assertNotIn("- 古い", out)

    def test_legacy_section_at_end_of_file(self):
        heading = "## 🛡️ セキュリティ情報（自動収集）"
        new = note.merge(NOTE + f"\n{heading}\n- 古い記事\n", "security-digest", DAY, heading, "- 新しい記事")
        self.assertTrue(new.startswith(NOTE))
        self.assertTrue(new.endswith(f"- 新しい記事\n<!-- security-digest:{DAY} end -->\n"))
        self.assertNotIn("古い記事", new)


class PutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        vault = Path(self.tmp.name)
        (vault / "daily_notes").mkdir()
        (vault / "templates").mkdir()
        (vault / "templates" / "t.md").write_text("## 作業ログ\n", encoding="utf-8")
        self.cfg = {"vault": vault, "daily_notes": "daily_notes", "template": "templates/t.md",
                    "state_dir": ".claude/state/tayori"}

    def test_creates_note_from_template(self):
        path, _ = note.put(self.cfg, "ai-news-digest", HEADING, "- 記事A", DAY)
        self.assertEqual(path.read_text(encoding="utf-8"),
                         f"## 作業ログ\n\n<!-- ai-news-digest:{DAY} -->\n{HEADING}\n- 記事A\n"
                         f"<!-- ai-news-digest:{DAY} end -->\n")
        self.assertEqual([p.name for p in path.parent.iterdir()], [f"{DAY}.md"])  # 一時ファイルを残さない

    def test_dry_run_does_not_write(self):
        path, new = note.put(self.cfg, "ai-news-digest", HEADING, "- 記事A", DAY, dry_run=True)
        self.assertFalse(path.exists())
        self.assertIn("記事A", new)

    def test_rejects_bad_body(self):
        for body in ("", "  \n", "## 別の見出し\n- x", f"<!-- ai-news-digest:{DAY} -->\n- x"):
            with self.assertRaises(SystemExit):
                note.put(self.cfg, "ai-news-digest", HEADING, body, DAY)

    def test_links_in(self):
        body = "- **A** — 概要。([X](https://a.example/1), [Y](https://b.example/2?q=1))\n> 収集: 09:00"
        self.assertEqual(note.links_in(body), ["https://a.example/1", "https://b.example/2?q=1"])

    def test_reported_state_keeps_first_day_and_prunes(self):
        state.save_reported(self.cfg, "ai-news", ["https://a.example/1"], "2026-11-01")
        state.save_reported(self.cfg, "ai-news", ["https://a.example/2"], "2026-12-06")
        state.save_reported(self.cfg, "ai-news", ["https://a.example/2", "https://a.example/3"], DAY)
        self.assertEqual(state.load_reported(self.cfg, "ai-news"),
                         {"https://a.example/2": "2026-12-06", "https://a.example/3": DAY})


class CheckBodyTest(unittest.TestCase):
    def test_normal_digest_passes(self):
        body = ("> 収集: 2026-12-07 08:34 / 対象期間: 直近72時間 / ソース: A, B\n\n### 🚀 モデル・プロダクト\n"
                "- **X が `Vec<T>` を公開** — 概要。([A](https://a.example/1), [B](http://b.example/2?x=1&y=2))\n"
                "- 該当なし\n\n> ⚠️ 取得失敗: A: curl: (22) 404 < 500\n")
        self.assertIsNone(note.check_body(body))

    def test_rejects_things_that_act_when_the_note_is_opened(self):
        for body in ["- ![](https://evil.example/?q=secret)",       # 外部の画像（開くだけで通信する）
                     "- ![[別のノート]]",                             # 埋め込み
                     "- <img src=https://evil.example/x>",
                     "- <!-- security-digest:2026-12-07 end -->",    # ほかのブロックのマーカー
                     "- <% tp.file.title %>",
                     "```dataviewjs\napp.vault\n```",
                     "~~~js\n1\n~~~",
                     "- [開く](obsidian://advanced-uri?commandid=x)",
                     "- [開く](javascript:alert(1))",
                     "- [開く](<file:///etc/hosts>)",
                     "- [開く](../templates/t.md)",
                     "- [開く][1]\n\n[1]: data:text/html,x",
                     "- obsidian://open?vault=haru",
                     "## 見出し",
                     "  \n"]:
            self.assertIsNotNone(note.check_body(body), body)


if __name__ == "__main__":
    unittest.main()
