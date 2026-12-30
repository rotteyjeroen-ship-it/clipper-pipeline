#!/usr/bin/env python3
"""stats.py [--days 21] [--from-json ig.json yt.json]
Pulls per-post stats for the accounts in config/accounts.json and writes
  state/stats.json        every post with its numbers, plus followers per account
  state/stats_summary.md  a short report the Clipping HQ check reads instead of pulling data itself:
                          per account and platform: medians, winners (repost candidates), dead posts,
                          slot and streamer comparison, hook-retention signals (skip rate, avg watch time).
Sources (all free):
  YouTube   YouTube Data API v3, secret YT_API_KEY (public counts: views, likes, comments).
  Instagram Instagram API with Instagram Login, secret IG_TOKENS = JSON {"<username>": "<token>"}.
            An Instagram account without a token falls back to Windsor.ai (secret WINDSOR_API_KEY).
  Facebook  Graph API (Page reels + video_insights), secret FB_PAGE_TOKENS = JSON {"<account name>": "<token>"}
            (same secret publish_fb.py uses; Page token or a user token that sees the Page).
--from-json: use saved answers ({"data": [...]}, Windsor field names) instead of the APIs (for testing).
A source that fails is reported in the summary and skipped; the rest still gets written."""
import sys, os, json, statistics, urllib.request, urllib.error, urllib.parse, re
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BXL = ZoneInfo("Europe/Brussels")
IG_FIELDS = ["timestamp", "media_permalink", "media_caption", "media_views", "media_reach", "media_like_count",
             "media_comments_count", "media_shares", "media_saved", "media_reel_skip_rate",
             "media_reel_avg_watch_time", "media_type", "account_name"]
# lifetime counts from the YouTube Data API (the Analytics "views" field lags 2-3 days and missed most Shorts)
YT_FIELDS = ["video", "video_title", "published_at", "video_view_count", "video_like_count",
             "video_comment_count", "channel_title"]
STREAMERS = ["Boeshi", "Kai Cenat", "KreekCraft", "Dom", "Dylan Page", "CaseOh", "Jynxzi", "xQc", "TheBurntPeanut"]



def get_json(url, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": "clipper-pipeline-stats"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {e.code}: {body}") from None


def windsor(connector, fields, days):
    key = os.environ.get("WINDSOR_API_KEY")
    if not key:
        raise RuntimeError("no WINDSOR_API_KEY")
    q = urllib.parse.urlencode({"api_key": key, "date_preset": f"last_{days}dT", "fields": ",".join(fields)})
    d = get_json(f"https://connectors.windsor.ai/{connector}?{q}", timeout=300)
    return d.get("data", d if isinstance(d, list) else [])


# ---------- YouTube Data API (free key, ~3-5 quota units per channel per run of the 10,000/day) ----------
YT = "https://www.googleapis.com/youtube/v3/"


def yt_channel(acc, key):
    q = {"part": "snippet,statistics,contentDetails", "key": key}
    if acc.get("channel_id"):
        q["id"] = acc["channel_id"]
    else:
        q["forHandle"] = acc["handle"]
    items = get_json(YT + "channels?" + urllib.parse.urlencode(q)).get("items", [])
    if not items:
        raise RuntimeError(f"YouTube channel not found: {acc.get('handle') or acc.get('channel_id')}")
    return items[0]


def youtube_rows(acc, key, days):
    ch = yt_channel(acc, key)
    uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    ids, token = [], None
    while True:  # uploads playlist is newest first; stop once past the window
        q = {"part": "contentDetails", "playlistId": uploads, "maxResults": 50, "key": key}
        if token:
            q["pageToken"] = token
        d = get_json(YT + "playlistItems?" + urllib.parse.urlencode(q))
        old = False
        for it in d.get("items", []):
            pub = it["contentDetails"].get("videoPublishedAt")
            if pub and datetime.fromisoformat(pub.replace("Z", "+00:00")) < cutoff:
                old = True
                continue
            ids.append(it["contentDetails"]["videoId"])
        token = d.get("nextPageToken")
        if old or not token:
            break
    rows = []
    for i in range(0, len(ids), 50):
        q = {"part": "snippet,statistics", "id": ",".join(ids[i:i + 50]), "key": key}
        for v in get_json(YT + "videos?" + urllib.parse.urlencode(q)).get("items", []):
            s, sn = v.get("statistics", {}), v.get("snippet", {})
            rows.append({"video": v["id"], "video_title": sn.get("title"), "published_at": sn.get("publishedAt"),
                         "video_view_count": s.get("viewCount"), "video_like_count": s.get("likeCount"),
                         "video_comment_count": s.get("commentCount"), "channel_title": acc["name"]})
    st = ch.get("statistics", {})
    info = {"subscribers": None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0)),
            "total_views": int(st.get("viewCount", 0)), "videos": int(st.get("videoCount", 0))}
    return rows, info


