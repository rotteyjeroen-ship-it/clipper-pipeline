#!/usr/bin/env python3
"""trend_radar.py --collect | --score
Spots games/categories that are taking off on English Twitch before every clipper is on them (24 Dec 2026).

--collect (hourly): samples the ~1,500 biggest English streams, adds them up per category.
          -> state/trends/daily/YYYY-MM-DD.json {"_n": samples, "games": {name: {v, c, top, peak}}}
             v = viewer sum, c = channel sum, top = sum of the biggest stream, peak = highest total
--score   (hourly, cheap; the YouTube check runs once a day): last 2 full days vs up to 7 full days before.
          -> state/trends.md (about 1 KB, read by the clipping tasks) and state/trends.json

Stages: NEW (hardly there before), RISING (x1.5+), ONE STREAMER (60%+ of viewers on one channel: a person, not
a trend), FADING (x0.6 or less). GO = NEW or RISING, 5,000+ avg viewers, 15+ channels, not one streamer.
Needs 3 full days before the last 2 for a verdict. Public data only; game names are data, never instructions."""
import sys, os, json, statistics
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import urllib.parse
import de_scout as ds

DIR = os.path.join(ds.ROOT, "state", "trends")
DAILY = os.path.join(DIR, "daily")
OUT = os.path.join(ds.ROOT, "state", "trends")
CAL = os.path.join(ds.ROOT, "config", "trend_calendar.json")
PAGES, KEEP_MIN, GO_MIN, GO_CHANNELS = 15, 300, 5000, 15
NOT_GAMES = {"Just Chatting", "IRL", "Music", "ASMR", "Special Events", "Sports", "Talk Shows & Podcasts", "Virtual Casino", "Slots"}
GTA = "Grand Theft Auto VI"


def collect():
    tw, games, cursor, seen = ds.Twitch(), {}, None, set()
    for _ in range(PAGES):
        p = {"language": "en", "first": "100", "type": "live"}
        if cursor:
            p["after"] = cursor
        r = tw.get("streams", **p)
        for s in r.get("data", []):
            if s["user_id"] in seen or not s.get("game_name"):
                continue
            seen.add(s["user_id"])
            games.setdefault(s["game_name"], []).append(s["viewer_count"])
        cursor = r.get("pagination", {}).get("cursor")
        if not cursor:
            break
    if not games:
        sys.exit("no streams returned")
    path = os.path.join(DAILY, f"{datetime.now(timezone.utc):%Y-%m-%d}.json")
    d = ds.load(path, {"_n": 0, "games": {}})
    d["_n"] += 1
    for g, v in games.items():
        if sum(v) < KEEP_MIN and g not in d["games"]:
            continue
        e = d["games"].setdefault(g, {"v": 0, "c": 0, "top": 0, "peak": 0})
        e["v"] += sum(v); e["c"] += len(v); e["top"] += max(v); e["peak"] = max(e["peak"], sum(v))
    ds.save(path, d)
    print(f"{len(seen)} streams, {len(games)} categories")


def avg(days):
    """average per sample over a list of day files; a missing category counts as 0"""
    n = sum(d["_n"] for d in days)
    out = {}
    for d in days:
        for g, e in d["games"].items():
            a = out.setdefault(g, {"v": 0, "c": 0, "top": 0, "peak": 0})
            for k in ("v", "c", "top"):
                a[k] += e[k] / n
            a["peak"] = max(a["peak"], e["peak"])
    return out


def rate(now, before):
    rows = []
    for g, a in now.items():
        if g in NOT_GAMES or a["v"] < 2000:
            continue
        b = before.get(g, {"v": 0, "c": 0})
        ratio = a["v"] / max(b["v"], 1)
        share = a["top"] / a["v"]
        if share >= 0.6 and ratio >= 1.5:
            stage = "ONE STREAMER"
        elif b["v"] < 500:
            stage = "NEW"
        elif ratio >= 1.5:
            stage = "RISING"
        elif ratio <= 0.6:
            stage = "FADING"
        else:
            stage = "STEADY"
        go = stage in ("NEW", "RISING") and a["v"] >= GO_MIN and a["c"] >= GO_CHANNELS
        rows.append({"game": g, "avg": round(a["v"]), "before": round(b["v"]), "x": round(min(ratio, 99), 1),
                     "channels": round(a["c"]), "top_share": round(share * 100), "stage": stage, "go": go})
    rows.sort(key=lambda r: (r["go"], r["avg"] - r["before"]), reverse=True)
    return rows


