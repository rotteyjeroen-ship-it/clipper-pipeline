#!/usr/bin/env python3
"""pc_uploader.py: publishes queued clips from the clipper PC through the APIs, with no Claude session and no Chrome.

Runs every 5 minutes from Windows Task Scheduler (see scripts/install_uploader.cmd). Python standard library only.

HOW IT WORKS
  A Claude task (Live clip maker / Daily clip batch) drops one job file per post into the outbox folder:
      <UPLOADER HOME>\\outbox\\<queue id>.json
      {"id": "<queue id>", "account": "dailystreamdosehq", "caption": "...",
       "slot": "2026-12-10T23:00:00+01:00" (or "now"), "media_url": "https://...mp4",
       "video_file": "C:\\\\...\\\\clip.mp4" (optional, a local file wins over media_url),
       "video_parts": ["C:\\\\...\\\\x.mp4.part00", ...], "video_sha256": "<sha256 of the joined mp4 as stored on this PC>" (optional, long
       videos: a Claude cloud session can only write files up to 25 MB to this PC, so it sends the mp4 in parts;
       they are joined here in list order and checked against video_sha256; wrong or missing part = no post; parts in
       Clipper\\story\\weekly are deleted after a successful post),
       "facebook": true/false, "share_to_feed": true,
       "instagram": true (default; false = no Instagram part, e.g. a Buffer-only job),
       "buffer": [ {"channel_id": "<Buffer channel id>", "service": "youtube" | "instagram",
                    "title": "<YouTube title>", "category_id": "20", "text": "<optional, default caption>",
                    "media_url": "<optional, default the job's media_url>", "first_comment": "<optional>"} ],
       "youtube": [ {"channel": "leonidadashcam123" | "dailystreamdosehq" | "ViceCityClipsDE", "title": "<title>",
                     "description": "<optional, default caption>", "category_id": "20",
                     "media_url": "<optional, default the job's media_url>",
                     "long": true (weekly long-form video, batch 15: result url is youtu.be, not /shorts/),
                     "thumbnail_file": "C:\\...\\thumb.jpg" or "thumbnail_url": "https://..." (optional custom
                     thumbnail; a failure is reported in the result but never fails the upload)} ]}
  From 2 minutes before its slot, the job is published. A job more than 3 hours past its slot is not posted
  (result ok false, "expired") so the Chrome poster's fallback can take it.

  Mode "direct" (used when <SECRETS>\\ig_tokens.json exists): the clip is uploaded straight from this PC to
  Instagram (resumable upload on rupload.facebook.com; video_url as fallback) and, for "facebook": true, to the
  account's Facebook Page as a Reel (needs <SECRETS>\\fb_page_tokens.json). The result goes to
  state/published/<id>.json on the repo's main branch (same format as the publish-ig workflow), so the Chrome
  poster reads it exactly as before. Needs <SECRETS>\\gh_token.txt for that (fine-grained token, this repo only,
  Contents read/write); without it the result is only kept locally in outbox\\done.

  Buffer parts (any mode; needs the Buffer API key file, see SECRETS): each "buffer" entry is scheduled through
  Buffer's API for the job's slot (or shared now if the slot is about to pass): the clip goes to Buffer from its
  media_url, then createPost. Results: "buffer" list in the result, and state/published/<id>.buffer.json on GitHub.

  YouTube parts (any mode, since 11 Dec 2026; YouTube no longer locks API uploads from unaudited projects to
  private): each "youtube" entry is uploaded as a public Short straight from this PC with yt_upload.py (must sit next
  to this script; one-time sign-in per channel: python yt_upload.py --auth <channel>). Results: "youtube" list in the
  result, and state/published/<id>.youtube.json on GitHub. An upload that comes back not public is reported as
  ok true with a "warning" (the video exists, so no fallback should post it again).

  Mode "github" (no ig_tokens.json): the job is committed to the outbox branch (media_url, or the local mp4 in
  the same commit) and the publish-ig workflow publishes it, as the Instagram API pusher task did. Needs gh_token.txt.

FILES (UPLOADER HOME = env CLIPPER_HOME or C:\\Users\\clipper\\Clipper\\uploader)
  outbox\\<id>.json        jobs waiting           outbox\\working\\   being published (never retried, no double posts)
  outbox\\done\\<id>.json   the job + its result    uploader.log      log (no tokens)    status.json  last run summary
SECRETS (env CLIPPER_SECRETS or C:\\Users\\clipper\\clipper-secrets)
  ig_tokens.json  {"<instagram username>": "<token>"}     same JSON as the IG_TOKENS repo secret
  fb_page_tokens.json  {"<instagram username>": "<token>"}  same JSON as FB_PAGE_TOKENS (optional)
  gh_token.txt   GitHub fine-grained token
  buffer_api_key.txt (or any *buffer*.txt)  Buffer personal API key (Buffer → Settings → API)
  yt_client_secret.json + yt_oauth_<channel>.json   YouTube (see yt_upload.py)

USAGE
  python pc_uploader.py              one run (what Task Scheduler calls)
  python pc_uploader.py --dry-run    show mode, tokens found and which jobs are due; changes nothing
  python pc_uploader.py --check      test each Instagram / Facebook / Buffer / YouTube token (no posting)
Never prints or logs a token.
"""
import base64
import hashlib
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

HOME = os.environ.get("CLIPPER_HOME") or r"C:\Users\clipper\Clipper\uploader"
SECRETS = os.environ.get("CLIPPER_SECRETS") or r"C:\Users\clipper\clipper-secrets"
REPO = os.environ.get("CLIPPER_REPO") or "rotteyjeroen-ship-it/clipper-pipeline"