# ---------- Instagram API with Instagram Login (free; token per account, refreshed by refresh_ig_tokens.py) ----------
import sys as _sys
_sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ig_api  # handles IGAA (graph.instagram.com) and EAA Unified-login (graph.facebook.com) tokens
# tried in this order; a metric the API rejects is dropped and the call retried
IG_METRICS = ["views", "reach", "saved", "shares", "ig_reels_avg_watch_time", "reels_skip_rate"]


IG_LAST_ERR = {}


def ig_insights(IG, media_id, token, metrics):
    while metrics:
        q = urllib.parse.urlencode({"metric": ",".join(metrics), "access_token": token})
        try:
            d = get_json(f"{IG}{media_id}/insights?{q}")
            out = {}
            for m in d.get("data", []):
                vals = m.get("values") or [{}]
                out[m["name"]] = m.get("total_value", {}).get("value", vals[0].get("value"))
            return out, metrics
        except RuntimeError as e:
            IG_LAST_ERR["err"] = str(e)[:300]
            bad = [m for m in metrics if m in str(e)]
            if not bad:
                if len(metrics) == 1:
                    return {}, []
                bad = [metrics[-1]]  # unknown complaint: drop the least important metric
            metrics = [m for m in metrics if m not in bad]
    return {}, []


def instagram_rows(acc, token, days):
    b, ig_id, _ = ig_api.resolve(token, acc["name"])
    IG = b + "/"
    me = get_json(f"{IG}{ig_id}?" + urllib.parse.urlencode(
        {"fields": "username,followers_count,media_count", "access_token": token}))
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    url = f"{IG}{ig_id}/media?" + urllib.parse.urlencode(
        {"fields": "id,caption,media_type,media_product_type,permalink,timestamp,like_count,comments_count",
         "limit": 50, "access_token": token})
    rows, metrics = [], list(IG_METRICS)
    while url:
        d = get_json(url)
        old = False
        for m in d.get("data", []):
            dt = datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
            if dt < cutoff:
                old = True
                continue
            if m.get("media_type") != "VIDEO" and m.get("media_product_type") != "REELS":
                continue
            ins, metrics = ig_insights(IG, m["id"], token, metrics)
            rows.append({"timestamp": m["timestamp"], "media_permalink": m.get("permalink"),
                         "media_caption": m.get("caption"), "media_type": "REELS",
                         "media_views": ins.get("views"), "media_reach": ins.get("reach"),
                         "media_like_count": m.get("like_count"), "media_comments_count": m.get("comments_count"),
                         "media_shares": ins.get("shares"), "media_saved": ins.get("saved"),
                         "media_reel_skip_rate": ins.get("reels_skip_rate"),
                         "media_reel_avg_watch_time": ins.get("ig_reels_avg_watch_time"),
                         "account_name": me.get("username") or acc["name"]})
        url = None if old else d.get("paging", {}).get("next")
    i = {"followers": me.get("followers_count"), "media_count": me.get("media_count")}
    if rows and all(r["media_views"] is None and r["media_reach"] is None for r in rows):
        i["insights_error"] = IG_LAST_ERR.get("err") or "insights returned no data"
    return rows, i


# ---------- Facebook Page reels (Graph API; Page token from FB_PAGE_TOKENS, same as publish_fb.py) ----------
import publish_fb  # GRAPH, req() with OAuth header, page_token() (Page token or user token -> Page token)
FB_LAST_ERR = {}


def fb_insights(vid, token):
    """All lifetime reel/video metrics the API gives for this video, as {name: value}.
    Asked without a metric list, so metrics Meta renames or retires don't break the job."""
    try:
        d = publish_fb.req("GET", f"{publish_fb.GRAPH}/{vid}/video_insights", token)
    except RuntimeError as e:
        FB_LAST_ERR["err"] = str(e)[:300]
        return {}
    out = {}
    for m in d.get("data", []):
        vals = m.get("values") or [{}]
        out[m["name"]] = vals[-1].get("value")
    return out


