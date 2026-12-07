#!/usr/bin/env python3
"""fetch_source.py <video url> <name> <lane> <campaign> [language]
For campaigns that provide their own source footage (e.g. a YouTube upload of a stream), which the clip tasks'
cloud sessions can't download (YouTube asks them to sign in). Run by .github/workflows/fetch-source.yml:
downloads the video once at <=480p (src.mp4 in the working dir; the workflow attaches it to a GitHub release
so the clip tasks can download it from github.com), then transcribes and ranks it exactly like an ended VOD
and adds it to state/ready.json (meta.json gets source_mp4 = the release asset URL)."""
import sys, os, json, subprocess, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import watch  # noqa: E402

url, name, lane, campaign = sys.argv[1:5]
lang = sys.argv[5] if len(sys.argv) > 5 else "en"
r = subprocess.run(["yt-dlp", "--no-warnings", "-j", url], capture_output=True, text=True)
if r.returncode != 0 or not r.stdout.strip():
    sys.exit(f"yt-dlp could not read {url}:\n{r.stderr.strip()[-2000:]}")
info = json.loads(r.stdout.splitlines()[0])
vid = re.sub(r"[^A-Za-z0-9_-]", "", info["id"])
src = os.path.abspath("src.mp4")
if not os.path.exists(src):
    subprocess.run(["yt-dlp", "--no-warnings", "-N", "8", "-f", "bv*[height<=480]+ba/b[height<=480]/b",
                    "--merge-output-format", "mp4", "-o", src, url], check=True)
repo = os.environ.get("GITHUB_REPOSITORY", "rotteyjeroen-ship-it/clipper-pipeline")
asset = f"https://github.com/{repo}/releases/download/src-{vid}/src-{vid}.mp4"
s = {"name": name, "platform": "provided", "channel": name.lower().replace(" ", ""), "lane": lane,
     "campaign": None if campaign in ("", "none") else campaign, "url": src, "source_url": url}
v = {"id": vid, "title": info.get("title"), "duration": info.get("duration")}
if lang != "en":
    s["language"] = lang
ok, meta = watch.process(s, v, 5 * 3600)
if not ok:
    sys.exit(f"failed: {meta}")
meta["source_mp4"] = asset
meta["note"] = "campaign-provided footage: cut from source_mp4 (github release), not from the platform"
watch.save(os.path.join(watch.ROOT, meta["path"], "meta.json"), meta)
ready = watch.load(watch.READY, [])
ready = [m for m in ready if m["vod_id"] != vid]
ready.insert(0, meta)
watch.save(watch.READY, ready)
open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a").write(f"vid={vid}\n")
print(f"ready: {name} {vid} -> {meta['path']} (asset {asset})")
