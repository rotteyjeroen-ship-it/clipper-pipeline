#!/usr/bin/env python3
"""cr_campaigns.py [--no-detail] [--max-pages 30]
Content Rewards campaign data without Chrome or a login (built 14 Dec 2026).

Source: the public JSON API the contentrewards.com/c/discover page itself uses (no cookies, no key):
  list    https://contentrewards.com/api/campaign/campaigns/discover?collapseGroups=false&limit=50&view=summary
          &sortBy=featured[&cursor=<pagination.nextCursor>]
  detail  https://contentrewards.com/api/campaign/campaigns/<id>   (status + statusReason, rules, requirements)
Undocumented, so it can change: a missing field or an almost empty list makes this script exit 1 (the workflow
then fails and GitHub emails Jeroen) after writing a PROBLEMS line into the summary. ~1 request per second.

Writes
  state/cr/discover.json   every listed campaign, compact (id, name, org, payout per platform, budget, spent, ...)
  state/cr/watched.json    only if config/cr_watch.json exists (NOT committed: which campaigns we joined stays out of
                           this public repo; the clipper PC's pc_housekeeping.py checks our campaigns logged in)
  state/cr/history.json    spent-over-time for shortlisted + watched campaigns (burn rate, days of budget left)
  state/cr/summary.md      what Claude's tasks read: the scout shortlist per lane (public market data only)
What it can NOT see (needs the logged-in site, so Chrome): our submissions, approvals, our views/earnings, and
"submissions closed" (a closed campaign can still say active here)."""
import sys, os, json, re, time, urllib.request, urllib.error, urllib.parse
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "state", "cr")
BXL = ZoneInfo("Europe/Brussels")
API = "https://contentrewards.com/api/campaign/campaigns/"
UA = "clipper-pipeline-cr (personal campaign scout, ~1 req/s)"
OUR_PLATFORMS = ("youtube", "facebook")      # TikTok paused 24 Nov 2026; Instagram paused 17 Dec 2026 (non-original flag)
# 20 Dec 2026 (Jeroen: "change the scout, put all effort into YouTube"): most campaigns have a minimum payout per clip
# (minPayoutCents). At $1/1K with a $10 minimum a clip earns nothing below 10K views. The scout now compares that
# "views needed per clip" with our real YouTube views (state/stats.json) and only shortlists campaigns we can reach.
REACH_X = 2.0          # reachable: views needed <= 2x our 14-day median YouTube views in that lane
FALLBACK_MEDIAN = 1000  # if state/stats.json is missing or has no YouTube posts for a lane
LANE_ACCOUNTS = {"gta": ("leonidadashcam123", "Vice City Clips DE HQ"), "streamer_irl": ("dailystreamdosehq",),
                 "film_tv_music": ("dailystreamdosehq", "leonidadashcam123", "Vice City Clips DE HQ")}
LIST_KEYS = ("id", "name", "budgetCents", "metrics", "payouts", "platforms", "status")

# Lanes (see config/campaigns.json lane_tags). Matched on name + description + categories, lower case.
LANES = {
    "gta": r"\bgta\b|gta ?(6|vi)\b|grand theft auto",
    "streamer_irl": r"\bstreamer|\bstream(s|ing)?\b|twitch|\bkick\b|\birl\b|podcast|live ?stream|\bvods?\b",
    "film_tv_music": r"\bmovie|\bfilm\b|\btv\b|series|trailer|netflix|\bshow\b|album|\bsong\b|\bsound\b|music",
}
# A GTA campaign that is really "put our song under GTA edits" goes to film_tv_music, not gta.
MUSIC_HINT = r"music|\bsong\b|\bsound\b|album|ft\.|feat\.|records|\bdj\b"


def now():
    return datetime.now(timezone.utc)


def get(url, tries=3):
    last = None
    for i in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"success": False, "error": {"code": "NOT_FOUND"}}
            last = f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:200]}"
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(10 * (i + 1))
                continue
            break
        except Exception as e:                                   # network hiccup
            last = repr(e)
            time.sleep(5 * (i + 1))
    raise RuntimeError(last)


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return default


