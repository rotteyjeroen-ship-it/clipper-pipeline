#!/usr/bin/env python3
"""stats.py [--days 21] [--from-json ig.json yt.json]
Pulls per-post stats from Windsor.ai (env WINDSOR_API_KEY) for Instagram and YouTube and writes
  state/stats.json        every post with its numbers
  state/stats_summary.md  a short report the Clipping HQ check reads instead of pulling data itself:
                          medians, winners (repost candidates), dead posts, slot and streamer comparison,
                          hook-retention signals (skip rate, avg watch time).
--from-json: use saved Windsor answers ({"data": [...]}) instead of the API (for testing)."""
import sys, os, json, statistics, urllib.request, urllib.parse, re
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BXL = ZoneInfo("Europe/Brussels")
IG_FIELDS = ["timestamp", "media_permalink", "media_caption", "media_views", "media_reach", "media_like_count",
             "media_comments_count", "media_shares", "media_saved", "media_reel_skip_rate",
             "media_reel_avg_watch_time", "media_type", "account_name"]
YT_FIELDS = ["video", "video_title", "published_at", "views", "likes", "comments", "shares",
             "average_view_percentage", "average_view_duration", "subscribers_gained", "creator_content_type",
             "account_name"]
STREAMERS = ["Boeshi", "Kai Cenat", "KreekCraft", "Dom", "Dylan Page", "CaseOh"]


def windsor(connector, fields, days):
    key = os.environ.get("WINDSOR_API_KEY")
    if not key:
        sys.exit("stats: set WINDSOR_API_KEY (GitHub secret) or use --from-json")
    q = urllib.parse.urlencode({"api_key": key, "date_preset": f"last_{days}dT", "fields": ",".join(fields)})
    with urllib.request.urlopen(f"https://connectors.windsor.ai/{connector}?{q}", timeout=300) as r:
        d = json.load(r)
    return d.get("data", d if isinstance(d, list) else [])


def streamer_of(text):
    t = (text or "").lower()
    for s in STREAMERS:
        if s.lower() in t or (s == "Dom" and "dasgasd3m" in t):
            return s
    return "other"


def slot_of(dt):
    h = dt.astimezone(BXL)
    return f"{h.hour:02d}:00"


