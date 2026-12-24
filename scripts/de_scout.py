#!/usr/bin/env python3
"""de_scout.py --collect | --score [--min-avg 30] [--max-avg 1000] [--lang de|en]
--lang en (24 Dec 2026): same scout for English GTA 6 streams, in state/en_scout, only streams with 20+ viewers.
Finds fast-growing German GTA 6 streamers on Twitch before other clippers do.

--collect (hourly): every German-language live stream in the GTA 6 category is sampled once.
          Per streamer per day it keeps: hourly samples, viewer sum, peak, last title, display name.
          Once a day it also stores each seen streamer's follower total.
          -> state/de_scout/daily/YYYY-MM-DD.json, state/de_scout/followers.json
--score   (weekly): ranks streamers in the size band on growth (avg viewers + followers, last 14 days
          vs the 14 before), consistency (hours and days streamed) and competition (other YouTube
          channels already posting "<name> GTA 6" videos in the last 30 days).
          -> state/de_scout/shortlist.md (for Claude and Jeroen) and shortlist.json

Secrets: TWITCH_CLIENT_ID, TWITCH_CLIENT_SECRET (app access token, no user login), YT_API_KEY (competition
check; skipped without it). Only public data is stored."""
import sys, os, json, math, urllib.request, urllib.parse, urllib.error
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "state", "de_scout")
DAILY = os.path.join(DIR, "daily")
FOLLOWERS = os.path.join(DIR, "followers.json")
LANG, MIN_VIEWERS = "de", 0
LANG_NAME = {"de": "German", "en": "English"}
GAME_NAMES = ["Grand Theft Auto VI", "Grand Theft Auto 6"]


def http(url, headers=None, data=None):
    req = urllib.request.Request(url, headers={"User-Agent": "clipper-pipeline-de-scout", **(headers or {})},
                                 data=data)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {url.split('?')[0]}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1, sort_keys=True)


class Twitch:
    def __init__(self):
        cid, sec = (os.environ.get("TWITCH_CLIENT_ID") or "").strip(), (os.environ.get("TWITCH_CLIENT_SECRET") or "").strip()
        if not cid or not sec:
            sys.exit("TWITCH_CLIENT_ID / TWITCH_CLIENT_SECRET secrets missing")
        tok = http("https://id.twitch.tv/oauth2/token", data=urllib.parse.urlencode(
            {"client_id": cid, "client_secret": sec, "grant_type": "client_credentials"}).encode())
        self.h = {"Client-Id": cid, "Authorization": f"Bearer {tok['access_token']}"}

    def get(self, path, **params):
        q = urllib.parse.urlencode([(k, x) for k, v in params.items() for x in (v if isinstance(v, list) else [v])])
        return http(f"https://api.twitch.tv/helix/{path}?{q}", self.h)

    def game_ids(self):
        d = self.get("games", name=GAME_NAMES).get("data", [])
        if not d:
            sys.exit(f"GTA 6 category not found under {GAME_NAMES}")
        return [g["id"] for g in d]

    def german_streams(self, game_ids):
        out, cursor = [], None
        while True:
            p = {"game_id": game_ids, "language": LANG, "first": "100", "type": "live"}
            if cursor:
                p["after"] = cursor
            r = self.get("streams", **p)
            out += r.get("data", [])
            cursor = r.get("pagination", {}).get("cursor")
            # sorted by viewers (high to low): stop once a page falls under the floor
            if not cursor or not r.get("data") or r["data"][-1]["viewer_count"] < MIN_VIEWERS:
                return [x for x in out if x["viewer_count"] >= MIN_VIEWERS]

    def followers(self, user_id):
        return self.get("channels/followers", broadcaster_id=user_id, first="1").get("total")


def collect():
    tw = Twitch()
    now = datetime.now(timezone.utc)
    day = now.strftime("%Y-%m-%d")
    path = os.path.join(DAILY, f"{day}.json")
    d = load(path, {})
    streams = tw.german_streams(tw.game_ids())
    for s in streams:
        e = d.setdefault(s["user_login"], {"id": s["user_id"], "samples": 0, "viewer_sum": 0, "peak": 0})
        e["samples"] += 1
        e["viewer_sum"] += s["viewer_count"]
        e["peak"] = max(e["peak"], s["viewer_count"])
        e["name"], e["title"] = s["user_name"], s["title"][:140]
    save(path, d)

    fol = load(FOLLOWERS, {})
    n = 0
    for s in streams:  # one follower reading per streamer per day
        hist = fol.setdefault(s["user_login"], {})
        if day not in hist:
            try:
                hist[day] = tw.followers(s["user_id"])
                n += 1
            except RuntimeError as ex:
                print("followers:", ex)
    save(FOLLOWERS, fol)
    print(f"{now:%Y-%m-%d %H:%M}Z: {len(streams)} {LANG_NAME[LANG]} GTA 6 streams live, {n} follower readings")


def window(days_back_start, days_back_end, today):
    """aggregate daily files for days in (today - start, today - end]"""
    agg = {}
    for i in range(days_back_end, days_back_start):
        day = (today - timedelta(days=i)).strftime("%Y-%m-%d")
        for login, e in load(os.path.join(DAILY, f"{day}.json"), {}).items():
            a = agg.setdefault(login, {"samples": 0, "viewer_sum": 0, "peak": 0, "days": 0})
            a["samples"] += e["samples"]; a["viewer_sum"] += e["viewer_sum"]
            a["peak"] = max(a["peak"], e["peak"]); a["days"] += 1
            a["name"], a["title"], a["id"] = e.get("name", login), e.get("title", ""), e["id"]
    for a in agg.values():
        a["avg"] = a["viewer_sum"] / a["samples"]
    return agg


