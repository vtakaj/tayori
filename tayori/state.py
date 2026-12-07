"""過去のダイジェストに載せた記事の記録。次の日に同じ記事をもう一度載せないために使う。

Vault の中（config.json の state_dir）に、プロファイルごとの JSON で持つ。
形式: {"reported": {"https://...": "2026-12-07", ...}}
"""
import json
from datetime import date, timedelta

KEEP_DAYS = 14


def _path(cfg, profile_name):
    return cfg["vault"] / cfg["state_dir"] / f"{profile_name}.json"


def load_reported(cfg, profile_name):
    try:
        return json.loads(_path(cfg, profile_name).read_text(encoding="utf-8")).get("reported", {})
    except (OSError, ValueError):
        return {}


def save_reported(cfg, profile_name, links, day):
    """day のダイジェストに載せた URL を記録する。初めて載せた日を残し、古い記録は捨てる。"""
    reported = load_reported(cfg, profile_name)
    oldest = (date.fromisoformat(day) - timedelta(days=KEEP_DAYS)).isoformat()
    reported = {u: d for u, d in reported.items() if d >= oldest}
    for u in links:
        reported.setdefault(u, day)
    path = _path(cfg, profile_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"reported": reported}, ensure_ascii=False, indent=1), encoding="utf-8")
