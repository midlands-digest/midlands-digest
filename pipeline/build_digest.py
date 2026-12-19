"""Fetch public sources, have Claude summarize them, and write data/digest.json.

Env:  ANTHROPIC_API_KEY (required), MODEL (optional), CONTACT (optional, added to the bot's User-Agent),
      AUTO_PUBLISH=1 to publish without the approval step.

Without AUTO_PUBLISH the result goes to data/pending.json. Rename it to digest.json to approve it.
With AUTO_PUBLISH=1 a thin run (fewer than MIN_ITEMS items) is still held back in pending.json.
"""
import json, os, io, datetime, pathlib, requests, feedparser
from urllib.parse import urljoin
from pypdf import PdfReader
from bs4 import BeautifulSoup
import anthropic

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
MIN_ITEMS = 8
client = anthropic.Anthropic()
_contact = os.environ.get("CONTACT", "")
HEADERS = {"User-Agent": "MidlandsDigestBot/1.0" + (f" (+contact: {_contact})" if _contact else "")}


def pdf_text(url, pages=8, limit=5000):
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    reader = PdfReader(io.BytesIO(r.content))
    return " ".join((pg.extract_text() or "") for pg in reader.pages[:pages])[:limit]


def fetch_text(src):
    r = requests.get(src["url"], headers=HEADERS, timeout=30)
    r.raise_for_status()
    if src["type"] == "rss":
        feed = feedparser.parse(r.text)
        return "\n".join(f"{e.get('title','')} - {e.get('summary','')} ({e.get('link','')})" for e in feed.entries[:15])
    soup = BeautifulSoup(r.text, "html.parser")
    if src["type"] == "pdf_list":
        links = [urljoin(src["url"], a["href"]) for a in soup.find_all("a", href=True)
                 if a["href"].lower().endswith(".pdf") and src.get("link_filter", "") in a["href"]]
        if not links:
            return ""
        return pdf_text(links[0], pages=1000, limit=12000)
    for t in soup(["script", "style", "nav", "footer"]):
        t.decompose()
    return soup.get_text(" ", strip=True)[:12000]


PROMPT = """You write a short daily digest for local readers. Today's date is %s. From the source text below, pick up to 3 items that are NEW and useful to residents or parents.
Rules: summarize in your own words (max 2 sentences each), never copy sentences from the source, include only facts stated in the text, skip anything uncertain. Skip events that ended before today's date. If an event date has no year, assume its next upcoming occurrence and do not skip it for that reason. Skip promotions, discounts and advertising; only include events, deadlines and announcements. Do not state facts about an organization (such as where it is headquartered) unless the source text says so.
Return only JSON: a list of {"title": str, "summary": str, "url": str, "areas": [str]}.
For "areas" use only these values: "all", "richland-one", "richland-two", "lex-rich-5", "council-1" through "council-11". If the item names a county council district or one school district, list just those. Otherwise use %s. Use the source page URL if no better link exists. Return [] if nothing qualifies.
Source name: %s
Source text:
%s"""


def summarize(src, text):
    default = json.dumps(src.get("areas", ["all"]))
    msg = client.messages.create(model=MODEL, max_tokens=4000,
        messages=[{"role": "user", "content": PROMPT % (datetime.date.today().isoformat(), default, src["name"], text)}])
    raw = "".join(b.text for b in msg.content if b.type == "text").strip().removeprefix("```json").removesuffix("```").strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return []


def main():
    sources = json.loads((ROOT / "pipeline" / "sources.json").read_text())
    out = {"sample": False, "updated": datetime.datetime.now().astimezone().isoformat(), "feeds": {}}
    for feed, srcs in sources.items():
        if feed.startswith("_"):
            continue
        sections = {}
        for src in srcs:
            try:
                items = summarize(src, fetch_text(src))
            except Exception as e:
                print(f"skip {src['name']}: {e}")
                continue
            print(f"{src['name']}: {len(items)} items")
            for it in items:
                it.update(source=src["name"], tag=src["tag"])
                it["url"] = it.get("url") or src["url"]
                it.setdefault("areas", src.get("areas", ["all"]))
                sections.setdefault(src["section"], []).append(it)
        out["feeds"][feed] = {"sections": [{"title": t, "items": i} for t, i in sections.items()]}
    total = sum(len(s["items"]) for f in out["feeds"].values() for s in f["sections"])
    auto = os.environ.get("AUTO_PUBLISH") == "1"
    if auto and total < MIN_ITEMS:
        print(f"only {total} items (minimum {MIN_ITEMS}); holding this run in pending.json")
        auto = False
    target = "digest.json" if auto else "pending.json"
    (ROOT / "data" / target).write_text(json.dumps(out, indent=2))
    print(f"wrote data/{target} ({total} items)")


if __name__ == "__main__":
    main()
