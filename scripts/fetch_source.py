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
src = os.path.abspath("src.mp4")
repo = os.environ.get("GITHUB_REPOSITORY", "rotteyjeroen-ship-it/clipper-pipeline")


def url_id(u):
    m = re.search(r"(?:youtu\.be/|[?&]v=|/shorts/|/live/|/embed/)([A-Za-z0-9_-]{11})", u)
    return m.group(1) if m else None


def from_release(v):
    """Footage the clipper PC already uploaded (scripts/pc_fetch.sh) to release src-<id>: YouTube blocks
    GitHub's servers ("Sign in to confirm you're not a bot"), but not Jeroen's home connection."""
    if not v:
        return False
    r = subprocess.run(["gh", "release", "download", f"src-{v}", "-R", repo, "-p", f"src-{v}.mp4", "-O", src,
                        "--clobber"], capture_output=True, text=True)
    return r.returncode == 0 and os.path.exists(src)


LOCAL = os.environ.get("LOCAL_SRC")  # transcribe-branch.yml: audio Jeroen downloaded, pushed as parts; no download
if LOCAL:
    src = os.path.abspath(LOCAL)
    r = None
else:
    r = subprocess.run(["yt-dlp", "--no-warnings", "-j", url], capture_output=True, text=True)
if LOCAL:
    info = {"id": os.environ.get("SRC_ID") or url_id(url), "title": os.environ.get("SRC_TITLE") or None,
            "duration": float(os.environ.get("SRC_DURATION") or 0) or None}
elif r.returncode == 0 and r.stdout.strip():
    info = json.loads(r.stdout.splitlines()[0])
elif from_release(url_id(url)):
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                       capture_output=True, text=True).stdout.strip()
    info = {"id": url_id(url), "title": os.environ.get("TITLE_IN") or None,
            "duration": float(d) if d else None}
    print(f"yt-dlp blocked here; using the clipper PC's upload (release src-{info['id']})")
else:
    sys.exit(f"yt-dlp could not read {url}:\n{r.stderr.strip()[-2000:]}\n"
             f"YouTube blocks GitHub's servers. Download it on the clipper PC instead: "
             f"bash scripts/pc_fetch.sh '{url}' (see prompts/APPLY_ON_CLIPPER_PC.md, batch 9), "
             f"then run this workflow again.")
vid = re.sub(r"[^A-Za-z0-9_-]", "", info["id"])
if not os.path.exists(src):
    subprocess.run(["yt-dlp", "--no-warnings", "-N", "8", "-f", "bv*[height<=480]+ba/b[height<=480]/b",
                    "--merge-output-format", "mp4", "-o", src, url], check=True)
asset = f"https://github.com/{repo}/releases/download/src-{vid}/src-{vid}.mp4"
s = {"name": name, "platform": "provided", "channel": name.lower().replace(" ", ""), "lane": lane,
     "campaign": None if campaign in ("", "none") else campaign, "url": src, "source_url": url}
v = {"id": vid, "title": info.get("title"), "duration": info.get("duration")}
if lang != "en":
    s["language"] = lang
ok, meta = watch.process(s, v, 5 * 3600)
if not ok:
    sys.exit(f"failed: {meta}")
if LOCAL:
    meta["source_mp4"] = os.environ.get("SRC_VIDEO_NOTE") or None
    meta["note"] = ("campaign-provided footage, transcribed from audio only; the video is NOT on GitHub "
                    "(see source_mp4 for where it is), cut it from there")
else:
    meta["source_mp4"] = asset
    meta["note"] = "campaign-provided footage: cut from source_mp4 (github release), not from the platform"
watch.save(os.path.join(watch.ROOT, meta["path"], "meta.json"), meta)
ready = watch.load(watch.READY, [])
ready = [m for m in ready if m["vod_id"] != vid]
ready.insert(0, meta)
watch.save(watch.READY, ready)
open(os.environ.get("GITHUB_OUTPUT", "/dev/null"), "a").write(f"vid={vid}\n")
print(f"ready: {name} {vid} -> {meta['path']} (asset {asset})")
