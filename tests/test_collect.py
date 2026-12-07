import unittest
from datetime import datetime, timezone
from unittest import mock

from tayori import collect, feeds, fetch, sources

RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel>
<item><title>AI &amp; <b>agents</b></title><link>https://a.example/1</link>
<pubDate>Mon, 07 Dec 2026 00:30:00 +0000</pubDate><description>&lt;p&gt;Hello  world&lt;/p&gt;</description></item>
<item><title>old</title><link>https://a.example/0</link><pubDate>Tue, 01 Dec 2026 00:00:00 +0000</pubDate></item>
</channel></rss>"""
ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>Next.js</title>
<link rel="alternate" href="https://b.example/1"/><published>2026-12-07T00:58:00+09:00</published>
<summary>framework</summary></entry></feed>"""
RDF = b"""<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns="http://purl.org/rss/1.0/"
xmlns:dc="http://purl.org/dc/elements/1.1/"><item><title>LLM</title><link>https://c.example/1</link>
<dc:date>2026-12-07T05:00:00+09:00</dc:date><description>d</description></item></rdf:RDF>"""
MSRC = b"""<rss><channel>
<item Revision="1.0000000000"><title>new</title><link>https://m.example/1</link><pubDate>Mon, 07 Dec 2026 00:00:00 Z</pubDate><description>x</description></item>
<item Revision="2.0000000000"><title>revised</title><link>https://m.example/2</link><pubDate>Mon, 07 Dec 2026 00:00:00 Z</pubDate><description>x</description></item>
<item Revision="1.0000000000"><title>chrome</title><link>https://m.example/3</link><pubDate>Mon, 07 Dec 2026 00:00:00 Z</pubDate><description>This CVE was assigned by Chrome.</description></item>
</channel></rss>"""
FORBES = """<ul><li class=articles-list__item><a href=/articles/detail/109302><div class=txt-box><div class=meta>
<p class=cate>AI</p> <p class=date>2026.12.7 10:00</p></div> <p class=tit>アマゾンが「エルゴ」を公開</p></div></a></li>
<li class=articles-list__item><a href=/articles/detail/109440><div class=meta><p class=cate>経営・戦略</p>
<p class=date>2026.12.7 9:05</p></div> <p class=tit>エイベックスの決算</p></a></li>
<li class=articles-list__item><a href=/articles/detail/109000><div class=meta><p class=cate>起業家</p>
<p class=date>2026.12.1 8:00</p></div> <p class=tit>AI企業の戦略</p></a></li></ul>""".encode("utf-8")

NOW = datetime(2026, 12, 7, 3, 0, tzinfo=timezone.utc)  # 月曜 12:00 JST


class FeedsTest(unittest.TestCase):
    def test_rss_atom_rdf(self):
        rss = feeds.parse_feed(RSS)
        self.assertEqual(rss[0]["title"], "AI & agents")
        self.assertEqual(rss[0]["summary"], "Hello world")
        self.assertEqual(feeds.parse_feed(ATOM)[0]["link"], "https://b.example/1")
        self.assertEqual(feeds.parse_feed(RDF)[0]["published"], "2026-12-07T05:00:00+09:00")

    def test_parse_date(self):
        self.assertEqual(feeds.parse_date("Mon, 07 Dec 2026 00:30:00 +0000"),
                         feeds.parse_date("2026-12-07T09:30:00+09:00"))
        self.assertEqual(feeds.parse_date("2026-12-05").tzinfo, timezone.utc)
        self.assertIsNone(feeds.parse_date("soon"))
        self.assertIsNone(feeds.parse_date(""))


