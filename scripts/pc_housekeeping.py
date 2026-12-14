#!/usr/bin/env python3
"""pc_housekeeping.py: runs on the clipper PC (Task Scheduler, daily 09:30) since batch 12 (14 Dec 2026).
Does the mechanical parts of the Clipping HQ check without AI, so the check only reads one small file.

1. Content Rewards: opens each campaign page in C:\\Users\\clipper\\Clipper\\housekeeping\\cr_urls.txt and the
   submissions page in Google Chrome itself (headless, signed binary, so Windows Application Control allows it),
   with its OWN Chrome profile (clipper-secrets\\cr-chrome-profile, signed in once with --login), and saves each
   page's visible text (trimmed) plus the numbers it can recognise. Nothing goes to GitHub: money stays local.
2. Buffer: lists scheduled + failed posts through the Buffer API (key in clipper-secrets, same as pc_uploader.py),
   deletes failed posts whose slot passed more than 12 h ago (max 5 per run; they can't usefully go out any more),
   and reports badly timed posts, YouTube posts more than a day ahead and the queue per channel.

Output (local only): housekeeping\\latest.md (short, what the Clipping HQ check reads), housekeeping\\latest.json,
housekeeping\\housekeeping.log.

Usage:
  python pc_housekeeping.py            run both parts
  python pc_housekeeping.py --dry-run  run, but delete nothing in Buffer
  python pc_housekeeping.py --login    open Chrome with the Content Rewards profile to sign in once (close it after)
  python pc_housekeeping.py --only cr|buffer
"""
import html, json, os, re, subprocess, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from html.parser import HTMLParser
from datetime import tzinfo


class _Brussels(tzinfo):
    """Europe/Brussels without the tzdata package (Windows Python has no time-zone database): CET/CEST, EU rule
    (summer time from the last Sunday of March 01:00 UTC to the last Sunday of October 01:00 UTC)."""
    @staticmethod
    def _last_sunday(y, m):
        d = datetime(y, m, 31 if m in (3, 10) else 30)
        return d - timedelta(days=(d.weekday() + 1) % 7)

    def _dst_utc(self, utc_naive):
        y = utc_naive.year
        return self._last_sunday(y, 3).replace(hour=1) <= utc_naive < self._last_sunday(y, 10).replace(hour=1)

    def utcoffset(self, dt):
        # dt is local time here; good enough except in the hour around the switch
        return timedelta(hours=2) if self._dst_utc(dt.replace(tzinfo=None) - timedelta(hours=1)) else timedelta(hours=1)

    def dst(self, dt):
        return self.utcoffset(dt) - timedelta(hours=1)

    def tzname(self, dt):
        return "CEST" if self.dst(dt) else "CET"

    def fromutc(self, dt):
        u = dt.replace(tzinfo=None)
        return (u + (timedelta(hours=2) if self._dst_utc(u) else timedelta(hours=1))).replace(tzinfo=self)


try:
    from zoneinfo import ZoneInfo
    _BXL = ZoneInfo("Europe/Brussels")
except Exception:  # no tzdata on Windows: use the built-in rule
    _BXL = _Brussels()

HOME = os.environ.get("CLIPPER_HOME", r"C:\Users\clipper")
BASE = os.environ.get("HK_DIR", os.path.join(HOME, "Clipper", "housekeeping"))
SECRETS = os.environ.get("PCU_SECRETS", os.path.join(HOME, "clipper-secrets"))
PROFILE = os.path.join(SECRETS, "cr-chrome-profile")
BXL = _BXL
BUFFER_API = "https://api.buffer.com"
BUFFER_ORG = os.environ.get("BUFFER_ORG_ID", "6afef8e4668f7d3c7badb0ee")
CHANNELS = {"6afef955ece6dfde5f1e9729": "Instagram leonidadashcam123", "6b12972a8541f09ecb411a79": "Instagram dailystreamdosehq",
            "6afefa30ece6dfde5f1ea11f": "YouTube leonidadashcam123"}