def _num(v):
    if isinstance(v, dict):  # e.g. reactions by type {"REACTION_LIKE": 3, ...}
        return sum(x for x in v.values() if isinstance(x, (int, float)))
    return v if isinstance(v, (int, float)) else None


def _first(ins, *names):
    for n in names:
        v = _num(ins.get(n))
        if v is not None:
            return v
    return None


def facebook_rows(acc, token, days):
    token, page = publish_fb.page_token(token)
    pid = page["id"]
    G = publish_fb.GRAPH
    pinfo = {}
    try:
        pinfo = publish_fb.req("GET", f"{G}/{pid}", token, {"fields": "name,followers_count,fan_count"})
    except RuntimeError as e:
        FB_LAST_ERR["page"] = str(e)[:200]
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    # likes/comments summaries work with pages_read_engagement alone (play counts need read_insights)
    fields = "id,description,created_time,permalink_url,length,likes.limit(0).summary(true),comments.limit(0).summary(true)"
    url, params, rows = f"{G}/{pid}/video_reels", {"fields": fields, "limit": 50}, []
    try:
        d = publish_fb.req("GET", url, token, params)
    except RuntimeError:  # older Pages / versions: reels are listed as uploaded videos
        url = f"{G}/{pid}/videos"
        d = publish_fb.req("GET", url, token, {"fields": fields, "type": "uploaded", "limit": 50})
    while True:
        old = False
        for v in d.get("data", []):
            dt = datetime.strptime(v["created_time"], "%Y-%m-%dT%H:%M:%S%z")
            if dt < cutoff:
                old = True
                continue
            ins = fb_insights(v["id"], token)
            sa = ins.get("post_video_social_actions") or {}
            sa = sa if isinstance(sa, dict) else {}
            link = v.get("permalink_url") or f"https://www.facebook.com/reel/{v['id']}"
            if link.startswith("/"):
                link = "https://www.facebook.com" + link
            rows.append({"timestamp": v["created_time"], "permalink": link, "caption": v.get("description") or "",
                         "views": _first(ins, "fb_reels_total_plays", "blue_reels_play_count",
                                         "post_video_views", "total_video_views"),
                         "reach": _first(ins, "post_impressions_unique", "total_video_impressions_unique"),
                         "likes": _first(ins, "post_video_likes_by_reaction_type", "post_video_reactions")
                         or (v.get("likes") or {}).get("summary", {}).get("total_count"),
                         "comments": _num(sa.get("COMMENT")) if "COMMENT" in sa
                         else (v.get("comments") or {}).get("summary", {}).get("total_count"),
                         "shares": _num(sa.get("SHARE")),
                         "avg_watch_ms": _first(ins, "post_video_avg_time_watched", "total_video_avg_time_watched"),
                         "account": acc["name"], "metrics_seen": sorted(ins)})
        nxt = d.get("paging", {}).get("next")
        if old or not nxt:
            break
        d = publish_fb.req("GET", nxt, token)
    i = {"page": pinfo.get("name") or page.get("name"), "followers": pinfo.get("followers_count"),
         "likes": pinfo.get("fan_count"), "reels": len(rows)}
    if rows and all(r["views"] is None for r in rows):
        e = FB_LAST_ERR.get("err") or ""
        if "read_insights" in e:
            e = ("the Page token lacks the read_insights permission: plays/reach/watch time unknown, "
                 "likes and comments still counted. Fix: new Page token with read_insights added, into FB_PAGE_TOKENS")
        i["insights_error"] = e or "video_insights gave no play count (metrics: " + \
            ", ".join(rows[0]["metrics_seen"][:12]) + ")"
    return rows, i


def load_accounts():
    return json.load(open(os.path.join(ROOT, "config", "accounts.json")))


