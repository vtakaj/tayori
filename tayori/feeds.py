"""RSS 2.0 / RSS 1.0（RDF）/ Atom の解析と、日付・文字列の小道具。"""
import html
import re
import xml.etree.ElementTree as ET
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
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", text or ""))).strip()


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
