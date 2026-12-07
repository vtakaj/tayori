"""デイリーノートへの書き込み。

ダイジェストは `<!-- 名前:日付 -->` と `<!-- 名前:日付 end -->` のマーカーで囲む。
同じ日のマーカーがあればその間だけを置き換え、なければファイルの末尾に足す。
マーカーの外（手書きの内容や、ほかの自動処理のブロック）には触らない。
"""
import fcntl
import os
import re
import tempfile
from contextlib import contextmanager


def block_text(marker, day, heading, body):
    return f"<!-- {marker}:{day} -->\n{heading}\n{body.strip()}\n<!-- {marker}:{day} end -->\n"


def merge(text, marker, day, heading, body):
    """ノートの本文 text にダイジェストを入れた新しい本文を返す。"""
    start, end = f"<!-- {marker}:{day} -->", f"<!-- {marker}:{day} end -->"
    block = block_text(marker, day, heading, body)

    # 1. 同じ日のマーカーがある: その間だけを置き換える
    i = text.find(start)
    j = text.find(end, i) if i >= 0 else -1
    if i >= 0 and j >= 0:
        j += len(end)
        if text[j:j + 1] == "\n":
            j += 1
        return text[:i] + block + text[j:]

    # 2. マーカーを付ける前の形式（見出しだけ）のセクションがある: 次の「## 」見出しの直前までを置き換える
    lines = text.splitlines(keepends=True)
    for n, line in enumerate(lines):
        if line.rstrip("\n") == heading:
            m = next((k for k in range(n + 1, len(lines)) if re.match(r"## ", lines[k])), len(lines))
            tail = "".join(lines[m:])
            return "".join(lines[:n]) + block + ("\n" + tail if tail else "")

    # 3. どちらもない: 末尾に足す
    return text.rstrip("\n") + "\n\n" + block


@contextmanager
def _locked(lock_path):
    # tayori 同士の書き込みが重ならないようにする。ほかの自動処理はこのロックを見ないので、
    # 読んでから書くまでの時間を短くしておく
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with open(lock_path, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def put(cfg, marker, heading, body, day, dry_run=False):
    """day（YYYY-MM-DD）のデイリーノートにダイジェストを書く。ノートがなければテンプレートから作る。"""
    if not body.strip():
        raise SystemExit("本文が空なので書き込まない")
    if "<!-- " + marker + ":" in body:
        raise SystemExit("本文にマーカーを含めない（マーカーと見出しは put が付ける）")
    if any(line.startswith("## ") or line.startswith("# ") for line in body.splitlines()):
        raise SystemExit("本文に「# 」「## 」の見出しを含めない（小見出しは「### 」にする）")

    note = cfg["vault"] / cfg["daily_notes"] / f"{day}.md"
    with _locked(cfg["vault"] / cfg["state_dir"] / ".lock"):
        if note.exists():
            text = note.read_text(encoding="utf-8")
        else:
            text = (cfg["vault"] / cfg["template"]).read_text(encoding="utf-8")
        new = merge(text, marker, day, heading, body)
        if dry_run:
            return note, new
        # 書きかけのファイルを Obsidian に読ませないよう、別名で書いてから置き換える
        fd, tmp = tempfile.mkstemp(dir=note.parent, prefix=".tayori-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(new)
            if note.exists():
                os.chmod(tmp, note.stat().st_mode & 0o777)
            else:
                os.chmod(tmp, 0o644)
            os.replace(tmp, note)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    return note, new


def links_in(body):
    """本文の Markdown リンクの URL。載せた記事の記録に使う。"""
    return re.findall(r"\]\((https?://[^)\s]+)\)", body)
