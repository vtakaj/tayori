"""tayori のコマンドライン。

  tayori profiles                    プロファイルの一覧
  tayori domains <profile>           アクセス先のホスト（サンドボックスの allowed_domains 用）
  tayori collect <profile>           記事を集めて JSON を出す
  tayori put <profile> < 本文.md     デイリーノートにダイジェストを書く
"""
import argparse
import json
import sys
from datetime import date, datetime

from . import collect as collect_mod
from . import note, state
from .feeds import JST


def main(argv=None):
    ap = argparse.ArgumentParser(prog="tayori", description="ニュースを集めて、デイリーノートに届ける")
    sub = ap.add_subparsers(dest="command", required=True)

    sub.add_parser("profiles", help="プロファイルの一覧")

    p = sub.add_parser("domains", help="アクセス先のホストをカンマ区切りで出す")
    p.add_argument("profile")

    p = sub.add_parser("collect", help="記事を集めて JSON を出す")
    p.add_argument("profile")
    p.add_argument("--hours", type=int, help="さかのぼる時間。省略するとプロファイルの設定（月曜は週末分）")
    p.add_argument("--out", help="出力先のファイル。省略すると標準出力")

    p = sub.add_parser("put", help="デイリーノートにダイジェストを書く（本文は標準入力か --file）")
    p.add_argument("profile")
    p.add_argument("--file", help="本文のファイル。省略すると標準入力")
    p.add_argument("--date", help="書き込む日（YYYY-MM-DD）。省略すると今日")
    p.add_argument("--dry-run", action="store_true", help="書き込まず、書き込み後のノートを標準出力に出す")

    args = ap.parse_args(argv)

    if args.command == "profiles":
        for name in collect_mod.profile_names():
            prof = collect_mod.load_profile(name)
            print(f"{name}\t{prof['title']}\t{len(prof['sources'])} ソース")
        return 0

    profile = collect_mod.load_profile(args.profile)

    if args.command == "domains":
        print(", ".join(collect_mod.domains(profile)))
        return 0

    if args.command == "collect":
        result = collect_mod.run(args.profile, args.hours)
        text = json.dumps(result, ensure_ascii=False, indent=1)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(text)
            print(f"{result['count']} 件を {args.out} に出力（対象期間 直近 {result['hours']} 時間、"
                  f"取得失敗 {len(result['errors'])} 件）")
        else:
            print(text)
        return 0

    if args.command == "put":
        cfg = collect_mod.load_config()
        body = open(args.file, encoding="utf-8").read() if args.file else sys.stdin.read()
        day = args.date or datetime.now(JST).date().isoformat()
        try:  # 日付はファイル名になるので、形を確かめる（../ を通さない）
            if date.fromisoformat(day).isoformat() != day:
                raise ValueError(day)
        except ValueError:
            raise SystemExit(f"--date は YYYY-MM-DD で指定する: {day}")
        path, new = note.put(cfg, profile["note"]["marker"], profile["note"]["heading"], body, day,
                             dry_run=args.dry_run)
        if args.dry_run:
            print(new, end="")
            return 0
        try:
            state.save_reported(cfg, profile["name"], note.links_in(body), day)
        except OSError as e:  # ノートには書けているので、記録の失敗では止めない
            print(f"載せた記事の記録に失敗: {e}", file=sys.stderr)
        print(path)
        return 0
    return 1