FB_V = os.environ.get("FB_API_VERSION", "v27.0")
IG_V = os.environ.get("IG_API_VERSION", "v26.0")
GRAPH = os.environ.get("PCU_GRAPH", "https://graph.facebook.com")
IGGRAPH = os.environ.get("PCU_IGGRAPH", "https://graph.instagram.com")
RUPLOAD = os.environ.get("PCU_RUPLOAD", "https://rupload.facebook.com")
GH_API = os.environ.get("PCU_GH_API", "https://api.github.com")
BUFFER_API = os.environ.get("PCU_BUFFER_API", "https://api.buffer.com")
BUFFER_UPLOADS = os.environ.get("PCU_BUFFER_UPLOADS", "https://uploads.buffer.com")
BUFFER_ORG = os.environ.get("BUFFER_ORG_ID", "6afef8e4668f7d3c7badb0ee")
POLL_S = float(os.environ.get("PCU_POLL_SECONDS", "10"))

EARLY = timedelta(minutes=2)     # publish this long before the slot at the earliest
LATE = timedelta(hours=3)        # later than this past the slot: expired, leave it to the fallback
STALE_WORKING = timedelta(minutes=30)
LOCK_MAX_AGE = 50 * 60           # seconds; an older lock is from a crashed run

OUTBOX = os.path.join(HOME, "outbox")
WORKING = os.path.join(OUTBOX, "working")
DONE = os.path.join(OUTBOX, "done")
TMP = os.path.join(HOME, "tmp")
LOG = os.path.join(HOME, "uploader.log")
STATUS = os.path.join(HOME, "status.json")
LOCK = os.path.join(HOME, "uploader.lock")

_SECRETS_SEEN = []  # every token we loaded, so error texts can be scrubbed

# Instagram pause (17 Dec 2026, both IG accounts flagged non-original): accounts listed here get no Instagram
# or Buffer-Instagram part; YouTube, the Facebook Page reel and other Buffer parts still go out. Two sources, merged:
#   <UPLOADER HOME>\pause_instagram.txt   one username per line ("*" = all), lines starting with # ignored
#   config/pause.json on the repo's main branch  {"instagram": ["<username>", ...]}  (so it can be set remotely)
PAUSE_FILE = os.path.join(HOME, "pause_instagram.txt")
PAUSE_URL = os.environ.get("PCU_PAUSE_URL",
                           f"https://raw.githubusercontent.com/{REPO}/main/config/pause.json")


# ---------------------------------------------------------------- small helpers

def now_utc():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def scrub(text):
    text = str(text)
    for s in _SECRETS_SEEN:
        if s:
            text = text.replace(s, "***")
    return re.sub(r"(access_token=)[^&\s\"']+", r"\1***", text)


def log(msg):
    line = f"{datetime.now().strftime('%Y-%m-%d %H:%M:%S')} {scrub(msg)}"
    print(line, flush=True)
    try:
        if os.path.exists(LOG) and os.path.getsize(LOG) > 1_000_000:
            os.replace(LOG, LOG + ".1")
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def safe_name(job_id):
    return re.sub(r'[<>:"/\\|?*\s]', "_", job_id)[:150]


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8-sig") as f:
            return json.load(f)
    except FileNotFoundError:
        return default


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)


def load_secret_json(name):
    d = read_json(os.path.join(SECRETS, name), None)
    if d:
        _SECRETS_SEEN.extend(v for v in d.values() if isinstance(v, str))
    return d


def load_gh_token():
    p = os.path.join(SECRETS, "gh_token.txt")
    try:
        t = open(p, encoding="utf-8-sig").read().strip()
    except FileNotFoundError:
        return None
    _SECRETS_SEEN.append(t)
    return t or None


def load_buffer_key():
    names = ["buffer_api_key.txt", "buffer_key.txt", "buffer_token.txt", "buffer.txt"]
    try:
        names += sorted(n for n in os.listdir(SECRETS) if "buffer" in n.lower() and n.lower().endswith(".txt"))
    except OSError:
        pass
    for n in names:
        try:
            k = open(os.path.join(SECRETS, n), encoding="utf-8-sig").read().strip()
        except OSError:
            continue
        if k:
            _SECRETS_SEEN.append(k)
            return k
    return None


def parse_slot(slot):
    if not slot or str(slot).strip().lower() == "now":
        return None
    s = str(slot).strip().replace("Z", "+00:00")
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:  # no offset given: treat as Brussels local time of this PC
        dt = dt.astimezone()
    return dt


class ApiError(RuntimeError):
    def __init__(self, where, code, body):
        self.code = code
        super().__init__(f"{where}: HTTP {code} {scrub(body)[:400]}")


def http(method, url, params=None, data=None, headers=None, timeout=180, where=None):
    """JSON in, JSON out. params go in the query string for GET and as a form body for POST (unless data is set)."""
    h = {"User-Agent": "clipper-pc-uploader"}
    h.update(headers or {})
    body = None
    if params and (method == "GET" or data is not None):
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    elif params:
        body = urllib.parse.urlencode(params).encode()
        h.setdefault("Content-Type", "application/x-www-form-urlencoded")
    if data is not None:
        body = data
    if method == "POST" and body is None:
        body = b""
    where = where or f"{method} {urllib.parse.urlsplit(url).path.rsplit('/', 1)[-1]}"
    req = urllib.request.Request(url, data=body, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as e:
        raise ApiError(where, e.code, e.read().decode("utf-8", "replace")) from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"{where}: network error {scrub(e.reason)}") from None


# ---------------------------------------------------------------- Instagram

def ig_base(token):
    return (f"{GRAPH}/{FB_V}", "unified") if token.startswith("EAA") else (f"{IGGRAPH}/{IG_V}", "instagram")


