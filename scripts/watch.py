#!/usr/bin/env python3
"""watch.py [--check] [--baseline] [--only VOD_ID] [--max-hours H]
Hourly watcher (GitHub Actions). For every enabled streamer in config/streamers.json:
  - records whether they're live (state/live.json, read by Claude's cheap live check),
  - finds VODs that have ENDED since the watcher started tracking them,
  - transcribes each new ended VOD (find_moments.py) and ranks moments (candidates.py),
  - writes vods/<streamer>/<vod_id>/{meta.json,candidates.txt,transcript.txt,segs.jsonl,loud.txt}
    and adds it to state/ready.json (newest first).
Claude's tasks only read ready.json + candidates.txt; they never download or transcribe.
--baseline: mark every VOD that exists right now as already seen (first run), except live ones.
"""
import sys, os, json, re, subprocess, time, shutil
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = os.path.join(ROOT, "config", "streamers.json")
SEEN = os.path.join(ROOT, "state", "seen.json")
LIVE = os.path.join(ROOT, "state", "live.json")
READY = os.path.join(ROOT, "state", "ready.json")
KEEP_DAYS = 14
MIN_WORDS_PER_H = 400  # normal streams give 4,000-9,000 words per hour


def now():
    return datetime.now(timezone.utc)


def load(p, d):
    try:
        return json.load(open(p))
    except (FileNotFoundError, json.JSONDecodeError):
        return d