def save(path, data, indent=1):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent, separators=None if indent else (",", ":"))
        f.write("\n")


def usd(cents):
    return None if cents is None else round(cents / 100, 2)


def compact(c):
    m = c.get("metrics") or {}
    budget = c.get("budgetCents") or 0
    spent = m.get("budgetSpentCents") or 0
    pays = {}
    for p in c.get("payouts") or []:
        pays[p.get("platform")] = {"per_1k": usd(p.get("rateCents")), "min": usd(p.get("minPayoutCents")),
                                   "max": usd(p.get("maxPayoutCents")), "type": p.get("payoutType")}
    text = " ".join([c.get("name") or "", c.get("description") or "",
                     " ".join(x.get("name", "") for x in c.get("categories") or [])]).lower()
    short_text = " ".join([c.get("name") or "", c.get("organizationName") or "",
                           " ".join(x.get("name", "") for x in c.get("categories") or [])]).lower()
    ours = {k: v for k, v in pays.items() if k in OUR_PLATFORMS and v.get("per_1k")}
    return {
        "id": c["id"], "name": (c.get("name") or "").strip(), "org": c.get("organizationName"),
        "url": f"https://contentrewards.com/c/campaigns/{c['id']}",
        "type": c.get("payoutType"), "status": c.get("status"), "platforms": c.get("platforms") or [],
        "payouts": pays, "best_our_per_1k": max((v["per_1k"] for v in ours.values()), default=None),
        "budget_usd": usd(budget), "spent_usd": usd(spent), "left_usd": usd(max(budget - spent, 0)),
        "progress_pct": round((m.get("budgetProgressBps") or 0) / 100, 1),
        "creators": m.get("creatorCount"), "approved_clips": m.get("approvedSubmissionCount"),
        "total_views": m.get("totalViews"), "requires_application": bool(c.get("requiresApplication")),
        "categories": [x.get("name") for x in c.get("categories") or []],
        "launched": c.get("launchDate"), "listed": c.get("listedAt"),
        "lanes": lanes_of(text, short_text),
    }


def lanes_of(text, short_text):
    # streamer_irl only on name/org/categories: almost every brand brief says "stream" somewhere
    out = [k for k, rx in LANES.items() if re.search(rx, short_text if k == "streamer_irl" else text)]
    if re.search(r"\bugc\b|scripted|skits?\b|face on camera", short_text):
        return []                       # needs our own face / acting: not a clipping job for us
    if "gta" in out and re.search(MUSIC_HINT, text):
        out.remove("gta")
        if "film_tv_music" not in out:
            out.append("film_tv_music")
    return out


def fetch_list(max_pages):
    cur, out, pages = None, [], 0
    while pages < max_pages:
        q = {"collapseGroups": "false", "limit": "50", "view": "summary", "sortBy": "featured"}
        if cur:
            q["cursor"] = cur
        j = get(API + "discover?" + urllib.parse.urlencode(q))
        data = j.get("data")
        if not isinstance(data, list):
            raise RuntimeError(f"list answer has no data array (keys: {list(j)[:8]})")
        out.extend(data)
        pages += 1
        cur = (j.get("pagination") or {}).get("nextCursor")
        if not cur or not data:
            break
        time.sleep(1)
    return out, pages