def ig_resolve(token, username):
    """Same logic as scripts/ig_api.py: IGAA tokens -> graph.instagram.com /me; EAA (Unified login) tokens ->
    graph.facebook.com /me/assigned_instagram_accounts. Returns (base, ig_user_id, kind)."""
    base, kind = ig_base(token)
    if kind == "instagram":
        me = http("GET", f"{base}/me", {"fields": "user_id,username", "access_token": token}, where="GET me")
        return base, me["user_id"], kind
    accs = http("GET", f"{base}/me/assigned_instagram_accounts", {"fields": "id,username", "access_token": token},
                where="GET assigned_instagram_accounts").get("data", [])
    if not accs:
        raise RuntimeError("token has no Instagram account assigned (reconnect it in the Unified login setup)")
    for a in accs:
        if (a.get("username") or "").lower() == username.lower():
            return base, a["id"], kind
    if len(accs) > 1:
        raise RuntimeError(f"token has several Instagram accounts, none named {username}")
    ig_id = accs[0]["id"]
    real = http("GET", f"{base}/{ig_id}", {"fields": "username", "access_token": token},
                where="GET ig user").get("username") or ""
    if real.lower() != username.lower():
        raise RuntimeError(f"this token is linked to @{real}, not @{username}")
    return base, ig_id, kind


def ig_publish(job, video_path, media_url, token):
    account = job["account"]
    base, ig_id, kind = ig_resolve(token, account)
    params = {"media_type": "REELS", "caption": job.get("caption", ""),
              "share_to_feed": "true" if job.get("share_to_feed", True) else "false", "access_token": token}
    container, how = None, None
    if kind == "unified" and video_path:
        try:
            r = http("POST", f"{base}/{ig_id}/media", dict(params, upload_type="resumable"), where="POST media (resumable)")
            cid = r["id"]
            size = os.path.getsize(video_path)
            with open(video_path, "rb") as f:
                up = http("POST", f"{RUPLOAD}/ig-api-upload/{FB_V}/{cid}", data=f.read(), timeout=900,
                          headers={"Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
                                   "Content-Type": "application/octet-stream"}, where="rupload ig")
            if up.get("success") is False:
                raise RuntimeError(f"upload not accepted: {json.dumps(up)[:200]}")
            container, how = cid, "upload"
        except Exception as e:  # noqa: BLE001  try the hosted URL before giving up
            if not media_url:
                raise
            log(f"  instagram local upload failed ({e}); trying media_url")
    if not container:
        if not media_url:
            raise RuntimeError("no media_url, and a local upload needs an EAA (Unified login) token")
        container = http("POST", f"{base}/{ig_id}/media", dict(params, video_url=media_url), where="POST media")["id"]
        how = "url"
    status = "IN_PROGRESS"
    for _ in range(int(600 / POLL_S) + 1):
        time.sleep(POLL_S)
        st = http("GET", f"{base}/{container}", {"fields": "status_code,status", "access_token": token},
                  where="GET container")
        status = st.get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {status}: {st.get('status')}")
    else:
        raise RuntimeError(f"container still {status} after 10 min")
    media = http("POST", f"{base}/{ig_id}/media_publish", {"creation_id": container, "access_token": token},
                 where="POST media_publish")["id"]
    link = http("GET", f"{base}/{media}", {"fields": "permalink", "access_token": token},
                where="GET permalink").get("permalink")
    return {"media_id": media, "permalink": link, "ig_method": how}


# ---------------------------------------------------------------- Facebook Page reels

def fb_page(token):
    """A Page token, or a user / system-user token with the Page as asset (Page token via /me/accounts)."""
    g = f"{GRAPH}/{FB_V}"
    try:
        pages = http("GET", f"{g}/me/accounts", {"fields": "id,name,access_token", "access_token": token},
                     where="GET me/accounts").get("data", [])
    except ApiError:
        pages = []
    if not pages:
        me = http("GET", f"{g}/me", {"fields": "id,name", "access_token": token}, where="GET me")
        return token, me
    want = (os.environ.get("FB_PAGE_NAME") or "Daily Stream Dose").lower()
    match = [p for p in pages if (p.get("name") or "").lower() == want] or (pages if len(pages) == 1 else [])
    if not match:
        raise RuntimeError(f"token sees several Pages, none named {want}")
    p = match[0]
    if not p.get("access_token"):
        raise RuntimeError(f"no Page access token for {p.get('name')}")
    _SECRETS_SEEN.append(p["access_token"])
    return p["access_token"], {"id": p["id"], "name": p.get("name")}


def fb_publish(job, video_path, media_url, token):
    g = f"{GRAPH}/{FB_V}"
    token, page = fb_page(token)
    pid = page["id"]
    vid = http("POST", f"{g}/{pid}/video_reels", {"upload_phase": "start", "access_token": token},
               where="POST video_reels start")["video_id"]
    h = {"Authorization": f"OAuth {token}"}
    if video_path:
        size = os.path.getsize(video_path)
        with open(video_path, "rb") as f:
            up = http("POST", f"{RUPLOAD}/video-upload/{FB_V}/{vid}", data=f.read(), timeout=900,
                      headers=dict(h, offset="0", file_size=str(size)), where="rupload fb")
    elif media_url:
        up = http("POST", f"{RUPLOAD}/video-upload/{FB_V}/{vid}", headers=dict(h, file_url=media_url), where="rupload fb")
    else:
        raise RuntimeError("no video")
    if not up.get("success"):
        raise RuntimeError(f"upload not accepted: {json.dumps(up)[:200]}")
    fin = http("POST", f"{g}/{pid}/video_reels",
               {"video_id": vid, "upload_phase": "finish", "video_state": "PUBLISHED",
                "description": job.get("caption", ""), "access_token": token}, where="POST video_reels finish")
    if not fin.get("success"):
        raise RuntimeError(f"finish not accepted: {json.dumps(fin)[:200]}")
    st = {}
    for _ in range(int(600 / POLL_S) + 1):
        time.sleep(POLL_S)
        st = http("GET", f"{g}/{vid}", {"fields": "status,permalink_url", "access_token": token}, where="GET fb video")
        s = st.get("status", {})
        if s.get("video_status") == "error" or (s.get("processing_phase") or {}).get("status") == "error":
            raise RuntimeError(f"processing error: {json.dumps(s)[:300]}")
        if (s.get("publishing_phase") or {}).get("status") == "complete" or s.get("video_status") == "ready":
            break
    link = st.get("permalink_url") or ""
    if link.startswith("/"):
        link = "https://www.facebook.com" + link
    return {"fb_video_id": vid, "fb_permalink": link or None, "fb_page": page.get("name")}