def save(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    json.dump(d, open(tmp, "w"), indent=1, ensure_ascii=False)
    os.replace(tmp, p)


def ytdlp_lines(args, timeout=90):
    try:
        r = subprocess.run(["yt-dlp", "--no-warnings", *args], capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None
    if r.returncode and not r.stdout.strip():
        print(f"  yt-dlp failed: {(r.stderr or '').strip().splitlines()[-1:] }")
        return None
    return [l for l in r.stdout.splitlines() if l.strip()]


def channel_url(s):
    return f"https://www.twitch.tv/{s['channel']}" if s["platform"] == "twitch" else f"https://kick.com/{s['channel']}"


def videos_url(s):
    if s["platform"] == "twitch":
        return f"https://www.twitch.tv/{s['channel']}/videos?filter=archives&sort=time"
    return f"https://kick.com/{s['channel']}/videos"


def vod_url(s, vid):
    if s["platform"] == "twitch":
        return f"https://www.twitch.tv/videos/{vid.lstrip('v')}"
    return f"https://kick.com/{s['channel']}/videos/{vid}"


def is_live(s):
    if s["platform"] == "twitch":
        out = ytdlp_lines(["--print", "%(is_live)s|%(title)s", channel_url(s)], timeout=60)
        if not out:
            return False, None  # offline channels make yt-dlp error out
        live, _, title = out[0].partition("|")
        return live == "True", title
    return None, None  # kick: decided from the newest VOD's is_live below


def list_vods(s, n=3):
    out = ytdlp_lines(["--flat-playlist", "-I", f"1:{n}", "--print", "%(id)s\t%(title)s\t%(duration)s",
                       videos_url(s)])
    vods = []
    for l in out or []:
        parts = l.split("\t")
        if len(parts) >= 3:
            vid, title, dur = parts[0], parts[1], parts[2]
            if s["platform"] == "twitch":
                vid = vid.lstrip("v")  # same id style as data/clips/used
            vods.append({"id": vid, "title": title, "duration": None if dur in ("NA", "None") else float(dur)})
    return vods


def vod_info(s, vid):
    out = ytdlp_lines(["-j", vod_url(s, vid)], timeout=90)
    if not out:
        return {}
    try:
        d = json.loads(out[0])
    except json.JSONDecodeError:
        return {}
    return {k: d.get(k) for k in ("duration", "timestamp", "is_live", "title", "chapters")}


def game_ok(s, info, min_s=1800):
    """True if the streamer's game_filter was played for min_s within the part we transcribe (last_hours).
    Twitch lists the games as chapters; without chapters the VOD is let through rather than lost."""
    ch = info.get("chapters") or []
    if not s.get("game_filter") or not ch:
        return True
    end = info.get("duration") or max(c.get("end_time") or 0 for c in ch)
    start = max(0, end - s["last_hours"] * 3600) if s.get("last_hours") else 0
    played = sum(max(0, min(c.get("end_time") or end, end) - max(c.get("start_time") or 0, start))
                 for c in ch if re.search(s["game_filter"], c.get("title") or "", re.I))
    return played >= min_s


def process(s, v, budget_s):
    vid = v["id"]
    out = os.path.join(ROOT, "vods", s["name"].replace(" ", "_"), vid)
    work = os.path.join("/tmp", "work", vid)
    os.makedirs(work, exist_ok=True)
    t0 = time.time()
    url = s.get("url") or vod_url(s, vid)  # fetch_source.py passes a local file for provided footage
    print(f"  processing {s['name']} {vid} ({(v.get('duration') or 0) / 3600:.1f} h) {url}", flush=True)
    cmd = [sys.executable, os.path.join(ROOT, "scripts", "find_moments.py"), url, work]
    if s.get("last_hours"):
        cmd += ["-", str(s["last_hours"])]
    env = dict(os.environ)
    # one VOD may use at most 2.5 h, so a queue of several still gets done; find_moments falls back to
    # the fast model by itself if the good one would not finish inside this
    env["FM_BUDGET_S"] = str(max(min(budget_s - 600, 9000), 900))
    if s.get("language"):
        env["WHISPER_LANG"] = s["language"]
    env["FM_HOTWORDS"] = ", ".join([s["name"], s["channel"]] + s.get("hotwords", []))
    r = subprocess.run(cmd, timeout=budget_s, env=env)
    if r.returncode:
        return False, "find_moments failed"
    # a near-empty transcript means muted/missing audio or a broken download: fail it so it is retried
    words = sum(len(l.split()) - 1 for l in open(os.path.join(work, "transcript.txt"))) \
        if os.path.exists(os.path.join(work, "transcript.txt")) else 0
    hours = min((v.get("duration") or 0) / 3600, s.get("last_hours") or 99) or 1
    if words < MIN_WORDS_PER_H * hours:
        shutil.rmtree(work, ignore_errors=True)
        return False, f"transcript nearly empty ({words} words for {hours:.1f} h): muted or broken audio?"
    r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "candidates.py"), work, "--lane", s["lane"]],
                       capture_output=True, text=True)
    print("  " + (r.stdout or r.stderr).strip())
    if r.returncode:
        return False, "candidates failed"
    os.makedirs(out, exist_ok=True)
    for f in ("candidates.txt", "transcript.txt", "segs.jsonl", "loud.txt"):
        if os.path.exists(os.path.join(work, f)):
            shutil.copy(os.path.join(work, f), os.path.join(out, f))
    meta = {"vod_id": vid, "streamer": s["name"], "platform": s["platform"], "lane": s["lane"],
            "campaign": s.get("campaign"), "url": s.get("source_url") or url, "title": v.get("title"), "duration_s": v.get("duration"),
            "stream_start_utc": v.get("start_utc"), "processed_at": now().isoformat(timespec="seconds"),
            "processing_s": int(time.time() - t0), "transcribed_last_hours": s.get("last_hours"),
            "path": os.path.relpath(out, ROOT)}
    save(os.path.join(out, "meta.json"), meta)
    shutil.rmtree(work, ignore_errors=True)
    return True, meta


def prune(ready):
    cutoff = now().timestamp() - KEEP_DAYS * 86400
    keep = []
    for m in ready:
        try:
            t = datetime.fromisoformat(m["processed_at"]).timestamp()
        except Exception:
            t = now().timestamp()
        if t < cutoff:
            shutil.rmtree(os.path.join(ROOT, m["path"]), ignore_errors=True)
        else:
            keep.append(m)
    return keep