def pull(days):
    """Returns ig rows, yt rows, fb rows, per-account info, and a list of problems."""
    cfg, ig, yt, fb, info, problems = load_accounts(), [], [], [], {}, []
    key = os.environ.get("YT_API_KEY")
    for acc in cfg.get("youtube", []):
        if not key:  # until the key is set, keep using Windsor for YouTube
            try:
                yt += windsor("youtube", YT_FIELDS, days)
                problems.append("YouTube: no YT_API_KEY secret yet, used Windsor (only the channel connected there)")
            except Exception as e:
                problems.append(f"YouTube: no YT_API_KEY secret and Windsor failed ({e})")
            break
        try:
            rows, i = youtube_rows(acc, key, days)
            yt += rows
            info[f"youtube/{acc['name']}"] = i
        except Exception as e:
            problems.append(f"YouTube {acc['name']}: {e}")
    try:
        tokens = json.loads(os.environ.get("IG_TOKENS") or "{}")
    except ValueError:
        tokens, _ = {}, problems.append("Instagram: IG_TOKENS secret is not valid JSON")
    need_windsor = []
    for acc in cfg.get("instagram", []):
        tok = tokens.get(acc["name"])
        if not tok:
            need_windsor.append(acc["name"])
            continue
        try:
            rows, i = instagram_rows(acc, tok, days)
            ig += rows
            info[f"instagram/{acc['name']}"] = i
            if i.get("insights_error"):
                problems.append(f"Instagram {acc['name']}: no views/reach (insights failed): {i['insights_error']}")
        except Exception as e:
            problems.append(f"Instagram {acc['name']}: {e}")
    if need_windsor:
        try:
            got = [r for r in windsor("instagram", IG_FIELDS, days) if r.get("account_name") in need_windsor]
            ig += got
            seen = {r.get("account_name") for r in got}
            for n in need_windsor:
                if n not in seen:
                    problems.append(f"Instagram {n}: no token in IG_TOKENS and not in Windsor")
        except Exception as e:
            problems.append(f"Instagram {', '.join(need_windsor)}: no token in IG_TOKENS, Windsor fallback failed ({e})")
    try:
        fb_tokens = json.loads(os.environ.get("FB_PAGE_TOKENS") or "{}")
    except ValueError:
        fb_tokens, _ = {}, problems.append("Facebook: FB_PAGE_TOKENS secret is not valid JSON")
    for acc in cfg.get("facebook", []):
        tok = fb_tokens.get(acc["name"])
        if not tok:
            problems.append(f"Facebook {acc['name']}: no token in FB_PAGE_TOKENS")
            continue
        try:
            rows, i = facebook_rows(acc, tok, days)
            fb += rows
            info[f"facebook/{acc['name']}"] = i
            if i.get("insights_error"):
                problems.append(f"Facebook {acc['name']}: no play counts (insights failed): {i['insights_error']}")
        except Exception as e:
            problems.append(f"Facebook {acc['name']}: {e}")
    return ig, yt, fb, info, problems