def med(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else 0


def main():
    days = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 21
    if "--from-json" in sys.argv:
        i = sys.argv.index("--from-json")
        ig = json.load(open(sys.argv[i + 1])).get("data", [])
        yt = json.load(open(sys.argv[i + 2])).get("data", []) if len(sys.argv) > i + 2 else []
    else:
        ig = windsor("instagram", IG_FIELDS, days)
        try:
            yt = windsor("youtube", YT_FIELDS, days)
        except Exception as e:  # YouTube pulls sometimes time out; Instagram is the priority
            print(f"youtube pull failed: {e}")
            yt = []
    now = datetime.now(timezone.utc)
    posts = []
    for r in ig:
        if r.get("media_type") not in ("REELS", "VIDEO", None):
            continue
        dt = datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        cap = r.get("media_caption") or ""
        posts.append({"platform": "instagram", "account": r.get("account_name"), "url": r.get("media_permalink"),
                      "posted_utc": dt.isoformat(), "slot": slot_of(dt), "age_d": round((now - dt).total_seconds() / 86400, 1),
                      "line1": cap.split("\n")[0][:110], "streamer": streamer_of(cap),
                      "views": int(r.get("media_views") or 0), "reach": int(r.get("media_reach") or 0),
                      "likes": int(r.get("media_like_count") or 0), "comments": int(r.get("media_comments_count") or 0),
                      "shares": int(r.get("media_shares") or 0), "saves": int(r.get("media_saved") or 0),
                      "skip_rate": r.get("media_reel_skip_rate"),
                      "avg_watch_s": round((r.get("media_reel_avg_watch_time") or 0) / 1000, 1)})
    for r in yt:
        if r.get("creator_content_type") not in ("shorts", None, "SHORTS"):
            continue
        pa = r.get("published_at") or ""
        try:
            dt = datetime.fromisoformat(pa.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        title = r.get("video_title") or ""
        posts.append({"platform": "youtube", "account": r.get("account_name"),
                      "url": f"https://youtube.com/shorts/{r.get('video')}", "posted_utc": dt.isoformat(),
                      "slot": slot_of(dt) if "T" in pa else None, "age_d": round((now - dt).total_seconds() / 86400, 1),
                      "line1": title[:110], "streamer": streamer_of(title), "views": int(r.get("views") or 0),
                      "likes": int(r.get("likes") or 0), "comments": int(r.get("comments") or 0),
                      "shares": int(r.get("shares") or 0), "subs": int(r.get("subscribers_gained") or 0),
                      "avg_view_pct": r.get("average_view_percentage"), "avg_watch_s": r.get("average_view_duration")})
    # merge duplicate youtube rows (one per date) into one per video
    merged = {}
    for p in posts:
        k = p["url"]
        if k in merged and p["platform"] == "youtube":
            for f in ("views", "likes", "comments", "shares", "subs"):
                merged[k][f] = merged[k].get(f, 0) + p.get(f, 0)
        else:
            merged[k] = p
    posts = sorted(merged.values(), key=lambda p: p["posted_utc"], reverse=True)

    lines = [f"# Clip stats {now.astimezone(BXL):%Y-%m-%d %H:%M} Brussels (last {days} days, from Windsor)", ""]
    for plat in ("instagram", "youtube"):
        ps = [p for p in posts if p["platform"] == plat]
        if not ps:
            lines += [f"## {plat}: no data", ""]
            continue
        recent = [p for p in ps if p["age_d"] <= 14 and p["age_d"] >= 1]
        m = med([p["views"] for p in recent]) or 1
        lines.append(f"## {plat}: {len(ps)} posts, 14-day median views {m:.0f}, total views {sum(p['views'] for p in ps)}")
        if plat == "instagram":
            sk = [p["skip_rate"] for p in recent if p.get("skip_rate")]
            aw = [p["avg_watch_s"] for p in recent if p.get("avg_watch_s") and p["avg_watch_s"] < 120]
            lines.append(f"- median skip rate (left in first 3 s) {med(sk):.0%}, median avg watch {med(aw):.1f} s")
        eng = sum(p["likes"] + p["comments"] + p["shares"] for p in ps) / max(sum(p["views"] for p in ps), 1)
        lines.append(f"- engagement (likes+comments+shares / views) {eng:.2%} (campaigns want 0.8%+)")
        dead = [p for p in ps if p["views"] == 0 and p["age_d"] >= 0.5]
        if dead:
            lines.append(f"- DEAD (0 views after 12 h+): {len(dead)}: " + ", ".join(
                f"{p['posted_utc'][:10]} slot {p['slot']}" for p in dead))
        win = [p for p in ps if 3 <= p["age_d"] <= 10 and p["views"] >= max(2 * m, 500)]
        lines.append("- repost candidates (3-10 d old, >=2x median and >=500): " +
                     (", ".join(f"{p['url']} ({p['views']})" for p in win) if win else "none"))
        by = {}
        for p in recent:
            if p["views"] > 0:
                by.setdefault(("slot", p["slot"]), []).append(p["views"])
                by.setdefault(("streamer", p["streamer"]), []).append(p["views"])
        for kind in ("slot", "streamer"):
            items = sorted(((k[1], v) for k, v in by.items() if k[0] == kind), key=lambda x: -med(x[1]))
            if items:
                lines.append(f"- by {kind} (median views of live posts, n): " +
                             "; ".join(f"{k} {med(v):.0f} (n={len(v)})" for k, v in items))
        top = sorted(ps, key=lambda p: -p["views"])[:3]
        lines.append("- top 3: " + " | ".join(f"{p['views']} views: {p['line1'][:70]}" for p in top))
        lines.append("")
    lines.append("Posts (newest first): date Brussels | platform | views | skip | watch s | likes/comm | line 1")
    for p in posts[:40]:
        d = datetime.fromisoformat(p["posted_utc"]).astimezone(BXL)
        sk = f"{p['skip_rate']:.0%}" if p.get("skip_rate") is not None and p["platform"] == "instagram" else "-"
        lines.append(f"{d:%m-%d %H:%M} | {p['platform'][:2]} | {p['views']} | {sk} | {p.get('avg_watch_s') or '-'} | "
                     f"{p['likes']}/{p['comments']} | {p['line1'][:80]}")
    os.makedirs(os.path.join(ROOT, "state"), exist_ok=True)
    json.dump({"generated_utc": now.isoformat(timespec="seconds"), "posts": posts},
              open(os.path.join(ROOT, "state", "stats.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(ROOT, "state", "stats_summary.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines[:20]))


if __name__ == "__main__":
    main()