# ---------------------------------------------------------------- Buffer (personal API key, GraphQL)

def buffer_gql(query, variables, key, where="buffer graphql"):
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    r = http("POST", BUFFER_API, data=json.dumps({"query": query, "variables": variables}).encode(),
             headers=h, where=where)
    if r.get("errors"):
        raise RuntimeError(f"{where}: {json.dumps(r['errors'])[:300]}")
    return r.get("data") or {}


def buffer_asset(url, name, key):
    """Buffer fetches the video from its public URL; returns the asset id once it is ready."""
    h = {"Authorization": f"Bearer {key}", "Content-Type": "application/json", "Prefer": "wait=60"}
    a = http("POST", f"{BUFFER_UPLOADS}/uploads/url", timeout=120, headers=h, where="buffer upload",
             data=json.dumps({"url": url, "metadata": {"name": name, "organizationId": BUFFER_ORG}}).encode())
    aid, status = a.get("id"), a.get("status")
    if not aid:
        raise RuntimeError(f"buffer upload: no asset id ({json.dumps(a)[:200]})")
    wait = 5
    deadline = time.time() + 600
    while status != "ready":
        if status == "failed":
            raise RuntimeError("buffer could not process the video (asset failed)")
        if time.time() > deadline:
            raise RuntimeError(f"buffer asset still {status} after 10 min")
        time.sleep(min(wait, 60) * POLL_S / 10)
        wait *= 2
        d = buffer_gql("query A($input: AssetsInput!) { assets(input: $input) { edges { node { id status } } } }",
                       {"input": {"organizationId": BUFFER_ORG, "ids": [aid]}}, key, where="buffer asset status")
        edges = ((d.get("assets") or {}).get("edges")) or []
        status = edges[0]["node"].get("status") if edges else status
    return aid


CREATE_POST = """mutation P($input: CreatePostInput!) { createPost(input: $input) {
  __typename ... on PostActionSuccess { post { id status dueAt } } ... on MutationError { message } } }"""


def buffer_post(job, entry, key, slot):
    service = entry.get("service")
    if service not in ("youtube", "instagram"):
        raise RuntimeError(f"unsupported Buffer service {service!r}")
    media_url = entry.get("media_url") or job.get("media_url")
    if not media_url:
        raise RuntimeError("no media_url for the Buffer post")
    aid = buffer_asset(media_url, safe_name(job["id"]) + f"_{service}.mp4", key)
    inp = {"channelId": entry["channel_id"], "schedulingType": "automatic",
           "text": entry.get("text") if entry.get("text") is not None else job.get("caption", ""),
           "assets": [{"video": {"id": aid}}]}
    if slot is not None and slot > now_utc() + timedelta(seconds=90):
        inp.update(mode="customScheduled", dueAt=slot.isoformat(timespec="seconds"))
    else:
        inp["mode"] = "shareNow"
    if service == "youtube":
        title = (entry.get("title") or job.get("caption", "").split("\n")[0])[:100]
        inp["metadata"] = {"youtube": {"type": "short", "title": title, "categoryId": str(entry.get("category_id") or "20"),
                                       "privacy": "public", "madeForKids": False, "notifySubscribers": True}}
    else:
        ig = {"type": "reel", "shouldShareToFeed": True}
        if entry.get("first_comment"):
            ig["firstComment"] = entry["first_comment"]
        inp["metadata"] = {"instagram": ig}
    d = buffer_gql(CREATE_POST, {"input": inp}, key, where="buffer createPost")
    r = d.get("createPost") or {}
    if not r.get("post"):
        raise RuntimeError(f"buffer refused the post ({r.get('__typename')}): {r.get('message')}")
    return {"post_id": r["post"]["id"], "status": r["post"].get("status"), "due_at": r["post"].get("dueAt"),
            "mode": inp["mode"]}


STORY_OK = set()  # accounts whose "format": "story" jobs may post on Instagram despite the pause (batch 14 P5)


def paused_instagram():
    names = set()
    try:
        with open(PAUSE_FILE, encoding="utf-8") as f:
            names |= {ln.strip() for ln in f if ln.strip() and not ln.strip().startswith("#")}
    except OSError:
        pass
    try:
        req = urllib.request.Request(PAUSE_URL, headers={"Cache-Control": "no-cache"})
        with urllib.request.urlopen(req, timeout=20) as r:
            cfg = json.loads(r.read().decode())
            names |= set(cfg.get("instagram") or [])
            STORY_OK.clear(); STORY_OK.update(cfg.get("instagram_story_ok") or [])
    except Exception as e:  # noqa: BLE001  (repo unreachable: only the local file counts)
        log(f"pause.json not read ({scrub(e)[:120]})")
    return names


