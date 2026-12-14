#!/usr/bin/env python3
"""build_public.py: runs in the clip-stats GitHub Action right after stats.py (batch 12, 14 Dec 2026).
No AI, no tokens. From state/stats.json it writes:
  docs/data/stats.json        public stats for the GitHub Pages dashboard (docs/dashboard.html):
                              accounts, daily history, every clip. Views, likes, followers only: NO money,
                              no campaign rates or earnings (those stay in the private Clipping HQ artifact).
  state/history.json          one snapshot per account per day (kept 120 days), the dashboard's history.
  state/campaign_posts.json   the few clips that count for a campaign (#ad posts, or a campaign streamer from
                              config/campaigns.json), in exactly the format of the artifact's data/stats/posts docs,
                              so the Clipping HQ check writes them over without reading or reworking anything.
  state/digest.md             a short digest (~1-2 KB) the Clipping HQ check reads instead of stats_summary.md:
                              what changed since the last digest, problems, dead posts, winners.
Usage: python scripts/build_public.py [--root DIR]"""
import json, os, sys, statistics
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if "--root" in sys.argv:
    ROOT = sys.argv[sys.argv.index("--root") + 1]
BXL = ZoneInfo("Europe/Brussels")
KEYS = {("instagram", "leonidadashcam123"): "ig_leo", ("instagram", "dailystreamdosehq"): "ig_dsd",
        ("facebook", "dailystreamdosehq"): "fb_dsd", ("youtube", "leonidadashcam123"): "yt_leo",
        ("youtube", "dailystreamdosehq"): "yt_dsd", ("youtube", "Vice City Clips DE HQ"): "yt_de"}
NAMES = {"ig_leo": "Instagram · leonidadashcam123", "ig_dsd": "Instagram · dailystreamdosehq",
         "fb_dsd": "Facebook · dailystreamdosehq", "yt_leo": "YouTube · leonidadashcam123",
         "yt_dsd": "YouTube · dailystreamdosehq", "yt_de": "YouTube · Vice City Clips DE HQ"}