def main():
    baseline = "--baseline" in sys.argv
    only = sys.argv[sys.argv.index("--only") + 1] if "--only" in sys.argv else None
    max_h = float(sys.argv[sys.argv.index("--max-hours") + 1]) if "--max-hours" in sys.argv else 5.0
    deadline = time.time() + max_h * 3600
    cfg = load(CFG, {"streamers": []})
    seen = load(SEEN, {})
    live = load(LIVE, {})
    ready = load(READY, [])
    todo = []

    for s in cfg["streamers"]:
        if not s.get("enabled"):
            continue
        name = s["name"]
        print(f"{name} ({s['platform']}/{s['channel']})", flush=True)
        lv, ltitle = is_live(s)
        vods = list_vods(s)
        if vods is None or (not vods and lv is None):
            print("  could not list VODs")
            continue
        newest_live = False
        # a streamer seen for the first time: existing VODs count as old (only new streams get clipped)
        first_time = not any(k.startswith(name + "/") for k in seen)
        for i, v in enumerate(vods):
            key = f"{name}/{v['id']}"
            st = seen.get(key, {})
            if only and v["id"] != only:
                continue
            if st.get("status") in ("done", "skipped", "old") and not only:
                continue
            info = vod_info(s, v["id"])
            v.update({k: info[k] for k in ("duration", "title") if info.get(k)})
            if info.get("timestamp"):
                v["start_utc"] = datetime.fromtimestamp(info["timestamp"], timezone.utc).isoformat(timespec="seconds")
            vod_live = info.get("is_live")
            if vod_live is None:  # twitch flat list: the newest VOD is live while the channel is live
                vod_live = bool(lv) and i == 0
            if i == 0:
                newest_live = bool(vod_live)
            if vod_live:
                seen[key] = {"status": "live", "since": st.get("since") or now().isoformat(timespec="seconds")}
                continue
            if (baseline or first_time) and not only and st.get("status") != "live":
                seen[key] = {"status": "old"}
                continue
            if s.get("title_filter") and not re.search(s["title_filter"], v.get("title") or "", re.I):
                seen[key] = {"status": "skipped", "why": "title"}
                continue
            if not game_ok(s, info):
                seen[key] = {"status": "skipped", "why": "game"}
                continue
            if (v.get("duration") or 0) < s.get("min_minutes", 20) * 60:
                seen[key] = {"status": "skipped", "why": "short"}
                continue
            if st.get("tries", 0) >= 2:
                seen[key] = {"status": "skipped", "why": "failed twice"}
                continue
            todo.append((s, v, key))
        if lv is None:
            lv = newest_live
        prev = live.get(name, {})
        live[name] = {"live": bool(lv), "title": (vods[0]["title"] if vods else None) or ltitle,
                      "lane": s["lane"], "campaign": s.get("campaign"),
                      "live_since": (prev.get("live_since") if prev.get("live") else now().isoformat(timespec="seconds")) if lv else None,
                      "last_vod": vods[0]["id"] if vods else None,
                      "checked_at": now().isoformat(timespec="seconds")}
        print(f"  live={bool(lv)}  vods={[v['id'] for v in vods]}")

    save(LIVE, live)
    save(SEEN, seen)
    if "--check" in sys.argv:  # light pass: tell the workflow whether the heavy step is needed
        gh = os.environ.get("GITHUB_OUTPUT")
        if gh:
            open(gh, "a").write(f"has_work={'true' if todo else 'false'}\n")
        print(f"check: {len(todo)} VOD(s) to process: {[k for _, _, k in todo]}")
        return
    for s, v, key in todo:
        left = deadline - time.time()
        if left < 900:
            print(f"  out of time, leaving {key} for the next run")
            break
        st = seen.get(key, {})
        seen[key] = {"status": "processing", "tries": st.get("tries", 0) + 1}
        save(SEEN, seen)
        try:
            ok, meta = process(s, v, int(left))
        except subprocess.TimeoutExpired:
            ok, meta = False, "timeout"
        if ok:
            seen[key] = {"status": "done"}
            ready = [m for m in ready if m["vod_id"] != v["id"]]
            ready.insert(0, meta)
        else:
            seen[key]["error"] = meta
            print(f"  FAILED {key}: {meta}")
        save(SEEN, seen)
        save(READY, ready)
    save(READY, prune(ready))
    print(f"done: {len(todo)} VOD(s) queued this run")


if __name__ == "__main__":
    main()