SLOTS = {"18:00", "21:00", "02:00"}   # Brussels slots the clip tasks use (23:00 dropped 11 Dec 2026); others get flagged
SUBMISSIONS = "https://contentrewards.com/c/submissions"
DRY = "--dry-run" in sys.argv


def log(msg):
    os.makedirs(BASE, exist_ok=True)
    line = f"{datetime.now(BXL):%Y-%m-%d %H:%M:%S} {msg}"
    print(line)
    try:
        with open(os.path.join(BASE, "housekeeping.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ------------------------------------------------------------------ Content Rewards (headless Chrome)

def chrome_path():
    for p in [os.environ.get("CHROME_EXE", ""),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.join(os.environ.get("LOCALAPPDATA", ""), r"Google\Chrome\Application\chrome.exe"),
              "/usr/bin/google-chrome", "/usr/bin/chromium"]:
        if p and os.path.exists(p):
            return p
    raise RuntimeError("chrome.exe not found (set CHROME_EXE)")


class TextOf(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "li", "tr", "br", "h1", "h2", "h3", "h4", "section", "td", "th", "button", "a", "span"}

    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def page_text(dom):
    t = TextOf()
    t.feed(dom)
    lines = [re.sub(r"\s+", " ", html.unescape(x)).strip() for x in "".join(t.out).split("\n")]
    out, prev = [], None
    for ln in lines:
        if ln and ln != prev:
            out.append(ln)
        prev = ln
    return "\n".join(out)


def dump(url, timeout=120):
    cmd = [chrome_path(), "--headless=new", f"--user-data-dir={PROFILE}", "--disable-gpu", "--no-first-run",
           "--no-default-browser-check", "--virtual-time-budget=25000", "--window-size=1280,2400", "--dump-dom", url]
    r = subprocess.run(cmd, capture_output=True, timeout=timeout)
    dom = r.stdout.decode("utf-8", "replace")
    if not dom.strip():
        raise RuntimeError(f"empty page (chrome exit {r.returncode}: {r.stderr.decode('utf-8', 'replace')[-200:]})")
    return dom


MONEY = re.compile(r"\$\s?[\d,.]+[kK]?(?:\s*(?:of|/)\s*\$\s?[\d,.]+[kK]?)?")
COUNT = re.compile(r"\b(approved|pending|rejected|deleted|in review|flagged|paid|views|budget|left|remaining|paused|ended|closed|deadline)\b", re.I)


def found_bits(text):
    """Lines that carry the numbers the check needs (money, counts, status words). Short and literal."""
    keep = []
    for ln in text.split("\n"):
        if len(ln) > 160:
            continue
        if MONEY.search(ln) or (COUNT.search(ln) and re.search(r"\d", ln)) or re.search(r"\b(paused|ended|closed|out of budget)\b", ln, re.I):
            keep.append(ln)
    return keep[:40]


def counts_of(text):
    """Approved / pending / rejected counts as the submissions page shows them: 'Approved 3', 'Approved: 3',
    '3 approved', or a label line followed by a line holding only the number."""
    out, lines = {}, text.split("\n")
    for k in ("approved", "pending", "rejected", "deleted", "in review"):
        for i, ln in enumerate(lines):
            m = (re.fullmatch(rf"(?i)\s*{k}\s*[:\-]?\s*\(?(\d[\d,]*)\)?\s*", ln)
                 or re.fullmatch(rf"(?i)\s*(\d[\d,]*)\s+{k}\s*", ln))
            if not m and re.fullmatch(rf"(?i)\s*{k}\s*", ln) and i + 1 < len(lines):
                m = re.fullmatch(r"\s*(\d[\d,]*)\s*", lines[i + 1])
            if m:
                out[k.replace(" ", "_")] = int(m.group(1).replace(",", ""))
                break
    return out


def login_wall(text):
    low = text.lower()
    return (("sign in" in low or "log in" in low or "continue with google" in low)
            and not re.search(r"approved|pending|budget|per 1k|cpm|views", low))


def read_cr():
    urls = []
    path = os.path.join(BASE, "cr_urls.txt")
    if os.path.exists(path):
        for ln in open(path, encoding="utf-8"):
            ln = ln.strip()
            if ln and not ln.startswith("#"):
                parts = ln.split()
                urls.append((parts[0], parts[-1]) if len(parts) > 1 else (parts[0].rstrip("/").rsplit("/", 1)[-1], parts[0]))
    urls.append(("submissions", SUBMISSIONS))
    pages = []
    for cid, url in urls:
        item = {"id": cid, "url": url}
        try:
            text = page_text(dump(url))
            item["login_needed"] = login_wall(text)
            item["ok"] = not item["login_needed"]
            item["lines"] = found_bits(text)
            if cid == "submissions":
                item["counts"] = counts_of(text)
            item["text"] = text[:3000]
        except Exception as e:   # noqa: BLE001 - one page failing must not stop the others
            item.update(ok=False, error=str(e)[:300])
        log(f"cr {cid}: {'ok' if item.get('ok') else 'LOGIN NEEDED' if item.get('login_needed') else 'FAILED ' + item.get('error', '')}")
        pages.append(item)
    return pages


# ------------------------------------------------------------------ Buffer

def buffer_key():
    names = ["buffer_api_key.txt", "buffer_key.txt", "buffer_token.txt", "buffer.txt"]
    if os.path.isdir(SECRETS):
        names += sorted(n for n in os.listdir(SECRETS) if "buffer" in n.lower() and n.lower().endswith(".txt"))
    for n in names:
        p = os.path.join(SECRETS, n)
        if os.path.exists(p):
            k = open(p, encoding="utf-8").read().strip()
            if k:
                return k
    return None


def gql(query, variables, key):
    req = urllib.request.Request(BUFFER_API, data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                          "User-Agent": "clipper-housekeeping"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            d = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}") from None
    if d.get("errors"):
        raise RuntimeError(json.dumps(d["errors"])[:300])
    return d.get("data") or {}


POSTS = """query Q($input: PostsInput!) { posts(first: 100, input: $input) {
  edges { node { id status dueAt channelId text } } } }"""
DELETE = """mutation D($input: DeletePostInput!) { deletePost(input: $input) { __typename } }"""


def read_buffer(now):
    key = buffer_key()
    if not key:
        return {"ok": False, "error": "no Buffer API key file in clipper-secrets"}
    d = gql(POSTS, {"input": {"organizationId": BUFFER_ORG, "filter": {"status": ["scheduled", "error", "sending"]},
                              "sort": [{"field": "dueAt", "direction": "asc"}]}}, key)
    posts = [e["node"] for e in (d.get("posts") or {}).get("edges", [])]
    res = {"ok": True, "deleted": [], "delete_failed": [], "badly_timed": [], "youtube_far": [], "errors_kept": [], "queue": {}}
    for cid, name in CHANNELS.items():
        mine = sorted(datetime.fromisoformat(p["dueAt"].replace("Z", "+00:00")) for p in posts
                      if p.get("channelId") == cid and p.get("status") == "scheduled" and p.get("dueAt"))
        res["queue"][name] = {"scheduled": len(mine),
                              "hours_ahead": max(0, round((mine[-1] - now).total_seconds() / 3600)) if mine else 0}
    for p in posts:
        due = datetime.fromisoformat(p["dueAt"].replace("Z", "+00:00")) if p.get("dueAt") else None
        ch = CHANNELS.get(p.get("channelId"), p.get("channelId"))
        line = (p.get("text") or "").split("\n")[0][:60]
        if p.get("status") == "error":
            if due and now - due > timedelta(hours=12) and len(res["deleted"]) < 5:
                if DRY:
                    res["deleted"].append(f"(dry run) {ch} {due.astimezone(BXL):%d %b %H:%M} {line}")
                    continue
                try:
                    gql(DELETE, {"input": {"id": p["id"]}}, key)
                    res["deleted"].append(f"{ch} {due.astimezone(BXL):%d %b %H:%M} {line}")
                    log(f"buffer: deleted failed post {p['id']} ({ch}, due {due.isoformat()})")
                except Exception as e:   # noqa: BLE001
                    res["delete_failed"].append(f"{p['id']} {ch}: {str(e)[:150]}")
            else:
                res["errors_kept"].append(f"{p['id']} {ch} due {due.astimezone(BXL):%d %b %H:%M}" if due else f"{p['id']} {ch}")
        elif p.get("status") == "scheduled" and due:
            local = due.astimezone(BXL)
            if local.strftime("%H:%M") not in SLOTS:
                res["badly_timed"].append(f"{p['id']} {ch} {local:%a %d %b %H:%M} {line}")
            if "YouTube" in str(ch) and due - now > timedelta(days=1):
                res["youtube_far"].append(f"{p['id']} {local:%a %d %b %H:%M} {line}")
    return res


# ------------------------------------------------------------------ report

def report(now, cr, buf):
    L = [f"# Housekeeping {now.astimezone(BXL):%Y-%m-%d %H:%M} Brussels (pc_housekeeping.py, no AI)", ""]
    if cr is not None:
        L.append("## Content Rewards")
        login = [p["id"] for p in cr if p.get("login_needed")]
        if login:
            L.append(f"LOGIN NEEDED ({', '.join(login)}): run `python pc_housekeeping.py --login` on the clipper PC "
                     "and sign in to Content Rewards in the window that opens. Until then use Chrome for these pages.")
        for p in cr:
            if not p.get("ok"):
                if not p.get("login_needed"):
                    L.append(f"- {p['id']}: FAILED ({p.get('error', '?')}); read it in Chrome instead")
                continue
            L.append(f"- {p['id']} ({p['url']})" + (f" counts {json.dumps(p['counts'])}" if p.get("counts") else ""))
            for ln in p.get("lines", [])[:15]:
                L.append(f"    {ln}")
        L.append("")
    if buf is not None:
        L.append("## Buffer")
        if not buf.get("ok"):
            L.append(f"FAILED: {buf.get('error')}")
        else:
            L.append("Queue: " + "; ".join(f"{k} {v['scheduled']} scheduled, {v['hours_ahead']} h ahead" for k, v in buf["queue"].items()))
            for k, label in (("deleted", "Deleted failed posts (slot passed 12 h+)"), ("delete_failed", "Delete FAILED (delete these via the Buffer tools)"),
                             ("errors_kept", "Failed posts kept (slot not yet 12 h past)"), ("badly_timed", "Scheduled outside 18:00/21:00/23:00/02:00"),
                             ("youtube_far", "YouTube more than 1 day ahead")):
                if buf.get(k):
                    L.append(f"{label}: " + "; ".join(buf[k]))
    return "\n".join(L) + "\n"


def main():
    os.makedirs(BASE, exist_ok=True)
    if "--login" in sys.argv:
        os.makedirs(PROFILE, exist_ok=True)
        print("Sign in to Content Rewards in the Chrome window that opens, then close that window.")
        subprocess.run([chrome_path(), f"--user-data-dir={PROFILE}", "--no-first-run", "https://contentrewards.com/"])
        return
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    now = datetime.now(timezone.utc)
    cr = buf = None
    if only in (None, "cr"):
        try:
            cr = read_cr()
        except Exception as e:   # noqa: BLE001
            cr = [{"id": "all", "url": "", "ok": False, "error": str(e)[:300]}]
            log(f"cr FAILED: {e}")
    if only in (None, "buffer"):
        try:
            buf = read_buffer(now)
        except Exception as e:   # noqa: BLE001
            buf = {"ok": False, "error": str(e)[:300]}
            log(f"buffer FAILED: {e}")
    out = {"at": now.isoformat(timespec="seconds"), "content_rewards": cr, "buffer": buf}
    with open(os.path.join(BASE, "latest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    text = report(now, cr, buf)
    with open(os.path.join(BASE, "latest.md"), "w", encoding="utf-8") as f:
        f.write(text)
    log(f"done: latest.md {len(text)} bytes")


if __name__ == "__main__":
    main()