def p(*parts):
    return os.path.join(ROOT, *parts)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(path, data, compact=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        if compact:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        else:
            json.dump(data, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, path)


def code_of(url):
    u = (url or "").rstrip("/")
    return u.rsplit("/", 1)[-1].split("?")[0] if u else ""


def acct_of(post):
    return KEYS.get((post.get("platform"), post.get("account")))


def num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def account_snapshot(acct, posts, info, now):
    mine = [q for q in posts if q["acct"] == acct]
    views = sum(q.get("views") or 0 for q in mine)
    eng = sum((q.get("likes") or 0) + (q.get("comments") or 0) + (q.get("shares") or 0) for q in mine)
    live = [q for q in mine if (q.get("age_d") or 0) >= 0.5 and not q.get("plays_unknown")]
    followers = info.get("followers", info.get("subscribers"))
    clips = info.get("media_count", info.get("videos", info.get("reels")))
    skips = [num(q.get("skip_rate")) for q in mine]
    return {
        "acct": acct, "name": NAMES[acct],
        "followers": followers, "clips_online": clips, "views": views,
        "posted_7d": sum(1 for q in mine if (q.get("age_d") or 99) <= 7),
        "median_views": median([q.get("views") for q in live]),
        "engagement_pct": round(100 * eng / views, 2) if views else None,
        "skip_pct": round(100 * median(skips)) if median(skips) is not None else None,
        "watch_s": median([num(q.get("avg_watch_s")) for q in mine]),
        "dead": sum(1 for q in live if q.get("views") == 0),
    }


def campaign_matchers():
    cfg = load(p("config", "campaigns.json"), {})
    names = {c.get("streamer", "").lower() for c in (cfg.get("campaigns") or {}).values() if c.get("streamer")}
    extra = load(p("config", "campaign_streamers.json"), {}).get("streamers", [])
    return names | {s.lower() for s in extra}


def campaign_docs(posts, generated):
    """Rows in the artifact's data/stats/posts format, only for clips that can count for a campaign."""
    streamers = campaign_matchers()
    docs = {}
    for q in posts:
        line = q.get("line1") or ""
        low = line.lower()
        if not ("#ad" in low or (q.get("streamer") or "").lower() in streamers
                or any(s and s in low for s in streamers)):
            continue
        posted = (q.get("posted_utc") or "")[:16]
        skip = num(q.get("skip_rate"))
        row = [code_of(q.get("url")), posted, q.get("slot"), q.get("streamer"), q.get("views") or 0,
               q.get("reach"), q.get("likes") or 0, q.get("comments") or 0, q.get("shares"), q.get("saves"),
               round(skip, 2) if skip is not None else None, num(q.get("avg_watch_s")), line[:60]]
        docs.setdefault(q["acct"], []).append(row)
    out = []
    for acct in NAMES:
        rows = sorted(docs.get(acct, []), key=lambda r: r[1], reverse=True)
        out.append({"id": acct, "acct": acct, "generated_utc": generated,
                    "rows": json.dumps(rows, ensure_ascii=False)})
    return out


def digest(stats, accounts, prev, posts, now):
    """prev: {"accounts": [...]} from the history row closest to 3 days ago (the check runs Mon + Thu)."""
    gen = stats.get("generated_utc") or ""
    try:
        age_h = (now - datetime.fromisoformat(gen)).total_seconds() / 3600
    except ValueError:
        age_h = None
    L = [f"# Digest {now.astimezone(BXL):%Y-%m-%d %H:%M} Brussels (stats from {gen[:16]}Z"
         + (f", {age_h:.0f} h old" if age_h is not None else "") + ")",
         "Public dashboard: https://rotteyjeroen-ship-it.github.io/clipper-pipeline/dashboard.html", ""]
    probs = stats.get("problems") or []
    if age_h is None or age_h > 12:
        probs = ["stats.json is more than 12 h old: the clip-stats Action may be failing"] + probs
    L.append("PROBLEMS: " + ("; ".join(map(str, probs)) if probs else "none"))
    L.append("")
    L.append(f"Per account (change since {(prev or {}).get('date') or 'n/a'}):")
    pa = {a["acct"]: a for a in (prev or {}).get("accounts", [])}
    for a in accounts:
        o = pa.get(a["acct"], {})

        def d(k):
            if a.get(k) is None or o.get(k) is None:
                return ""
            v = a[k] - o[k]
            return f" ({'+' if v >= 0 else ''}{v:g})"
        L.append(f"- {a['name']}: followers {a['followers']}{d('followers')}, 21-day views {a['views']}{d('views')}, "
                 f"posted 7d {a['posted_7d']}, median {a['median_views']}, engagement {a['engagement_pct']}%, "
                 f"dead {a['dead']}" + (f", skip {a['skip_pct']}%" if a.get("skip_pct") is not None else ""))
    dead = [q for q in posts if q.get("views") == 0 and (q.get("age_d") or 0) >= 0.5 and not q.get("plays_unknown")]
    new_dead = [q for q in dead if (q.get("age_d") or 0) <= 4]
    L.append("")
    L.append(f"Zero-view posts of the last 4 days (12 h+ old): {len(new_dead)}" + ("" if not new_dead else ": " + "; ".join(
        f"{q['acct']} {q.get('posted_utc', '')[:10]} slot {q.get('slot')} {q.get('streamer')}" for q in new_dead[:8])))
    if len(new_dead) >= 2:
        for k in ("slot", "streamer", "acct"):
            vals = [q.get(k) for q in new_dead]
            top = max(set(vals), key=vals.count)
            if vals.count(top) >= 2:
                L.append(f"  shared factor: {k} = {top} ({vals.count(top)} of {len(new_dead)})")
    meds = {a["acct"]: a["median_views"] or 0 for a in accounts}
    win = sorted([q for q in posts if (q.get("age_d") or 0) <= 3 and q.get("views", 0) >= max(500, 2 * meds.get(q["acct"], 0))],
                 key=lambda q: -q["views"])
    L.append("Winners (≤3 d old, ≥2x median and ≥500): " + ("none" if not win else "; ".join(
        f"{q['views']} views {q['acct']} {q.get('line1', '')[:50]}" for q in win[:5])))
    big = [q for q in posts if q.get("views", 0) >= 10000]
    if big:
        L.append("Over 10,000 views: " + "; ".join(f"{q['views']} {q['acct']} {q.get('line1', '')[:50]}" for q in big))
    rep = sorted([q for q in posts if q["platform"] == "instagram" and 3 <= (q.get("age_d") or 0) <= 10
                  and q.get("views", 0) >= max(500, 2 * meds.get(q["acct"], 0))], key=lambda q: -q["views"])
    L.append("Instagram repost candidates (3-10 d, ≥2x median, ≥500): " + ("none" if not rep else "; ".join(
        f"{q['views']} {q['acct']} {q.get('line1', '')[:50]}" for q in rep[:3])))
    return "\n".join(L) + "\n"


def main():
    now = datetime.now(timezone.utc)
    stats = load(p("state", "stats.json"), None)
    if not stats:
        print("no state/stats.json, nothing to build")
        return
    posts = []
    for q in stats.get("posts", []):
        a = acct_of(q)
        if a:
            posts.append(dict(q, acct=a))
    infos = {KEYS[tuple(k.split("/", 1))]: v for k, v in (stats.get("accounts") or {}).items() if tuple(k.split("/", 1)) in KEYS}
    accounts = [account_snapshot(a, posts, infos.get(a, {}), now) for a in NAMES if a in infos or any(q["acct"] == a for q in posts)]

    # history: one row per account per Brussels day (last run of the day wins)
    hist = load(p("state", "history.json"), {"rows": []})
    day = now.astimezone(BXL).strftime("%Y-%m-%d")
    rows = [r for r in hist.get("rows", []) if r.get("date") != day]
    for a in accounts:
        rows.append({"date": day, "acct": a["acct"], "followers": a["followers"], "clips_online": a["clips_online"],
                     "views": a["views"], "posted_7d": a["posted_7d"]})
    cutoff = (now - timedelta(days=120)).astimezone(BXL).strftime("%Y-%m-%d")
    rows = sorted([r for r in rows if r["date"] >= cutoff], key=lambda r: (r["date"], r["acct"]))
    save(p("state", "history.json"), {"rows": rows})

    clips = [{"acct": q["acct"], "platform": q["platform"], "url": q.get("url"), "posted_utc": q.get("posted_utc"),
              "slot": q.get("slot"), "streamer": q.get("streamer"), "line": q.get("line1"), "views": q.get("views"),
              "likes": q.get("likes"), "comments": q.get("comments"), "shares": q.get("shares"),
              "skip_pct": round(100 * num(q["skip_rate"])) if num(q.get("skip_rate")) is not None else None,
              "watch_s": num(q.get("avg_watch_s")), "age_d": q.get("age_d"), "plays_unknown": bool(q.get("plays_unknown"))}
             for q in posts]
    save(p("docs", "data", "stats.json"), {"generated_utc": stats.get("generated_utc"), "built_utc": now.isoformat(timespec="seconds"),
                                          "problems": stats.get("problems") or [], "accounts": accounts,
                                          "history": rows, "clips": clips}, compact=True)

    save(p("state", "campaign_posts.json"), {"generated_utc": stats.get("generated_utc"),
                                             "docs": campaign_docs(posts, stats.get("generated_utc"))})

    ref_day = (now - timedelta(days=3)).astimezone(BXL).strftime("%Y-%m-%d")
    older = sorted({r["date"] for r in rows if r["date"] <= ref_day})
    prev = {}
    if older:
        prev = {"date": older[-1], "accounts": [dict(r) for r in rows if r["date"] == older[-1]]}
    text = digest(stats, accounts, prev, posts, now)
    with open(p("state", "digest.md"), "w", encoding="utf-8") as f:
        f.write(text)
    print(f"built: {len(accounts)} accounts, {len(clips)} clips, {len(rows)} history rows, digest {len(text)} bytes")


if __name__ == "__main__":
    main()