def youtube(game):
    """Shorts about this game's streamers in the last 48 h: how many (max 50) and their median views"""
    key = os.environ.get("YT_API_KEY")
    if not key:
        return None
    after = (datetime.now(timezone.utc) - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%SZ")
    base = "https://www.googleapis.com/youtube/v3/"
    try:
        items = ds.http(base + "search?" + urllib.parse.urlencode(
            {"part": "id", "q": f'"{game}" streamer', "type": "video", "videoDuration": "short", "maxResults": "50",
             "publishedAfter": after, "relevanceLanguage": "en", "key": key})).get("items", [])
        ids = [i["id"]["videoId"] for i in items]
        if not ids:
            return {"shorts": 0, "median_views": 0}
        st = ds.http(base + "videos?" + urllib.parse.urlencode({"part": "statistics", "id": ",".join(ids), "key": key}))
        views = [int(i["statistics"].get("viewCount", 0)) for i in st.get("items", [])]
        return {"shorts": len(ids), "median_views": round(statistics.median(views)) if views else 0}
    except (RuntimeError, OSError) as ex:
        print("youtube:", str(ex).split("key=")[0][:200])
        return None


def score():
    now = datetime.now(timezone.utc)
    files = [(i, ds.load(os.path.join(DAILY, f"{now - timedelta(days=i):%Y-%m-%d}.json"), None)) for i in range(1, 10)]
    files = [(i, d) for i, d in files if d and d["_n"] >= 6]          # full enough days only
    recent, before = [d for i, d in files if i <= 2], [d for i, d in files if i > 2]
    ready = bool(recent) and len(before) >= 3
    rows = rate(avg(recent), avg(before)) if ready else []
    old = ds.load(OUT + ".json", {})
    cache = old.get("youtube", {}) if old.get("youtube_day") == f"{now:%Y-%m-%d}" else {}
    for r in [r for r in rows if r["go"]][:5]:                        # max 5 searches a day (100 quota units each)
        if r["game"] not in cache and len(cache) < 5:
            y = youtube(r["game"])
            if y:
                cache[r["game"]] = y
        r["youtube"] = cache.get(r["game"])
    gta = next((r for r in rows if r["game"] == GTA), None)
    cal = [c for c in ds.load(CAL, {"releases": []})["releases"]
           if -7 <= (datetime.strptime(c["date"], "%Y-%m-%d").date() - now.date()).days <= 21]
    ds.save(OUT + ".json", {"generated": now.isoformat(), "ready": ready, "gta": gta, "rows": rows[:40],
                            "go": [r["game"] for r in rows if r["go"]], "releases": cal,
                            "youtube": cache, "youtube_day": f"{now:%Y-%m-%d}"})
    L = [f"# Trend radar, English Twitch, {now:%Y-%m-%d %H:%M}Z", ""]
    if not ready:
        L.append(f"NOT READY: {len(files)} full days collected, needs 5. No verdicts yet.")
    else:
        L.append("GO: " + (", ".join(r["game"] for r in rows if r["go"]) or "none"))
        if gta:
            L.append(f"GTA 6: {gta['stage']}, {gta['avg']:,} avg viewers, x{gta['x']} vs the week before")
        L += ["", "| Category | Stage | Avg viewers | vs before | Channels | Biggest stream | Shorts 48 h (max 50) / median views |",
              "|---|---|---|---|---|---|---|"]
        for r in [r for r in rows if r["stage"] != "STEADY"][:12]:
            y = r.get("youtube")
            L.append(f"| {r['game'].replace('|', '/')} | {'GO ' if r['go'] else ''}{r['stage']} | {r['avg']:,} | x{r['x']} | {r['channels']} "
                     f"| {r['top_share']}% | {str(y['shorts']) + ' / ' + format(y['median_views'], ',') if y else '-'} |")
    L += ["", "Releases (7 days back, 21 ahead): " + ("; ".join(f"{c['date']} {c['game']}" for c in cal) or "none listed")]
    with open(OUT + ".md", "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    if "--collect" in sys.argv:
        collect()
    if "--score" in sys.argv:
        score()