def apply_pause(job, paused):
    """Strip the Instagram and Buffer-Instagram parts of a job for a paused account."""
    if not paused or not ("*" in paused or job.get("account") in paused):
        return False
    if job.get("format") == "story" and job.get("account") in STORY_OK:
        log(f"{job.get('id')}: story cut for {job.get('account')}: allowed on Instagram despite the pause")
        return False
    job["instagram"] = False
    job["buffer"] = [b for b in job.get("buffer") or [] if b.get("service") != "instagram"]
    job["_instagram_paused"] = True
    return True


def publish_buffer(job, key, slot):
    out = []
    for entry in job.get("buffer") or []:
        item = {"channel_id": entry.get("channel_id"), "service": entry.get("service")}
        try:
            if not key:
                raise RuntimeError("no Buffer API key file in the secrets folder")
            item.update(buffer_post(job, entry, key, slot), ok=True)
            log(f"  buffer {item['service']} ok: post {item['post_id']} ({item['mode']})")
        except Exception as e:  # noqa: BLE001
            item.update(ok=False, error=scrub(e)[:400])
            log(f"  buffer {item.get('service')} FAILED: {item['error']}")
        out.append(item)
    return out


# ---------------------------------------------------------------- YouTube (yt_upload.py next to this script)

def yt_module():
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import yt_upload  # noqa: PLC0415
    yt_upload.SECRETS = SECRETS
    return yt_upload


def yt_channels():
    try:
        return sorted(n[len("yt_oauth_"):-5] for n in os.listdir(SECRETS)
                      if n.startswith("yt_oauth_") and n.endswith(".json"))
    except OSError:
        return []


def publish_youtube(job):
    out = []
    local = None
    for entry in job.get("youtube") or []:
        item = {"channel": entry.get("channel")}
        try:
            ytu = yt_module()
            if not item["channel"] or not entry.get("title"):
                raise RuntimeError("youtube entry needs channel and title")
            if item["channel"] not in yt_channels():
                raise RuntimeError(f"channel {item['channel']} not signed in on this PC "
                                   f"(run: python yt_upload.py --auth {item['channel']})")
            url = entry.get("media_url") or job.get("media_url")
            if entry.get("media_url") and entry["media_url"] != job.get("media_url"):
                path = get_video({"id": f"{job['id']}-yt-{item['channel']}", "media_url": url})
            else:
                local = local or get_video(job)
                path = local
            if not path:
                raise RuntimeError("could not get the clip on this PC (no video_file, media_url download failed)")
            r = ytu.upload(item["channel"], path, entry["title"],
                           entry.get("description", job.get("caption", "")), entry.get("category_id", "20"), "public")
            item.update(r, ok=True)
            if entry.get("long"):           # weekly long-form video (batch 15): not a Short
                item["url"] = r.get("watch_url") or item.get("url")
            if entry.get("thumbnail_file") or entry.get("thumbnail_url"):  # custom thumbnail; never fails the upload
                try:
                    tp = entry.get("thumbnail_file")
                    if not tp:
                        tp = os.path.join(TMP, f"{job['id']}-thumb.jpg")
                        with urllib.request.urlopen(entry["thumbnail_url"], timeout=120) as resp, open(tp, "wb") as fh:
                            fh.write(resp.read())
                    ytu.set_thumbnail(item["channel"], r["video_id"], tp)
                    item["thumbnail"] = "set"
                    if not entry.get("thumbnail_file"):
                        os.remove(tp)
                except Exception as e:  # noqa: BLE001
                    item["thumbnail"] = f"FAILED: {scrub(e)[:200]} (channel phone-verified? youtube.com/verify)"
                    log(f"  youtube {item['channel']} thumbnail failed: {item['thumbnail']}")
            if r.get("privacy") != "public":
                item["warning"] = f"uploaded but YouTube set it to {r.get('privacy')}; check the channel's upload defaults"
            log(f"  youtube {item['channel']} ok: {item['url']} ({r.get('privacy')})")
            if path != local and path and path.startswith(TMP):
                os.remove(path)
        except Exception as e:  # noqa: BLE001
            item.update(ok=False, error=scrub(e)[:400])
            log(f"  youtube {item.get('channel')} FAILED: {item['error']}")
        out.append(item)
    if job.get("video_parts") and out and all(i.get("ok") for i in out):  # posted: the parts are no longer needed
        root = os.path.normcase(os.path.join(os.path.dirname(os.path.abspath(HOME)), "story", "weekly")) + os.sep
        for part in job["video_parts"]:
            ap = os.path.normcase(os.path.abspath(part))
            if ap.startswith(root) and re.search(r"\.part\d+$", ap):
                try:
                    os.remove(part)
                except OSError:
                    pass
    if local and local.startswith(TMP):
        try:
            os.remove(local)
        except OSError:
            pass
    return out


# ---------------------------------------------------------------- GitHub (results + github mode)

def gh(method, path, token, payload=None, where=None):
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        h["Authorization"] = f"Bearer {token}"
    data = json.dumps(payload).encode() if payload is not None else None
    if data is not None:
        h["Content-Type"] = "application/json"
    url = f"{GH_API}/repos/{REPO}" + (f"/{path}" if path else "")  # no trailing slash: GitHub rejects it
    return http(method, url, data=data, headers=h, timeout=300,
                where=where or f"github {method} {path.split('?')[0]}")


def gh_exists(path, token, branch="main"):
    """True / False, or None when GitHub can't be asked."""
    try:
        gh("GET", f"contents/{urllib.parse.quote(path)}?ref={branch}", token)
        return True
    except ApiError as e:
        if e.code == 404:
            return False
        log(f"  github check failed: {e}")
        return None
    except RuntimeError as e:
        log(f"  github check failed: {e}")
        return None


