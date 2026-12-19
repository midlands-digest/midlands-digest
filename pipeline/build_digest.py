"""Fetch public sources, have Claude summarize them, and write data/digest.json.

Setup:  pip install requests beautifulsoup4 feedparser pypdf anthropic
Env:    ANTHROPIC_API_KEY (required), MODEL (optional), AUTO_PUBLISH=1 to skip the approval step.

Without AUTO_PUBLISH the result is written to data/pending.json. Rename it to digest.json to approve it.
"""
import json, os, io, datetime, pathlib, requests, feedparser
from urllib.parse import urljoin
from pypdf import PdfReader
from bs4 import BeautifulSoup
import anthropic

ROOT = pathlib.Path(__file__).resolve().parent.parent
MODEL = os.environ.get("MODEL", "claude-sonnet-5-5")
client = anthropic.Anthropic()
HEADERS = {"User-Agent": "MidlandsDigestBot/1.0 (+contact: chip.n.daniels@gmail.com)"}


def pdf_text(url, pages=8, limit=5000):
    r = requests.get(url, headers=HEADERS, timeout=120)
    r.raise_for_status()
    reader = PdfReader(io.BytesIO(r.content))
    return " ".join((pg.extract_text() or "") for pg in reader.pages[:pages])[:limit]


def meeting_list_text(soup, src):
    pages = []
    for a in soup.find_all("a", href=True):
        h = urljoin(src["url"], a["href"])
        if "/Meetings/20" in h and h not in pages:
            pages.append(h)
    parts = []
    for page in pages[:6]:
        try:
            mp = requests.get(page, headers=HEADERS, timeout=30)
            mp.raise_for_status()
            ms = BeautifulSoup(mp.text, "html.parser")
            pdfs = [urljoin(page, a["href"]) for a in ms.find_all("a", href=True)
                    if ".pdf" in a["href"].lower()]
            if not pdfs:
                continue
            parts.append("MEETING PAGE URL: " + page + "\n" + pdf_text(pdfs[0]))
        except Exception as e:
            print("  meeting skip " + page + ": " + str(e))
    return "\n\n".join(parts)[:12000]


def fetch_text(src):
    r = requests.get(src["url"], headers=HEADERS, timeout=30)
    r.raise_for_status()
    if src["type"] == "rss":
        feed = feedparser.parse(r.text)
        return "\n".join(f"{e.get('title','')} - {e.get('summary','')} ({e.get('link','')})" for e in feed.entries[:15])
    soup = BeautifulSoup(r.text, "html.parser")
    if src["type"] == "meeting_list":
        return meeting_list_text(soup, src)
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
Rules: summarize in your own words (max 2 sentences each), never copy sentences from the source, include only facts stated in the text, skip anything uncertain. Skip events that ended before today's date. If an event date has no year, assume its next upcoming occurrence and do not skip it for that reason.  Skip promotions, discounts and advertising; only include events, deadlines and announcements. Do not state facts about an organization (such as where it is headquartered) unless the source text says so.
Return only JSON: a list of {"title": str, "summary": str, "url": str, "areas": [str]}.
For "areas" use only these values: "all", "richland-one", "richland-two", "lex-rich-5", "council-1" through "council-11". If the item names a county council district or one school district, list just those. Otherwise use %s. Use the source page URL if no better link exists (for meeting text, use the MEETING PAGE URL). Return [] if nothing qualifies.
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
    target = "digest.json" if os.environ.get("AUTO_PUBLISH") == "1" else "pending.json"
    (ROOT / "data" / target).write_text(json.dumps(out, indent=2))
    print("wrote data/" + target)


if __name__ == "__main__":
    main()