class UntrustedInputTest(unittest.TestCase):
    def test_entity_declarations_are_rejected(self):
        bomb = (b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "aaaaaaaaaa"><!ENTITY b "&a;&a;&a;&a;">]>'
                b'<rss><channel><item><title>&b;</title></item></channel></rss>')
        with self.assertRaises(ValueError):
            feeds.parse_feed(bomb)
        with self.assertRaises(ValueError):  # 文字コードを変えても見逃さない
            feeds.parse_feed(bomb.replace(b'<?xml version="1.0"?>', b"").decode().encode("utf-16"))
        # 実体を宣言しない DOCTYPE は通す
        self.assertEqual(len(feeds.parse_feed(RSS.replace(b"<rss", b"<!DOCTYPE rss><rss", 1))), 2)

    def test_invisible_characters_are_removed(self):
        self.assertEqual(feeds.strip_tags("a\u200b\u202eb\U000e0041c\x07d"), "abcd")

    def test_curl_command(self):
        with mock.patch.object(fetch, "ca_bundle", return_value=None):
            for url in ["http://a.example/", "file:///etc/hosts", "-o/tmp/x", "ftp://a.example/"]:
                with self.assertRaises(ValueError):
                    fetch.curl_command(url)
            plain = fetch.curl_command("https://a.example/feed")
            authed = fetch.curl_command("https://a.example/api", with_headers=True)
        self.assertEqual(plain[-2:], ["--url", "https://a.example/feed"])
        self.assertEqual(plain[plain.index("--proto-redir") + 1], "=https")
        self.assertIn("-L", plain)
        self.assertNotIn("-L", authed)  # トークンを付けた要求はリダイレクトを追わない
        self.assertEqual(authed[authed.index("-H") + 1], "@-")

    def test_headers_go_to_stdin_not_argv(self):
        done = mock.Mock(stdout=b"ok")
        with mock.patch.object(fetch, "ca_bundle", return_value=None), \
                mock.patch.object(fetch.subprocess, "run", return_value=done) as run:
            fetch.fetch("https://a.example/api", ["Authorization: Bearer SECRET"])
        self.assertNotIn("SECRET", " ".join(run.call_args[0][0]))
        self.assertIn(b"SECRET", run.call_args[1]["input"])

    def test_profile_name_cannot_escape_the_profiles_directory(self):
        for name in ["../config", "ai-news/../security", "/etc/passwd", ""]:
            with self.assertRaises(SystemExit):
                collect.load_profile(name)