def gh_commit(branch, files, message, token):
    """One commit with all files ({repo path: bytes}) on branch, via the Git Data API. Retries if the branch moved."""
    last = None
    for _ in range(4):
        try:
            head = gh("GET", f"git/ref/heads/{branch}", token)["object"]["sha"]
            base_tree = gh("GET", f"git/commits/{head}", token)["tree"]["sha"]
            tree = []
            for path, content in files.items():
                blob = gh("POST", "git/blobs", token,
                          {"content": base64.b64encode(content).decode(), "encoding": "base64"})["sha"]
                tree.append({"path": path, "mode": "100644", "type": "blob", "sha": blob})
            new_tree = gh("POST", "git/trees", token, {"base_tree": base_tree, "tree": tree})["sha"]
            commit = gh("POST", "git/commits", token, {"message": message, "tree": new_tree, "parents": [head]})["sha"]
            gh("PATCH", f"git/refs/heads/{branch}", token, {"sha": commit, "force": False})
            return commit
        except ApiError as e:
            last = e
            if e.code not in (409, 422):  # 422 "not a fast forward": someone pushed meanwhile
                raise
            time.sleep(5)
    raise last


# ---------------------------------------------------------------- jobs

def join_parts(job):
    """Join job["video_parts"] (list order) into one mp4 in tmp. None if a part is missing or the checksum is wrong."""
    os.makedirs(TMP, exist_ok=True)
    dest = os.path.join(TMP, safe_name(job["id"]) + ".mp4")
    try:
        want = str(job.get("video_sha256") or "").lower()
        if not want:
            raise RuntimeError("video_sha256 is missing in the job")
        h = hashlib.sha256()
        with open(dest, "wb") as out:
            for part in job["video_parts"]:
                with open(part, "rb") as f:
                    while chunk := f.read(1 << 20):
                        h.update(chunk)
                        out.write(chunk)
        if h.hexdigest() != want:
            raise RuntimeError("checksum of the joined video is wrong")
        log(f"  joined {len(job['video_parts'])} parts ({os.path.getsize(dest)} bytes, checksum ok)")
        return dest
    except Exception as e:  # noqa: BLE001
        log(f"  video_parts FAILED: {scrub(e)}")
        try:
            os.remove(dest)
        except OSError:
            pass
        return None


def get_video(job):
    """Local mp4 for a direct upload: the job's video_file, else media_url downloaded to tmp. None if neither works."""
    if job.get("video_parts"):
        return join_parts(job)
    vf = job.get("video_file")
    if vf and os.path.isfile(vf):
        return vf
    if vf:
        log(f"  video_file not found: {vf}")
    url = job.get("media_url")
    if not url:
        return None
    os.makedirs(TMP, exist_ok=True)
    dest = os.path.join(TMP, safe_name(job["id"]) + ".mp4")
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "clipper-pc-uploader"})
        with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
            shutil.copyfileobj(r, f)
        with open(dest, "rb") as f:
            head = f.read(12)
        if os.path.getsize(dest) < 50_000 or head[4:8] != b"ftyp":
            raise RuntimeError(f"not an mp4 ({os.path.getsize(dest)} bytes)")
        return dest
    except Exception as e:  # noqa: BLE001
        log(f"  media_url download failed ({scrub(e)}); Meta will fetch the URL itself")
        return None


def result_base(job):
    return {"id": job["id"], "account": job.get("account"), "trial": False, "at": iso(now_utc()), "via": "pc_uploader"}


def publish_direct(job, ig_tokens, fb_tokens):
    res = result_base(job)
    video = get_video(job)
    media_url = job.get("media_url")
    try:
        token = ig_tokens.get(job["account"])
        if not token:
            raise RuntimeError(f"no token for {job['account']} in ig_tokens.json")
        res.update(ig_publish(job, video, media_url, token), ok=True)
        log(f"  instagram ok ({res.get('ig_method')}): {res.get('permalink')}")
    except Exception as e:  # noqa: BLE001
        res.update(ok=False, error=scrub(e)[:500])
        log(f"  instagram FAILED: {res['error']}")
    return finish_meta(job, res, video, media_url, fb_tokens)


def finish_meta(job, res, video, media_url, fb_tokens):
    if job.get("facebook"):
        try:
            token = (fb_tokens or {}).get(job["account"])
            if not token:
                raise RuntimeError(f"no Facebook Page token for {job['account']} in fb_page_tokens.json")
            res.update(fb_publish(job, video, media_url, token), fb_ok=True)
            log(f"  facebook ok: {res.get('fb_permalink')}")
        except Exception as e:  # noqa: BLE001
            res.update(fb_ok=False, fb_error=scrub(e)[:500])
            log(f"  facebook FAILED: {res['fb_error']}")
    if video and video.startswith(TMP):
        try:
            os.remove(video)
        except OSError:
            pass
    return res


def publish_via_github(job, gh_token):
    """Hand the job to the publish-ig workflow (outbox branch), like the old cloud pusher did."""
    res = result_base(job)
    out = {"id": job["id"], "account": job["account"], "caption": job.get("caption", ""), "trial": False,
           "share_to_feed": job.get("share_to_feed", True), "facebook": bool(job.get("facebook"))}
    files = {}
    vf = job.get("video_file")
    if vf and os.path.isfile(vf):
        files[f"outbox/{job['id']}.mp4"] = open(vf, "rb").read()
    elif job.get("media_url"):
        out["media_url"] = job["media_url"]
    else:
        raise RuntimeError("job has neither a video_file on this PC nor a media_url")
    files[f"outbox/{job['id']}.json"] = json.dumps(out, ensure_ascii=False, indent=1).encode()
    sha = gh_commit("outbox", files, f"outbox: {job['id']} (pc_uploader)", gh_token)
    res.update(handed_to="publish-ig", outbox_commit=sha)
    log(f"  pushed to the outbox branch ({sha[:7]}); publish-ig writes state/published/{job['id']}.json")
    return res