def follower_growth(hist, today, days):
    if not hist:
        return None, None
    dates = sorted(hist)
    latest = hist[dates[-1]]
    cutoff = (today - timedelta(days=days)).strftime("%Y-%m-%d")
    old = [d for d in dates if d <= cutoff] or dates[:1]
    base = hist[old[-1]]
    span = (datetime.strptime(dates[-1], "%Y-%m-%d") - datetime.strptime(old[-1], "%Y-%m-%d")).days
    if not base or span < 3:
        return latest, None
    return latest, (latest - base) / base * 100 * (days / span)  # % per `days`, scaled to the period


def competition(name, login):
    key = os.environ.get("YT_API_KEY")
    if not key:
        return None, []
    after = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")
    q = urllib.parse.urlencode({"part": "snippet", "q": f"{name} GTA 6", "type": "video", "maxResults": "25",
                                "publishedAfter": after, "key": key})
    try:
        items = http(f"https://www.googleapis.com/youtube/v3/search?{q}").get("items", [])
    except RuntimeError as ex:
        print("youtube:", ex)
        return None, []
    chans = {}
    for it in items:
        sn = it["snippet"]
        text = (sn["title"] + " " + sn.get("description", "")).lower()
        if name.lower() not in text and login.lower() not in text:
            continue  # search noise, not about this streamer
        if login.lower() in sn["channelTitle"].lower().replace(" ", "") or name.lower() in sn["channelTitle"].lower():
            continue  # the streamer's own channel
        chans[sn["channelTitle"]] = chans.get(sn["channelTitle"], 0) + 1
    return len(chans), sorted(chans, key=chans.get, reverse=True)[:5]


def score(min_avg, max_avg, top_n=15):
    today = datetime.now(timezone.utc)
    days_have = len([f for f in os.listdir(DAILY) if f.endswith(".json")]) if os.path.isdir(DAILY) else 0
    recent, before = window(14, 0, today), window(28, 14, today)
    fol = load(FOLLOWERS, {})
    rows = []
    for login, r in recent.items():
        hours = r["samples"]
        if not (min_avg <= r["avg"] <= max_avg) or hours < 6 or r["days"] < 3:
            continue
        b = before.get(login)
        vgrowth = (r["avg"] - b["avg"]) / b["avg"] * 100 if b and b["samples"] >= 3 else None
        followers, fgrowth = follower_growth(fol.get(login, {}), today, 14)
        g = fgrowth if fgrowth is not None else 0
        if vgrowth is not None:
            g = g + 0.5 * max(min(vgrowth, 300), -100)
        consistency = min(hours / 30, 1) * min(r["days"] / 7, 1)
        rows.append({"login": login, "name": r["name"], "avg": round(r["avg"]), "peak": r["peak"], "hours": hours,
                     "days": r["days"], "followers": followers,
                     "follower_growth_pct": None if fgrowth is None else round(fgrowth, 1),
                     "viewer_growth_pct": None if vgrowth is None else round(vgrowth, 1),
                     "title": r["title"], "pre": g * (0.5 + consistency)})
    rows.sort(key=lambda x: x["pre"], reverse=True)
    rows = rows[:top_n]
    for x in rows:
        n, chans = competition(x["name"], x["login"])
        x["clip_channels"], x["clip_channel_names"] = n, chans
        x["score"] = round(x["pre"] / (1 + (n or 0)), 1)
    rows.sort(key=lambda x: x["score"], reverse=True)

    save(os.path.join(DIR, "shortlist.json"), {"generated": today.isoformat(), "days_of_data": days_have, "rows": rows})
    L = [f"# {LANG_NAME[LANG]} GTA 6 streamer scout — {today:%Y-%m-%d}", "",
         f"Days of data: {days_have} (growth needs ~28 for a full before/after; under 14 = early signal only). "
         f"Band: {min_avg}-{max_avg} avg viewers, at least 6 h and 3 days of GTA 6 in the last 14 days.", "",
         "| # | Streamer | Avg / peak | Hours (days) | Followers | Foll. growth 14d | Viewer growth | Other clip channels | Score |",
         "|---|---|---|---|---|---|---|---|---|"]
    for i, x in enumerate(rows, 1):
        fg = "–" if x["follower_growth_pct"] is None else f"{x['follower_growth_pct']:+}%"
        vg = "–" if x["viewer_growth_pct"] is None else f"{x['viewer_growth_pct']:+}%"
        cc = "?" if x["clip_channels"] is None else str(x["clip_channels"])
        L.append(f"| {i} | [{x['name']}](https://twitch.tv/{x['login']}) | {x['avg']} / {x['peak']} | {x['hours']} ({x['days']}) "
                 f"| {x['followers'] or '–'} | {fg} | {vg} | {cc} | {x['score']} |")
    if not rows:
        L.append("| – | no streamer in the band yet | | | | | | | |")
    with open(os.path.join(DIR, "shortlist.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    a = sys.argv[1:]
    arg = lambda k, d: int(a[a.index(k) + 1]) if k in a else d
    if "--lang" in a and a[a.index("--lang") + 1] == "en":
        LANG, MIN_VIEWERS = "en", 20
        DIR = os.path.join(ROOT, "state", "en_scout")
        DAILY, FOLLOWERS = os.path.join(DIR, "daily"), os.path.join(DIR, "followers.json")
    if "--collect" in a:
        collect()
    elif "--score" in a:
        score(arg("--min-avg", 30), arg("--max-avg", 1000))
    else:
        sys.exit(__doc__)