def detail(cid):
    j = get(API + cid)
    d = j.get("data") if isinstance(j, dict) else None
    if not d or not j.get("success", True):
        return {"id": cid, "found": False}
    m = d.get("metrics") or {}
    cfg = d.get("configuration") or {}
    budget = cfg.get("budget") or 0
    spent = m.get("budgetSpentCents") or 0
    rules = cfg.get("rules") or {}
    req = cfg.get("requirement") or {}
    flags = []
    if (rules.get("sound") or {}).get("mustUseProvided"):
        flags.append("must use their sound")
    if (rules.get("sound") or {}).get("keepOriginalAudio"):
        flags.append("keep original audio")
    if rules.get("faceOnCamera") or req.get("faceOnCamera"):
        flags.append("face on camera")
    if (rules.get("branding") or {}).get("logoRequired") or req.get("brandLogo"):
        flags.append("logo required")
    if req.get("linkInBio"):
        flags.append("link in bio")
    if req.get("preApproval"):
        flags.append("pre-approval")
    if req.get("draftCaptionRequired"):
        flags.append("draft caption review")
    return {
        "id": cid, "found": True, "name": (d.get("name") or "").strip(), "status": d.get("status"),
        "status_reason": d.get("statusReason"), "status_changed": d.get("statusChangedAt"),
        "budget_usd": usd(budget), "spent_usd": usd(spent), "left_usd": usd(max(budget - spent, 0)),
        "progress_pct": round((m.get("budgetProgressBps") or 0) / 100, 1),
        "total_views": m.get("totalViews"), "approved_clips": m.get("approvedSubmissionCount"),
        "flags": flags, "url": f"https://contentrewards.com/c/campaigns/{cid}",
    }


def status_text(w):
    if not w.get("found"):
        return "not listed any more (hidden, finished or private)"
    s, r = w.get("status"), w.get("status_reason")
    if s == "paused" and r == "budget_exhausted":
        return "Paused: out of budget"
    if s == "paused":
        return f"Paused by brand ({r})" if r else "Paused"
    if s == "active":
        return "Active"
    return f"{s} ({r})" if r else str(s)


def burn(hist, cid, left):
    """Days of budget left from the spend over the stored points (None when too few or flat)."""
    pts = hist.get(cid) or []
    if len(pts) < 2 or left is None:
        return None
    t0, s0 = pts[0]
    t1, s1 = pts[-1]
    hours = (datetime.fromisoformat(t1) - datetime.fromisoformat(t0)).total_seconds() / 3600
    if hours < 2 or s1 <= s0:
        return None
    per_day = (s1 - s0) / hours * 24
    return round(left / per_day, 1), round(per_day)


def money(x):
    return "?" if x is None else (f"${x:,.0f}" if x >= 100 else f"${x:,.2f}")


def views_needed(c):
    """Views one clip needs before it earns anything (min payout / rate), on the best of our platforms. 0 = no minimum."""
    best = None
    for plat in OUR_PLATFORMS:
        p = c["payouts"].get(plat) or {}
        if not p.get("per_1k"):
            continue
        need = round((p.get("min") or 0) / p["per_1k"] * 1000)
        best = need if best is None else min(best, need)
    return best