def finish(job, res, src):
    """Job + result into done/, the working copy removed."""
    write_json(os.path.join(DONE, safe_name(job["id"]) + ".json"), {"job": job, "result": res})
    try:
        os.remove(src)
    except OSError:
        pass


def save_result_on_github(job, res, gh_token, suffix=""):
    if not gh_token:
        log("  no gh_token.txt: result kept only in outbox\\done (the Chrome poster won't see it on GitHub)")
        return
    path = f"state/published/{job['id']}{suffix}.json"
    try:
        if gh_exists(path, gh_token):
            path = f"state/published/{job['id']}{suffix}-pc.json"
            log(f"  {job['id']}.json already on GitHub; writing {path} instead")
        gh_commit("main", {path: (json.dumps(res, ensure_ascii=False) + "\n").encode()},
                  f"pc-uploader: {job['id']}", gh_token)
        log(f"  result saved on GitHub: {path}")
    except Exception as e:  # noqa: BLE001
        log(f"  could not save the result on GitHub: {e}")


def recover_stale():
    """A job left in working/ by a crashed run is NOT retried (it may already be live): it is closed as failed."""
    for name in sorted(os.listdir(WORKING)):
        if not name.endswith(".json"):
            continue
        p = os.path.join(WORKING, name)
        job = read_json(p, {}) or {}
        claimed = job.get("_claimed_at")
        if claimed and now_utc() - parse_slot(claimed) < STALE_WORKING:
            continue
        job.setdefault("id", name[:-5])
        res = dict(result_base(job), ok=False,
                   error="interrupted while publishing (not retried to avoid a double post); check the account")
        log(f"{job['id']}: found unfinished in working/, closed as failed")
        finish(job, res, p)


def run(dry=False):
    for d in (OUTBOX, WORKING, DONE):
        os.makedirs(d, exist_ok=True)
    ig_tokens = load_secret_json("ig_tokens.json")
    fb_tokens = load_secret_json("fb_page_tokens.json")
    gh_token = load_gh_token()
    mode = "direct" if ig_tokens else ("github" if gh_token else "none")
    status = {"last_run": iso(now_utc()), "mode": mode, "handled": []}

    jobs = []
    for name in sorted(os.listdir(OUTBOX)):
        if not name.endswith(".json"):
            continue
        p = os.path.join(OUTBOX, name)
        try:
            job = read_json(p)
            job["id"] = str(job.get("id") or name[:-5])
            slot = parse_slot(job.get("slot"))
        except Exception as e:  # noqa: BLE001
            log(f"{name}: unreadable job ({e}); moved to done")
            if not dry:
                finish({"id": name[:-5]}, dict(result_base({"id": name[:-5]}), ok=False, error=f"bad job file: {e}"), p)
            continue
        jobs.append((slot, job, p))
    jobs.sort(key=lambda t: t[0] or datetime.min.replace(tzinfo=timezone.utc))

    if dry:
        print(f"mode: {mode}; tokens: instagram {sorted((ig_tokens or {}).keys())}, "
              f"facebook {sorted((fb_tokens or {}).keys())}, github {'yes' if gh_token else 'no'}, "
              f"buffer {'yes' if load_buffer_key() else 'no'}, youtube {yt_channels()}")
        for slot, job, _ in jobs:
            due = slot is None or now_utc() >= slot - EARLY
            late = slot is not None and now_utc() > slot + LATE
            print(f"  {job['id']}  {job.get('account')}  slot {job.get('slot')}  "
                  f"{'EXPIRED' if late else 'due now' if due else 'waiting'}")
        return

    recover_stale()
    buffer_key = load_buffer_key()
    paused = paused_instagram()
    if paused:
        log(f"instagram paused for: {', '.join(sorted(paused))}")
    for slot, job, p in jobs:
        n = now_utc()
        if slot is not None and n < slot - EARLY:
            continue
        work = os.path.join(WORKING, os.path.basename(p))
        try:
            os.replace(p, work)  # claim it: a second run (or a crash) never posts it twice
        except OSError:
            continue
        job["_claimed_at"] = iso(n)
        if apply_pause(job, paused):
            log(f"{job['id']}: instagram paused for {job.get('account')}: only YouTube / other Buffer parts are posted")
        write_json(work, job)
        wants_ig = job.get("instagram", True) is not False
        has_buffer = bool(job.get("buffer"))
        has_yt = bool(job.get("youtube"))
        log(f"{job['id']}: {job.get('account')}, slot {job.get('slot')}, mode {mode}"
            f"{'' if wants_ig else ', no instagram'}{', buffer' if has_buffer else ''}{', youtube' if has_yt else ''}")
        marker = f"state/published/{job['id']}{'.json' if wants_ig else '.buffer.json' if has_buffer else '.youtube.json'}"
        if slot is not None and n > slot + LATE:
            res = dict(result_base(job), ok=False, error=f"expired: more than {LATE} past the slot, not posted")
            if has_buffer:
                res["buffer"] = [{"channel_id": e.get("channel_id"), "service": e.get("service"), "ok": False,
                                  "error": "expired, not posted"} for e in job["buffer"]]
            if has_yt:
                res["youtube"] = [{"channel": e.get("channel"), "ok": False, "error": "expired, not posted"}
                                  for e in job["youtube"]]
            log("  expired, not posted")
        elif gh_token and gh_exists(marker, gh_token):
            res = dict(result_base(job), ok=None, note=f"already published ({marker} exists); skipped")
            log("  already has a result on GitHub; skipped")
            finish(job, res, work)
            status["handled"].append({"id": job["id"], "ok": None, "note": "skipped"})
            continue
        else:
            if not wants_ig:
                res = dict(result_base(job), ok=None,
                           note=("instagram paused (pause_instagram.txt / config/pause.json): not posted, "
                                 "no fallback") if job.get("_instagram_paused") else "no instagram part in this job")
                if job.get("facebook") and fb_tokens:
                    res = finish_meta(job, res, get_video(job), job.get("media_url"), fb_tokens)
            elif mode == "direct":
                res = publish_direct(job, ig_tokens, fb_tokens)
            elif mode == "github":
                try:
                    res = publish_via_github(job, gh_token)
                except Exception as e:  # noqa: BLE001
                    res = dict(result_base(job), ok=False, error=f"github hand-off failed: {scrub(e)[:400]}")
                    log(f"  FAILED: {res['error']}")
            else:
                res = dict(result_base(job), ok=False,
                           error="no ig_tokens.json and no gh_token.txt on the clipper PC: Instagram not posted")
                log(f"  FAILED: {res['error']}")
            if has_buffer:
                res["buffer"] = publish_buffer(job, buffer_key, slot)
            if has_yt:
                res["youtube"] = publish_youtube(job)
        if wants_ig and (mode == "direct" or res.get("ok") is False):
            save_result_on_github(job, res, gh_token)
        if has_buffer:
            save_result_on_github(job, dict(result_base(job), buffer=res.get("buffer")), gh_token, suffix=".buffer")
        if has_yt:
            save_result_on_github(job, dict(result_base(job), youtube=res.get("youtube")), gh_token, suffix=".youtube")
        finish(job, res, work)
        status["handled"].append({k: res.get(k) for k in ("id", "ok", "permalink", "error", "fb_ok", "handed_to")}
                                 | ({"buffer_ok": [b.get("ok") for b in res["buffer"]]} if res.get("buffer") else {})
                                 | ({"youtube_ok": [y.get("ok") for y in res["youtube"]]} if res.get("youtube") else {}))

    prev = read_json(STATUS, {}) or {}
    history = (status["handled"] + prev.get("recent", []))[:30]
    status["recent"] = history
    status["waiting"] = [j["id"] for _, j, p in jobs if os.path.exists(p)]
    write_json(STATUS, status)


