#!/usr/bin/env python3
"""yt_upload.py: uploads a Short to one of Jeroen's own YouTube channels through the YouTube Data API v3.
Python standard library only. Part of Clipper Pipeline (https://rotteyjeroen-ship-it.github.io/clipper-pipeline/).

Scope used: https://www.googleapis.com/auth/youtube.upload (upload only; nothing is read or deleted).
Only the channel owner signs in; no other user's data is touched.

ONE-TIME SETUP PER CHANNEL (on the clipper PC, in a browser):
  1. Google Cloud console → the project that holds the YouTube Data API → APIs & Services → Credentials →
     Create credentials → OAuth client ID → Desktop app. Download the JSON as
     <SECRETS>\\yt_client_secret.json   (SECRETS = env CLIPPER_SECRETS or C:\\Users\\clipper\\clipper-secrets)
  2. python yt_upload.py --auth <name>      e.g. --auth dailystreamdosehq, --auth ViceCityClipsDE
     A browser opens; sign in and pick that channel. The refresh token is saved as <SECRETS>\\yt_oauth_<name>.json.

UPLOAD:
  python yt_upload.py --channel <name> --file clip.mp4 --title "..." [--description "..."] [--category 20]
                      [--privacy public|unlisted|private] [--publish-at 2026-12-11T18:00:00+01:00]
  --url https://...mp4 instead of --file downloads the clip first.
  Prints one JSON line: {"ok": true, "video_id": "...", "url": "https://youtube.com/shorts/<id>"} or {"ok": false, "error"}.

Note: since 2 Nov 2026 YouTube no longer locks uploads from unaudited API projects to private (revision history);
the audit request was closed by Google on 11 Dec 2026. Always pass privacy explicitly; the upload result shows the
privacy YouTube actually set. pc_uploader.py imports this file for the "youtube" parts of outbox jobs.
"""
import argparse
import http.server
import json
import os
import re
import secrets as pysecrets
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

SECRETS = os.environ.get("CLIPPER_SECRETS") or r"C:\Users\clipper\clipper-secrets"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
AUTH_URL = os.environ.get("YTU_AUTH_URL", "https://accounts.google.com/o/oauth2/v2/auth")
TOKEN_URL = os.environ.get("YTU_TOKEN_URL", "https://oauth2.googleapis.com/token")
TOKEN_RETRY_WAITS = (5, 15, 40)  # seconds between login tries when Google has a temporary error (27 Dec 2026)
UPLOAD_URL = os.environ.get("YTU_UPLOAD_URL", "https://www.googleapis.com/upload/youtube/v3/videos")


def client():
    d = json.load(open(os.path.join(SECRETS, "yt_client_secret.json"), encoding="utf-8-sig"))
    d = d.get("installed") or d.get("web") or d
    return d["client_id"], d["client_secret"]


def post_form(url, fields):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(fields).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"token endpoint: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}") from None


def authorize(name):
    """Installed-app OAuth with a loopback redirect; saves the refresh token for this channel."""
    cid, csecret = client()
    state = pysecrets.token_urlsafe(16)
    got = {}

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            if q.get("state") == state:
                got.update(q)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            msg = "Done, you can close this tab." if "code" in got else "Sign-in failed or was cancelled."
            self.wfile.write(f"<p>{msg}</p>".encode())

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    redirect = f"http://127.0.0.1:{srv.server_port}"
    url = AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent select_account", "state": state})
    threading.Thread(target=srv.handle_request, daemon=True).start()
    print("Opening the Google sign-in page. If no browser opens, visit:\n" + url)
    webbrowser.open(url)
    for _ in range(600):
        if got:
            break
        time.sleep(0.5)
    srv.server_close()
    if "code" not in got:
        sys.exit(f"no authorization code received ({got.get('error', 'timeout')})")
    tok = post_form(TOKEN_URL, {"client_id": cid, "client_secret": csecret, "code": got["code"],
                                "redirect_uri": redirect, "grant_type": "authorization_code"})
    if "refresh_token" not in tok:
        sys.exit("Google returned no refresh token; run --auth again (it asks for consent each time)")
    path = os.path.join(SECRETS, f"yt_oauth_{name}.json")
    json.dump({"refresh_token": tok["refresh_token"], "scope": tok.get("scope"), "saved": time.strftime("%Y-%m-%d")},
              open(path, "w"))
    print(f"Saved {path}. Uploads for '{name}' can run unattended now.")


