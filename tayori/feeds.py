"""RSS 2.0 / RSS 1.0（RDF）/ Atom の解析と、日付・文字列の小道具。"""
import html
import re
import unicodedata
import xml.etree.ElementTree as ET
import xml.parsers.expat
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

JST = timezone(timedelta(hours=9))
SUMMARY_MAX = 400


def parse_date(text):
    """ISO 8601 と RFC 2822 の日時を読む。タイムゾーンがなければ UTC とみなす。読めなければ None。"""
    if not text:
        return None
    text = text.strip()
    try:
        dt = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        try:
            dt = parsedate_to_datetime(text)
        except (TypeError, ValueError):
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def strip_tags(text):
    text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or "")))
    # 制御文字と不可視の書式文字（ゼロ幅、書字方向の上書き、タグ文字）を落とす。
    # 目に見えない指示を、要約を書く Claude に読ませないため
    return "".join(c for c in text if unicodedata.category(c) not in ("Cc", "Cf")).strip()


def _reject_entity_declarations(data):
    # 標準の expat（macOS の Python 3.9 は 2.2.8）は、実体を入れ子にして展開させる攻撃
    # （billion laughs）を防がない。フィードに実体の宣言は要らないので、あれば解析しない
    def refuse(*args):
        raise ValueError("実体の宣言（<!ENTITY>）を含むフィードは解析しない")

    parser = xml.parsers.expat.ParserCreate()
    parser.EntityDeclHandler = refuse
    try:
        parser.Parse(data, True)
    except xml.parsers.expat.ExpatError:
        pass  # 形式の誤りは、あとの ET.fromstring に報告させる


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _child_text(el, *names):
    for c in el:
        if _local(c.tag) in names:
            text = "".join(c.itertext()).strip()  # 子要素（<b> など）の中の文字も拾う
            if text:
                return text
    return ""


def parse_feed(data):
    """フィードの item / entry を dict のリストにする。source は呼び出し側で付ける。"""
    _reject_entity_declarations(data)
    root = ET.fromstring(data)
    items = []
    for el in root.iter():
        if _local(el.tag) not in ("item", "entry"):
            continue
        link = _child_text(el, "link")
        if not link:
            for c in el:
                if _local(c.tag) == "link" and c.get("href"):
                    link = c.get("href")
                    break
        items.append({
            "title": strip_tags(_child_text(el, "title")),
            "link": link,
            "published": _child_text(el, "pubDate", "date", "published", "updated", "issued"),
            "summary": strip_tags(_child_text(el, "description", "summary", "content"))[:SUMMARY_MAX],
            "revision": el.get("Revision"),  # MSRC だけが持つ。ほかは None
        })
    return items