def check_tokens():
    ig_tokens = load_secret_json("ig_tokens.json") or {}
    fb_tokens = load_secret_json("fb_page_tokens.json") or {}
    gh_token = load_gh_token()
    if not ig_tokens:
        print("ig_tokens.json: missing (uploader would use github mode)")
    for user, tok in ig_tokens.items():
        try:
            base, ig_id, kind = ig_resolve(tok, user)
            d = http("GET", f"{base}/{ig_id}/content_publishing_limit",
                     {"fields": "quota_usage,config", "access_token": tok})["data"][0]
            print(f"instagram {user}: OK ({kind} token, {d.get('quota_usage')}/"
                  f"{(d.get('config') or {}).get('quota_total')} posts used in 24 h, "
                  f"local upload {'yes' if kind == 'unified' else 'no, media_url only'})")
        except Exception as e:  # noqa: BLE001
            print(f"instagram {user}: NOT OK: {scrub(e)[:300]}")
    for user, tok in fb_tokens.items():
        try:
            _, page = fb_page(tok)
            print(f"facebook {user}: OK (Page {page.get('name')})")
        except Exception as e:  # noqa: BLE001
            print(f"facebook {user}: NOT OK: {scrub(e)[:300]}")
    bkey = load_buffer_key()
    if bkey:
        try:
            d = buffer_gql('query { channels(input: {organizationId: "%s"}) { id name service } }' % BUFFER_ORG,
                           {}, bkey, where="buffer channels")
            chans = ", ".join(f"{c['name']} {c['service']} {c['id']}" for c in d.get("channels") or [])
            print(f"buffer: OK ({chans})")
        except Exception as e:  # noqa: BLE001
            print(f"buffer: NOT OK: {scrub(e)[:300]}")
    else:
        print("buffer: no key file (Buffer parts of jobs would fail)")
    chans = yt_channels()
    if not chans:
        print("youtube: no yt_oauth_<channel>.json yet (run: python yt_upload.py --auth <channel>)")
    for ch in chans:
        try:
            yt_module().access_token(ch)
            print(f"youtube {ch}: OK (token refreshes; upload scope)")
        except Exception as e:  # noqa: BLE001
            print(f"youtube {ch}: NOT OK: {scrub(e)[:300]}")
    if gh_token:
        try:
            gh("GET", "", gh_token)
            print("github: OK")
        except Exception as e:  # noqa: BLE001
            print(f"github: NOT OK: {scrub(e)[:300]}")
    else:
        print("github: gh_token.txt missing (results stay local only)")


def main():
    os.makedirs(HOME, exist_ok=True)
    if "--check" in sys.argv:
        return check_tokens()
    if "--dry-run" in sys.argv:
        return run(dry=True)
    try:
        if time.time() - os.path.getmtime(LOCK) < LOCK_MAX_AGE:
            return  # another run is still busy (a long upload)
    except OSError:
        pass
    with open(LOCK, "w") as f:
        f.write(str(os.getpid()))
    try:
        run()
    except Exception as e:  # noqa: BLE001
        log(f"run crashed: {e!r}")
        raise
    finally:
        try:
            os.remove(LOCK)
        except OSError:
            pass


if __name__ == "__main__":
    main()