def access_token(name):
    cid, csecret = client()
    rt = json.load(open(os.path.join(SECRETS, f"yt_oauth_{name}.json")))["refresh_token"]
    fields = {"client_id": cid, "client_secret": csecret, "refresh_token": rt, "grant_type": "refresh_token"}
    for wait in (*TOKEN_RETRY_WAITS, None):  # login only: nothing is uploaded yet, so a retry can't double-post
        try:
            return post_form(TOKEN_URL, fields)["access_token"]
        except (RuntimeError, OSError) as e:  # OSError: network trouble / timeout (URLError included)
            m = re.match(r"token endpoint: HTTP (\d+)", str(e))
            temporary = m is None or m.group(1) == "429" or m.group(1).startswith("5")
            if wait is None or not temporary:
                raise
            time.sleep(wait)


def upload(name, path, title, description="", category="20", privacy="public", publish_at=None):
    token = access_token(name)
    status = {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}
    if publish_at:  # scheduled publishing needs privacy private + publishAt
        status.update(privacyStatus="private", publishAt=publish_at)
    meta = {"snippet": {"title": title[:100], "description": description[:5000], "categoryId": str(category)},
            "status": status}
    size = os.path.getsize(path)
    req = urllib.request.Request(
        UPLOAD_URL + "?uploadType=resumable&part=snippet,status", data=json.dumps(meta).encode(), method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8",
                 "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            session = r.headers["Location"]
        with open(path, "rb") as f:
            put = urllib.request.Request(session, data=f.read(), method="PUT",
                                         headers={"Content-Type": "video/mp4", "Content-Length": str(size)})
        with urllib.request.urlopen(put, timeout=900) as r:
            video = json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"upload: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}") from None
    vid = video["id"]
    return {"video_id": vid, "url": f"https://youtube.com/shorts/{vid}", "watch_url": f"https://youtu.be/{vid}",
            "privacy": (video.get("status") or {}).get("privacyStatus")}


def set_thumbnail(name, video_id, jpg_path):
    """Custom thumbnail (long-form videos). Needs a phone-verified channel; raises on failure (caller decides)."""
    token = access_token(name)
    data = open(jpg_path, "rb").read()
    req = urllib.request.Request(
        "https://www.googleapis.com/upload/youtube/v3/thumbnails/set?videoId=" + video_id, data=data, method="POST",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "image/jpeg", "Content-Length": str(len(data))})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"thumbnail: HTTP {e.code} {e.read().decode('utf-8', 'replace')[:300]}") from None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--auth", metavar="NAME", help="one-time sign-in for a channel")
    ap.add_argument("--channel", metavar="NAME")
    ap.add_argument("--file")
    ap.add_argument("--url")
    ap.add_argument("--title")
    ap.add_argument("--description", default="")
    ap.add_argument("--category", default="20")
    ap.add_argument("--privacy", default="public", choices=["public", "unlisted", "private"])
    ap.add_argument("--publish-at")
    ap.add_argument("--thumbnail", help="JPG for a custom thumbnail (long-form; channel must be phone-verified)")
    a = ap.parse_args()
    if a.auth:
        return authorize(a.auth)
    if not (a.channel and a.title and (a.file or a.url)):
        ap.error("--channel, --title and --file or --url are needed")
    path, tmp = a.file, None
    try:
        if a.url:
            tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
            with urllib.request.urlopen(a.url, timeout=300) as r:
                tmp.write(r.read())
            tmp.close()
            path = tmp.name
        res = dict(upload(a.channel, path, a.title, a.description, a.category, a.privacy, a.publish_at), ok=True)
        if a.thumbnail:
            try:
                set_thumbnail(a.channel, res["video_id"], a.thumbnail)
                res["thumbnail"] = "set"
            except Exception as e:  # noqa: BLE001
                res["thumbnail"] = f"FAILED: {str(e)[:200]}"
    except Exception as e:  # noqa: BLE001
        res = {"ok": False, "error": str(e)[:400]}
    finally:
        if tmp:
            os.unlink(tmp.name)
    print(json.dumps(res))
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
