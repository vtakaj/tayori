# tayori（便り）

ニュースを集めて、Obsidian のデイリーノートに毎朝のダイジェストを届ける仕組み。

集めるところと書き込むところは Python のコマンドが行い、どの記事を選んでどう要約するかは Claude（定期タスク）が行う。

    定期タスク ─→ tayori collect ─→ Claude が選んで要約 ─→ tayori put ─→ デイリーノート
                  （profiles/）      （curation/）

## 構成

| 場所 | 中身 |
|---|---|
| `profiles/<名前>.json` | 何を集めるか。ソースの一覧、対象期間、キーワード、ノートの見出しとマーカー |
| `curation/PROCEDURE.md` | ダイジェストを作る手順（全プロファイル共通） |
| `curation/<名前>.md` | どの記事を選び、どの小見出しに分けるか |
| `tayori/` | コマンドの本体。標準ライブラリだけで動く（Python 3.9 以上と curl） |
| `config.json` | Vault の場所、デイリーノートとテンプレートのパス、状態ファイルの置き場。自分の環境の値なので git に入れない |
| `tests/` | 単体テスト |

今あるプロファイルは `security`（セキュリティ情報）と `ai-news`（AI ニュース）。

## 準備

    cp config.example.json config.json

`config.json` の `vault` を、自分の Obsidian の Vault の場所に書き換える。

## 使い方

    python3 -I bin/tayori profiles                        # プロファイルの一覧
    python3 -I bin/tayori domains ai-news                 # アクセス先のホスト
    python3 -I bin/tayori collect ai-news --out out.json  # 記事を集める
    python3 -I bin/tayori put ai-news --file body.md      # デイリーノートに書く
    python3 -I bin/tayori put ai-news --file body.md --dry-run   # 書かずに結果だけ見る

- `collect` は、月曜は直近 72 時間（週末分）、ほかの日は 30 時間をさかのぼる。`--hours` で変えられる
- 1 つのソースが失敗しても全体は止まらない。失敗は出力の `errors` に入る
- `put` は本文を `<!-- 名前:日付 -->` のマーカーで囲んでノートの末尾に足す。同じ日のマーカーがあれば、その間だけを置き換える。マーカーの外には触らない
- `put` は本文に載せた URL を Vault の `.claude/state/tayori/<名前>.json` に記録する。次の日の `collect` は、載せたことのある記事に `reported_on` を付ける

## ソースの種類

| type | 対象 | 主なオプション |
|---|---|---|
| `feed` | RSS 2.0 / RSS 1.0 / Atom | `filter`: true にすると、プロファイルの `keywords` に合う記事だけにする |
| `forbes_japan` | Forbes JAPAN の一覧ページ（RSS がないため） | `lists[]`: 一覧の URL、`max_pages`、`filter`、`always_categories` |
| `cisa_kev` | CISA の「悪用が確認された脆弱性」カタログ | `grace_hours`: 日付しかないソースのために、期間を前に延ばす |
| `github_advisory` | GitHub Advisory Database | `severities`。`gh auth token` が使えればそのトークンを使う |

## 新しいダイジェストを足す

1. `profiles/<名前>.json` を作る（`ai-news.json` をまねる）
2. `curation/<名前>.md` に、選ぶ基準と小見出しを書く
3. `python3 -I bin/tayori collect <名前>` で、取得できることと `errors` が空であることを確かめる
4. 定期タスクを作る。指示文は次の 2 行でよい

       （tayori を置いた場所）/curation/PROCEDURE.md と curation/<名前>.md を読み、
       プロファイル <名前> のダイジェストを作ってください。

RSS がないサイトを足すときは、`tayori/sources.py` に取得の関数を書いて `HANDLERS` に登録する。

## テスト

    bin/check

単体テストとコマンドの起動確認を行う。ネットワークと Vault には触れない。開発のルールは `CLAUDE.md` にある。