def skip_frac(v):
    """Skip rate as a fraction (Windsor and the API may give 0.34 or 34)."""
    if v in (None, ""):
        return None
    v = float(v)
    return v / 100 if v > 1 else v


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
    info, problems, fb = {}, [], []
    if "--from-json" in sys.argv:
        i = sys.argv.index("--from-json")
        ig = json.load(open(sys.argv[i + 1])).get("data", [])
        yt = json.load(open(sys.argv[i + 2])).get("data", []) if len(sys.argv) > i + 2 else []
    else:
        ig, yt, fb, info, problems = pull(days)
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
                      "skip_rate": skip_frac(r.get("media_reel_skip_rate")),
                      "avg_watch_s": round((r.get("media_reel_avg_watch_time") or 0) / 1000, 1)})
    for r in yt:
        pa = r.get("published_at") or ""
        try:
            dt = datetime.fromisoformat(pa.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
        title = r.get("video_title") or ""
        if re.search(r"moments this week|compilation", title, re.I):
            continue  # the weekly long-form compilation isn't a Short
        posts.append({"platform": "youtube", "account": r.get("channel_title"),
                      "url": f"https://youtube.com/shorts/{r.get('video')}", "posted_utc": dt.isoformat(),
                      "slot": slot_of(dt) if "T" in pa else None, "age_d": round((now - dt).total_seconds() / 86400, 1),
                      "line1": title[:110], "streamer": streamer_of(title),
                      "views": int(r.get("video_view_count") or 0), "likes": int(r.get("video_like_count") or 0),
                      "comments": int(r.get("video_comment_count") or 0), "shares": 0})
    for r in fb:
        dt = datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S%z")
        cap = r.get("caption") or ""
        posts.append({"platform": "facebook", "account": r.get("account"), "url": r.get("permalink"),
                      "posted_utc": dt.isoformat(), "slot": slot_of(dt), "age_d": round((now - dt).total_seconds() / 86400, 1),
                      "line1": cap.split("\n")[0][:110], "streamer": streamer_of(cap),
                      "views": int(r.get("views") or 0), "reach": int(r.get("reach") or 0),
                      "likes": int(r.get("likes") or 0), "comments": int(r.get("comments") or 0),
                      "shares": int(r.get("shares") or 0), "plays_unknown": r.get("views") is None,
                      "avg_watch_s": round((r.get("avg_watch_ms") or 0) / 1000, 1)})
    merged = {}
    for p in posts:  # one row per post; keep the highest count if a source repeats a post
        k = p["url"]
        if k not in merged or p["views"] > merged[k]["views"]:
            merged[k] = p
    posts = sorted(merged.values(), key=lambda p: p["posted_utc"], reverse=True)

    lines = [f"# Clip stats {now.astimezone(BXL):%Y-%m-%d %H:%M} Brussels (last {days} days; YouTube Data API, Instagram API, Facebook Graph API)", ""]
    if problems:
        lines += ["PROBLEMS (stats below are incomplete):"] + [f"- {x}" for x in problems] + [""]
    if info:
        lines.append("Accounts: " + "; ".join(
            f"{k} " + ", ".join(f"{a} {b}" for a, b in v.items() if b is not None) for k, v in sorted(info.items())))
        lines.append("")
    groups = sorted({(p["platform"], p.get("account") or "?") for p in posts})
    for plat, acct in groups or [("instagram", "-"), ("youtube", "-"), ("facebook", "-")]:
        ps = [p for p in posts if p["platform"] == plat and (p.get("account") or "?") == acct]
        if not ps:
            lines += [f"## {plat}: no data", ""]
            continue
        if all(p.get("plays_unknown") for p in ps):
            lines.append(f"## {plat} {acct}: {len(ps)} posts, plays unknown (no insights access); "
                         f"likes {sum(p['likes'] for p in ps)}, comments {sum(p['comments'] for p in ps)}")
            lines.append("- " + " | ".join(f"{p['posted_utc'][:10]} {p['likes']}/{p['comments']}: {p['line1'][:60]}" for p in ps[:6]))
            lines.append("")
            continue
        recent = [p for p in ps if p["age_d"] <= 14 and p["age_d"] >= 1]
        m = med([p["views"] for p in recent]) or 1
        lines.append(f"## {plat} {acct}: {len(ps)} posts, 14-day median views {m:.0f}, total views {sum(p['views'] for p in ps)}")
        if plat == "instagram":
            sk = [p["skip_rate"] for p in recent if p.get("skip_rate")]
            aw = [p["avg_watch_s"] for p in recent if p.get("avg_watch_s") and p["avg_watch_s"] < 120]
            lines.append(f"- median skip rate (left in first 3 s) {med(sk):.0%}, median avg watch {med(aw):.1f} s")
        eng = sum(p["likes"] + p["comments"] + p["shares"] for p in ps) / max(sum(p["views"] for p in ps), 1)
        if plat == "facebook":
            aw = [p["avg_watch_s"] for p in recent if p.get("avg_watch_s") and p["avg_watch_s"] < 120]
            lines.append(f"- median avg watch {med(aw):.1f} s")
        lines.append(f"- engagement (likes+comments+shares / views) {eng:.2%} (campaigns want 0.8%+)")
        dead = [p for p in ps if p["views"] == 0 and p["age_d"] >= 0.5 and not p.get("plays_unknown")]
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
    lines.append("Posts (newest first): date Brussels | platform | account | views | skip | watch s | likes/comm | line 1")
    for p in posts[:40]:
        d = datetime.fromisoformat(p["posted_utc"]).astimezone(BXL)
        sk = f"{p['skip_rate']:.0%}" if p.get("skip_rate") is not None and p["platform"] == "instagram" else "-"
        lines.append(f"{d:%m-%d %H:%M} | {p['platform'][:2]} | {(p.get('account') or '?')[:12]} | {p['views']} | {sk} | {p.get('avg_watch_s') or '-'} | "
                     f"{p['likes']}/{p['comments']} | {p['line1'][:80]}")
    os.makedirs(os.path.join(ROOT, "state"), exist_ok=True)
    json.dump({"generated_utc": now.isoformat(timespec="seconds"), "accounts": info, "problems": problems, "posts": posts},
              open(os.path.join(ROOT, "state", "stats.json"), "w"), indent=1, ensure_ascii=False)
    open(os.path.join(ROOT, "state", "stats_summary.md"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines[:20]))


if __name__ == "__main__":
    main()