class CollectTest(unittest.TestCase):
    def test_links_other_than_http_are_dropped(self):
        rss = RSS.replace(b"https://a.example/1", b"obsidian://advanced-uri?commandid=x")
        prof = self.profile({"name": "A", "type": "feed", "url": "u1"})
        self.assertEqual(self.run_collect(prof, {"u1": rss})["count"], 0)

    def run_collect(self, profile, pages, **kw):
        with mock.patch.object(sources, "fetch", side_effect=lambda url, headers=(): pages[url]), \
                mock.patch.object(sources.time, "sleep"):
            return collect.collect(profile, now=NOW, **kw)

    def profile(self, *srcs, **extra):
        return {"name": "t", "hours": {"default": 30, "monday": 72}, "sources": list(srcs), **extra}

    def test_window_filter_and_sort(self):
        prof = self.profile({"name": "A", "type": "feed", "url": "u1"}, {"name": "B", "type": "feed", "url": "u2"})
        out = self.run_collect(prof, {"u1": RSS, "u2": ATOM})
        self.assertEqual(out["hours"], 72)  # 月曜
        self.assertEqual([(i["source"], i["link"]) for i in out["items"]],
                         [("A", "https://a.example/1"), ("B", "https://b.example/1")])
        self.assertEqual(out["items"][0]["published"], "2026-12-07T09:30:00+09:00")
        self.assertEqual(out["errors"], [])
        self.assertNotIn("revision", out["items"][0])

    def test_weekday_hours_and_override(self):
        prof = self.profile()
        tuesday = datetime(2026, 12, 8, 0, 0, tzinfo=feeds.JST)
        self.assertEqual(collect.window_hours(prof, tuesday), 30)
        self.assertEqual(collect.window_hours(prof, tuesday, 6), 6)
        # UTC では日曜でも、日本時間の月曜の朝は週末分にする
        self.assertEqual(collect.collect(prof, now=datetime(2026, 12, 6, 23, 30, tzinfo=timezone.utc))["hours"], 72)

    def test_keyword_filter_only_on_filtered_feeds(self):
        prof = self.profile({"name": "A", "type": "feed", "url": "u1", "filter": True},
                            {"name": "B", "type": "feed", "url": "u2", "filter": True},
                            {"name": "C", "type": "feed", "url": "u3"}, keywords=["LLM", "agents"])
        out = self.run_collect(prof, {"u1": RSS, "u2": ATOM, "u3": RDF})
        self.assertEqual(sorted(i["source"] for i in out["items"]), ["A", "C"])

    def test_failed_source_does_not_stop_others(self):
        prof = self.profile({"name": "A", "type": "feed", "url": "u1"}, {"name": "B", "type": "feed", "url": "u2"})
        out = self.run_collect(prof, {"u1": b"<html>not a feed", "u2": ATOM})
        self.assertEqual([i["source"] for i in out["items"]], ["B"])
        self.assertEqual(len(out["errors"]), 1)
        self.assertTrue(out["errors"][0].startswith("A: "))

    def test_duplicate_links_are_dropped(self):
        prof = self.profile({"name": "A", "type": "feed", "url": "u1"}, {"name": "A2", "type": "feed", "url": "u1"})
        self.assertEqual(self.run_collect(prof, {"u1": RSS})["count"], 1)

    def test_msrc_options(self):
        prof = self.profile({"name": "MSRC", "type": "feed", "url": "u", "only_first_revision": True,
                             "exclude_summary_prefixes": ["This CVE was assigned by Chrome"]})
        self.assertEqual([i["title"] for i in self.run_collect(prof, {"u": MSRC})["items"]], ["new"])

    def test_reported_on_marks_only_earlier_days(self):
        prof = self.profile({"name": "A", "type": "feed", "url": "u1"}, {"name": "B", "type": "feed", "url": "u2"})
        out = self.run_collect(prof, {"u1": RSS, "u2": ATOM},
                               reported={"https://a.example/1": "2026-12-06", "https://b.example/1": "2026-12-07"})
        by_link = {i["link"]: i for i in out["items"]}
        self.assertEqual(by_link["https://a.example/1"]["reported_on"], "2026-12-06")
        self.assertNotIn("reported_on", by_link["https://b.example/1"])  # 今日の再実行では印を付けない

    def test_kev_grace_hours(self):
        kev = b'{"vulnerabilities": [{"cveID": "CVE-1", "dateAdded": "2026-12-04", "shortDescription": "d"}]}'
        src = {"name": "KEV", "type": "cisa_kev"}
        self.assertEqual(self.run_collect(self.profile(src), {sources.KEV_URL: kev})["count"], 0)
        out = self.run_collect(self.profile({**src, "grace_hours": 24}), {sources.KEV_URL: kev})
        self.assertEqual(out["items"][0]["link"], "https://nvd.nist.gov/vuln/detail/CVE-1")

    def test_forbes_japan(self):
        items = sources.parse_forbes_japan(FORBES)
        self.assertEqual(items[0], {"title": "アマゾンが「エルゴ」を公開", "summary": "", "category": "AI",
                                    "link": "https://forbesjapan.com/articles/detail/109302",
                                    "published": "2026-12-07T10:00:00+09:00"})
        src = {"name": "Forbes JAPAN", "type": "forbes_japan", "lists": [
            {"url": "L", "filter": True, "always_categories": ["AI"], "max_pages": 3}]}
        out = self.run_collect(self.profile(src, keywords=["AI"]), {"L": FORBES})
        # キーワードに合わない記事と、期間より古い記事は落ちる。最古が期間より古いので 2 ページ目は読まない
        self.assertEqual([i["link"] for i in out["items"]], ["https://forbesjapan.com/articles/detail/109302"])
        self.assertEqual(out["errors"], [])

    def test_forbes_japan_reports_when_window_not_reached(self):
        recent = FORBES.replace("2026.12.1 8:00".encode(), "2026.12.7 8:00".encode())
        src = {"name": "Forbes JAPAN", "type": "forbes_japan", "lists": [{"url": "L", "max_pages": 2}]}
        out = self.run_collect(self.profile(src), {"L": recent, "L/page2": recent})
        self.assertEqual(out["count"], 3)
        self.assertIn("届かず", out["errors"][0])

    def test_forbes_japan_empty_page_is_an_error(self):
        src = {"name": "Forbes JAPAN", "type": "forbes_japan", "lists": [{"url": "L"}]}
        out = self.run_collect(self.profile(src), {"L": b"<html></html>"})
        self.assertIn("構造が変わった", out["errors"][0])


class ProfilesTest(unittest.TestCase):
    def test_bundled_profiles_load(self):
        self.assertEqual(collect.profile_names(), ["ai-news", "security"])
        for name in collect.profile_names():
            prof = collect.load_profile(name)
            self.assertEqual(prof["name"], name)
            self.assertTrue(prof["note"]["heading"].startswith("## "))
            self.assertTrue(all(collect.domains(prof)))

    def test_bundled_profiles_are_consistent(self):
        markers = []
        for name in collect.profile_names():
            prof = collect.load_profile(name)
            self.assertTrue((collect.ROOT / "curation" / (name + ".md")).is_file(), name)
            for src in prof["sources"]:
                self.assertIn(src["type"], sources.HANDLERS, "%s: %s" % (name, src["name"]))
            markers.append(prof["note"]["marker"])
        self.assertEqual(len(markers), len(set(markers)))

    def test_domains(self):
        self.assertEqual(collect.domains(collect.load_profile("ai-news"))[:2], ["forbesjapan.com", "rss.itmedia.co.jp"])
        self.assertIn("api.github.com", collect.domains(collect.load_profile("security")))


if __name__ == "__main__":
    unittest.main()
