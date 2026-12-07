"""プロファイルに書かれたソースを集め、対象期間の記事を 1 つの dict にまとめる。"""
import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import state
from .feeds import JST, parse_date
from .sources import HANDLERS

ROOT = Path(__file__).resolve().parent.parent
PROFILES = ROOT / "profiles"


def load_config():
    path = ROOT / "config.json"
    if not path.exists():
        raise SystemExit("config.json がない。config.example.json を写して、vault を自分の Vault の場所にする")
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["vault"] = Path(cfg["vault"]).expanduser()
    return cfg


def profile_names():
    return sorted(p.stem for p in PROFILES.glob("*.json"))


def load_profile(name):
    path = PROFILES / f"{name}.json"
    # 名前はファイルのパスになるので、英小文字・数字・ハイフンだけにする（../ を通さない）
    if not re.match(r"[a-z0-9][a-z0-9-]*$", name) or not path.exists():
        raise SystemExit(f"プロファイル {name} がない。使えるのは: {', '.join(profile_names())}")
    profile = json.loads(path.read_text(encoding="utf-8"))
    for s in profile["sources"]:
        if s["type"] not in HANDLERS:
            raise SystemExit(f"{path.name}: ソース {s['name']} の type {s['type']} は未対応")
    return profile


def window_hours(profile, now, override=None):
    """さかのぼる時間。月曜は週末分を含める。"""
    if override:
        return override
    hours = profile["hours"]
    return hours.get("monday", hours["default"]) if now.weekday() == 0 else hours["default"]


def domains(profile):
    """サンドボックスの allowed_domains に渡す、アクセス先のホスト一覧。"""
    hosts = []
    for s in profile["sources"]:
        for h in HANDLERS[s["type"]][1](s):
            if h not in hosts:
                hosts.append(h)
    return hosts


class Context:
    def __init__(self, since, keywords, page_interval=1.0):
        self.since = since
        self.page_interval = page_interval
        self.errors = []
        self._keywords = re.compile("|".join(keywords), re.IGNORECASE) if keywords else None

    def matches(self, text):
        return bool(self._keywords and self._keywords.search(text))

    def warn(self, message):
        self.errors.append(message)


def collect(profile, hours=None, now=None, reported=None):
    """ソースを順に取得する。1 つのソースが失敗しても全体は止めず、errors に残す。

    reported は {URL: 掲載日} で、過去のダイジェストに載せた記事に reported_on を付ける。
    """
    now = now or datetime.now(timezone.utc)
    hours = window_hours(profile, now.astimezone(JST), hours)
    since = now - timedelta(hours=hours)
    ctx = Context(since, profile.get("keywords", []))
    today = now.astimezone(JST).date().isoformat()
    reported = reported or {}

    items, seen = [], set()
    for source in profile["sources"]:
        try:
            found = HANDLERS[source["type"]][0](source, ctx)
        except Exception as e:
            ctx.warn(f"{source['name']}: {e}")
            continue
        limit = since - timedelta(hours=source.get("grace_hours", 0))
        for it in found:
            dt = parse_date(it["published"])
            if not dt or dt < limit or it["link"] in seen:
                continue
            # リンクはノートに載るので、http(s) だけにする（obsidian:// や javascript: を通さない）
            if not re.match(r"https?://[^\s()<>\[\]]+$", it["link"] or ""):
                continue
            seen.add(it["link"])
            it = {"source": source["name"], **it, "published": dt.astimezone(JST).isoformat()}
            if reported.get(it["link"], today) < today:
                it["reported_on"] = reported[it["link"]]
            items.append(it)

    items.sort(key=lambda it: it["published"], reverse=True)
    return {"profile": profile["name"], "since": since.astimezone(JST).isoformat(), "hours": hours,
            "sources": [s["name"] for s in profile["sources"]],
            "count": len(items), "errors": ctx.errors, "items": items}


def run(name, hours=None):
    profile = load_profile(name)
    return collect(profile, hours, reported=state.load_reported(load_config(), name))