def our_youtube_views():
    """Per lane: (median, best) YouTube views of our posts in the last 14 days, from state/stats.json."""
    posts = load(os.path.join(ROOT, "state", "stats.json"), {}).get("posts") or []
    out = {}
    for lane, accts in LANE_ACCOUNTS.items():
        v = sorted(x.get("views") or 0 for x in posts if str(x.get("platform", "")).startswith("you")
                   and x.get("account") in accts and (x.get("age_d") or 0) <= 14 and (x.get("age_d") or 0) >= 1)
        out[lane] = (v[len(v) // 2], v[-1]) if v else (FALLBACK_MEDIAN, FALLBACK_MEDIAN)
    return out


def rate_line(c):
    bits = []
    for plat in ("instagram", "youtube", "facebook", "tiktok", "x"):
        p = c["payouts"].get(plat)
        if p and p.get("per_1k"):
            bits.append(f"{plat[:2].upper()} ${p['per_1k']:.2f}")
    return ", ".join(bits) or (c.get("type") or "?")


def main():
    args = sys.argv[1:]
    max_pages = int(args[args.index("--max-pages") + 1]) if "--max-pages" in args else 30
    want_detail = "--no-detail" not in args
    t = now()
    stamp = t.isoformat(timespec="seconds")
    problems = []

    prev = {c["id"]: c for c in load(os.path.join(OUT, "discover.json"), {}).get("campaigns", [])}
    prev_watched = {w["id"]: w for w in load(os.path.join(OUT, "watched.json"), {}).get("campaigns", [])}
    hist = load(os.path.join(OUT, "history.json"), {})
    watch_cfg = load(os.path.join(ROOT, "config", "cr_watch.json"), {}).get("campaigns", [])

    raw, pages = [], 0
    try:
        raw, pages = fetch_list(max_pages)
        if raw:
            missing = [k for k in LIST_KEYS if k not in raw[0]]
            if missing:
                problems.append(f"list API changed: fields missing {missing}")
        if len(raw) < 50:
            problems.append(f"list API returned only {len(raw)} campaigns ({pages} pages): format or access changed")
    except Exception as e:
        problems.append(f"list API failed: {e}")

    seen, camps = set(), []
    for c in raw:
        if c.get("id") in seen or any(k not in c for k in ("id", "name")):
            continue
        seen.add(c["id"])
        try:
            camps.append(compact(c))
        except Exception as e:
            problems.append(f"could not read campaign {c.get('id')}: {e!r}")
            break

    usable = [c for c in camps if c["best_our_per_1k"] and c["status"] == "active" and (c["left_usd"] or 0) > 0]
    new_ids = {c["id"] for c in camps} - set(prev) if prev else set()

    def score(c):  # $ per 1K on our platforms, weighted by how much budget is left (capped)
        return c["best_our_per_1k"] * min(c["left_usd"] or 0, 3000)

    ours = our_youtube_views()
    for c in usable:
        c["views_needed"] = views_needed(c)
    short, stretch = {}, {}
    for lane, n in (("gta", 15), ("streamer_irl", 15), ("film_tv_music", 8)):
        med, best = ours[lane]
        pool = [c for c in usable if lane in c["lanes"] and (c["left_usd"] or 0) >= 200 and c["progress_pct"] < 95]
        short[lane] = sorted([c for c in pool if (c["views_needed"] or 0) <= med * REACH_X],
                             key=score, reverse=True)[:n]
        # "higher tickets": what we could bid on once our views grow; easiest first
        stretch[lane] = sorted([c for c in pool if (c["views_needed"] or 0) > med * REACH_X],
                               key=lambda c: (c["views_needed"], -score(c)))[:5]

    # details: our campaigns + the shortlisted ones (rules flags)
    watched, details = [], {}
    if want_detail:
        ids = [w["id"] for w in watch_cfg] + [c["id"] for lane in short.values() for c in lane]
        for cid in dict.fromkeys(ids):
            try:
                details[cid] = detail(cid)
            except Exception as e:
                problems.append(f"detail API failed for {cid}: {e}")
            time.sleep(1)
    for w in watch_cfg:
        d = dict(details.get(w["id"]) or {"id": w["id"], "found": None})
        d.update({"key": w.get("key"), "account": w.get("account"), "note": w.get("note")})
        d["status_text"] = status_text(d) if d.get("found") is not None else "not checked"
        watched.append(d)

    # spend history (only campaigns we care about, last 16 points each, ~2 days at 3-hourly runs)
    track = {c["id"]: c["spent_usd"] for lane in short.values() for c in lane}
    track.update({w["id"]: w.get("spent_usd") for w in watched if w.get("found")})
    for cid, spent in track.items():
        if spent is None:
            continue
        pts = hist.get(cid, [])
        if not pts or pts[-1][1] != spent or len(pts) == 1:
            pts.append([stamp, spent])
        hist[cid] = pts[-16:]
    cutoff = t.timestamp() - 14 * 86400
    hist = {k: v for k, v in hist.items() if v and datetime.fromisoformat(v[-1][0]).timestamp() > cutoff}

    # changes on our campaigns since the last run
    changes = []
    for w in watched:
        p = prev_watched.get(w["id"])
        if not p or w.get("found") is None:
            continue
        name = w.get("key") or w.get("name") or w["id"]
        if p.get("status_text") != w.get("status_text"):
            changes.append(f"{name}: {p.get('status_text')} → {w.get('status_text')}")
        if (w.get("budget_usd") or 0) > (p.get("budget_usd") or 0):
            changes.append(f"{name}: budget raised {money(p.get('budget_usd'))} → {money(w.get('budget_usd'))}"
                           f" (left now {money(w.get('left_usd'))})")

    # ---------- write ----------
    if camps:
        save(os.path.join(OUT, "discover.json"), {"fetched_at": stamp, "pages": pages, "count": len(camps),
                                                   "campaigns": camps}, indent=None)
    if want_detail and watch_cfg:
        save(os.path.join(OUT, "watched.json"), {"fetched_at": stamp, "campaigns": watched})
    save(os.path.join(OUT, "history.json"), hist)

    loc = t.astimezone(BXL).strftime("%Y-%m-%d %H:%M")
    L = [f"# Content Rewards campaigns ({loc} Brussels)",
         f"Public campaign API, no login. {len(camps)} listed campaigns, {len(usable)} active with budget on "
         f"YouTube/Facebook, {len(new_ids)} new since the last run. Rates are $ per 1K views.",
         "Not in here: our own campaigns, submissions and earnings (logged-in only: pc_housekeeping.py / Chrome), "
         "and 'submissions closed' (such a campaign can still say Active).", ""]
    L.append("## PROBLEMS")
    L += [f"- {p}" for p in problems] or ["- none"]
    if watch_cfg:
        L += ["", "## Changes on our campaigns since the last run"]
        L += [f"- {c}" for c in changes] or ["- none"]
        L += ["", "## Our campaigns (config/cr_watch.json)"]
        for w in watched:
            b = burn(hist, w["id"], w.get("left_usd")) if w.get("found") else None
            extra = f", budget runs out in ~{b[0]} days at ${b[1]}/day" if b else ""
            note = f" [note: {w['note']}]" if w.get("note") else ""
            if w.get("found"):
                L.append(f"- {w.get('key')}: {w['status_text']}; {money(w.get('left_usd'))} of "
                         f"{money(w.get('budget_usd'))} left ({w.get('progress_pct')}% spent){extra}{note}")
            else:
                L.append(f"- {w.get('key')}: {w['status_text']}{note}")
    labels = {"gta": "GTA 6 lane (leonidadashcam123, German channel)",
              "streamer_irl": "Streamer & IRL lane (dailystreamdosehq)",
              "film_tv_music": "Film / TV / music (alert-only lane; also GTA 'use our song' campaigns)"}
    for lane, rows in short.items():
        med, best = ours[lane]
        L += ["", f"## Shortlist: {labels[lane]}",
              f"REACHABLE ONLY: views a clip needs before it earns (min payout / rate) <= {REACH_X:g}x our 14-day median "
              f"YouTube views ({med:,}; best {best:,}). Rank by $/1K on YouTube/Facebook × budget left (capped at $3K); "
              "★ = new since last run. Instagram and TikTok rates are ignored (paused)."]
        if not rows:
            L.append("- nothing reachable right now: keep growing (no campaign)")
        for c in rows:
            d = details.get(c["id"]) or {}
            b = burn(hist, c["id"], c["left_usd"])
            bits = [rate_line(c), f"needs {c['views_needed'] or 0:,} views/clip",
                    f"{money(c['left_usd'])} left of {money(c['budget_usd'])}"]
            if b:
                bits.append(f"~{b[0]} days of budget at ${b[1]}/day")
            if c["requires_application"]:
                bits.append("application needed")
            if d.get("flags"):
                bits.append("; ".join(d["flags"]))
            star = "★ " if c["id"] in new_ids else ""
            L.append(f"- {star}{c['name']} ({c['org']}) [{c['type']}]: " + ", ".join(bits) + f" {c['url']}")
    L += ["", "## Higher tickets (not reachable yet: min payout needs more views per clip than we get)",
          "Easiest first per lane. Watch the gap between 'needs' and our median shrink; do NOT join these."]
    for lane, rows in stretch.items():
        med, best = ours[lane]
        for c in rows:
            L.append(f"- [{lane}] {c['name']} ({c['org']}): needs {c['views_needed']:,} views/clip "
                     f"(our median {med:,}, best {best:,}), {rate_line(c)}, {money(c['left_usd'])} left {c['url']}")
    L.append("")
    with open(os.path.join(OUT, "summary.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L))
    print("\n".join(L[:40]))
    if problems:
        print("PROBLEMS:", *problems, sep="\n- ", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
