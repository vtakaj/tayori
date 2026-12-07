"""ソースの種類ごとの取得処理。

プロファイルの sources[].type がここの HANDLERS のキーに対応する。
各ハンドラは (source, ctx) を受け取り、記事の dict（title, link, published, summary ほか）を返す。
期間での絞り込み、重複の除去、source 名の付与は collect.py が行う。
"""
import json
import re
import subprocess
import time
from datetime import datetime
from urllib.parse import urlparse

from .feeds import JST, SUMMARY_MAX, parse_date, parse_feed, strip_tags
from .fetch import fetch

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
GHSA_URL = "https://api.github.com/advisories?type=reviewed&severity={}&per_page=50"


def feed(source, ctx):
    """RSS / Atom。filter が true のフィードは、見出しと概要をプロファイルのキーワードで絞る。"""
    items = []
    for it in parse_feed(fetch(source["url"])):
        revision = it.pop("revision")
        # MSRC は既存 CVE の改訂も流れてくるので、新規公開（Revision 1.0）だけにする
        if source.get("only_first_revision") and float(revision or 1) > 1:
            continue
        if any(it["summary"].startswith(p) for p in source.get("exclude_summary_prefixes", [])):
            continue
        if source.get("filter") and not ctx.matches(it["title"] + " " + it["summary"]):
            continue
        items.append(it)
    return items


def feed_hosts(source):
    return [urlparse(source["url"]).hostname]


def parse_forbes_japan(data):
    """一覧ページの <li class=articles-list__item> から記事を取り出す。日時は日本時間。"""
    page = data.decode("utf-8", "replace")
    items = []
    for block in re.findall(r"<li class=articles-list__item>(.*?)</li>", page, re.S):
        link = re.search(r'href="?(/articles/detail/\d+)', block)
        date = re.search(r"<p class=date>(\d{4})\.(\d{1,2})\.(\d{1,2}) (\d{1,2}):(\d{2})</p>", block)
        title = re.search(r"<p class=tit>(.*?)</p>", block, re.S)
        cate = re.search(r"<p class=cate>(.*?)</p>", block, re.S)
        if not (link and date and title):
            continue
        items.append({
            "title": strip_tags(title.group(1)),
            "link": "https://forbesjapan.com" + link.group(1),
            "published": datetime(*map(int, date.groups()), tzinfo=JST).isoformat(),
            "summary": "",
            "category": strip_tags(cate.group(1)) if cate else "",
        })
    return items


def forbes_japan(source, ctx):
    """Forbes JAPAN。RSS がないので一覧ページ（1 ページ 10 件）を、対象期間の始まりまでたどる。

    robots.txt が禁じている /articles/search と /ajax は使わない。
    """
    items = []
    for lst in source["lists"]:
        oldest = None
        for page in range(1, lst.get("max_pages", 8) + 1):
            url = lst["url"] if page == 1 else f"{lst['url']}/page{page}"
            found = parse_forbes_japan(fetch(url))
            if not found:  # ページの構造が変わると 0 件になるので、失敗として知らせる
                raise ValueError(f"{url} から記事を 1 件も取り出せなかった（ページの構造が変わった可能性）")
            for it in found:
                if (not lst.get("filter") or it["category"] in lst.get("always_categories", [])
                        or ctx.matches(it["title"])):
                    items.append(it)
            oldest = min(parse_date(it["published"]) for it in found)
            if oldest < ctx.since:  # 対象期間の始まりまで読んだ
                break
            time.sleep(ctx.page_interval)  # 相手のサーバーに続けてアクセスしない
        else:
            ctx.warn(f"{source['name']} ({lst['url']}): {lst.get('max_pages', 8)} ページ読んでも対象期間の"
                     f"始まりに届かず、古い記事を拾えていない可能性がある（読んだ最古 {oldest.astimezone(JST):%m/%d %H:%M}）")
    return items


def forbes_japan_hosts(source):
    return [urlparse(lst["url"]).hostname for lst in source["lists"]]


def cisa_kev(source, ctx):
    """CISA の「悪用が確認された脆弱性」カタログ。dateAdded は日付だけなので、プロファイル側で grace_hours を付ける。"""
    items = []
    for v in json.loads(fetch(KEV_URL)).get("vulnerabilities", []):
        items.append({
            "title": f"{v['cveID']} {v.get('vendorProject', '')} {v.get('product', '')}: "
                     f"{v.get('vulnerabilityName', '')}",
            "link": f"https://nvd.nist.gov/vuln/detail/{v['cveID']}",
            "published": v.get("dateAdded", ""),
            "summary": v.get("shortDescription", "")[:SUMMARY_MAX],
            "ransomware": v.get("knownRansomwareCampaignUse", ""),
        })
    return items


def _github_token():
    # 未認証の GitHub API は 60 回/時の上限を共有 IP で使い切ることがあるので gh のトークンを使う
    try:
        return subprocess.run(["gh", "auth", "token"], check=True, capture_output=True,
                              text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def github_advisory(source, ctx):
    """GitHub Advisory Database のレビュー済みアドバイザリ。severities ごとに新しい 50 件を見る。"""
    token = _github_token()
    headers = ["Accept: application/vnd.github+json"] + ([f"Authorization: Bearer {token}"] if token else [])
    items = []
    for severity in source.get("severities", ["critical", "high"]):
        try:
            advisories = json.loads(fetch(GHSA_URL.format(severity), headers))
        except Exception as e:  # 片方の重大度が失敗しても、もう片方は使う
            ctx.warn(f"{source['name']} ({severity}): {e}")
            continue
        for a in advisories:
            pkgs = sorted({f"{v['package']['ecosystem']}/{v['package']['name']}"
                           for v in a.get("vulnerabilities") or [] if v.get("package")})
            items.append({
                "title": f"[{severity}] {a.get('cve_id') or a['ghsa_id']} {a.get('summary', '')}",
                "link": a["html_url"],
                "published": a.get("published_at", ""),
                "summary": (", ".join(pkgs) + " — " + (a.get("description") or ""))[:SUMMARY_MAX],
            })
    return items


# type -> (取得する関数, アクセスするホストを返す関数)
HANDLERS = {
    "feed": (feed, feed_hosts),
    "forbes_japan": (forbes_japan, forbes_japan_hosts),
    "cisa_kev": (cisa_kev, lambda s: [urlparse(KEV_URL).hostname]),
    "github_advisory": (github_advisory, lambda s: [urlparse(GHSA_URL).hostname]),
}
