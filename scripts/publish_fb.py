#!/usr/bin/env python3
"""publish_fb.py <job.json> <video_url> <result.json>
Publishes the same clip as a Facebook Reel on the account's Facebook Page (Reels Publishing API), after
publish_ig.py has written its result. Runs only for jobs with "facebook": true.
Adds fb_ok, fb_permalink / fb_error (and fb_video_id) to the existing result file; never changes "ok"
(that stays the Instagram result).

Needs env FB_PAGE_TOKENS = {"<instagram username>": "<token>"}, e.g. {"dailystreamdosehq": "EAA..."}.
The token may be the Page token itself, or the user / system-user token from a Facebook Login for Business
configuration with the "Daily Stream Dose" Page as asset (then the Page token is fetched via /me/accounts).
Permissions: pages_show_list, pages_read_engagement, pages_manage_posts, publish_video (+ business_management
for a system-user token).
Facebook's limit: 30 API-published reels per Page per 24 h. Never prints a token.
"""
import sys, os, json, time, urllib.request, urllib.parse, urllib.error

VERSION = os.environ.get("FB_API_VERSION", "v27.0")
GRAPH = f"https://graph.facebook.com/{VERSION}"
RUPLOAD = f"https://rupload.facebook.com/video-upload/{VERSION}"


def req(method, url, token, params=None, headers=None):
    params = dict(params or {})
    h = {"Authorization": f"OAuth {token}"}
    h.update(headers or {})
    data = None
    if method == "GET":
        if params:
            url += "?" + urllib.parse.urlencode(params)
    else:
        data = urllib.parse.urlencode(params).encode() if params else b""
    r = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(r, timeout=180) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"{method} {url.split('?')[0].split('/')[-1]}: HTTP {e.code} {body}") from None


def page_token(token):
    """Accepts a Page token, or a user / system-user token (Facebook Login for Business configuration)
    that has the Page as an asset: then the Page's own token comes from /me/accounts."""
    # Daily Stream Dose: its user token's /me/accounts comes back empty (granular Page access), but asking the
    # Page by id with the user token does give the Page token. A Page token itself just skips this.
    pid = os.environ.get("FB_PAGE_ID") or "1424791927388315"
    try:
        p = req("GET", f"{GRAPH}/{pid}", token, {"fields": "id,name,access_token"})
        if p.get("access_token"):
            return p["access_token"], {"id": p["id"], "name": p.get("name")}
    except RuntimeError:
        pass
    try:
        pages = req("GET", f"{GRAPH}/me/accounts", token, {"fields": "id,name,access_token"}).get("data", [])
    except RuntimeError:
        pages = []  # a Page token can't list accounts: it already is the Page
    if not pages:
        me = req("GET", f"{GRAPH}/me", token, {"fields": "id,name"})
        if me.get("id") != pid and "Daily" not in (me.get("name") or ""):
            raise RuntimeError(f"token belongs to {me.get('name')}, not a Page, and gives no Page token for {pid}")
        return token, me
    want = (os.environ.get("FB_PAGE_NAME") or "Daily Stream Dose").lower()
    match = [p for p in pages if (p.get("name") or "").lower() == want] or (pages if len(pages) == 1 else [])
    if not match:
        names = ", ".join(p.get("name") or p["id"] for p in pages)
        raise RuntimeError(f"token sees several Pages ({names}), none named {want}")
    p = match[0]
    if not p.get("access_token"):
        raise RuntimeError(f"no Page access token for {p.get('name')} (needs pages_show_list + a task on the Page)")
    return p["access_token"], {"id": p["id"], "name": p.get("name")}


def publish(job, video_url):
    tokens = json.loads(os.environ.get("FB_PAGE_TOKENS") or "{}")
    token = tokens.get(job["account"])
    if not token:
        raise RuntimeError(f"no Facebook Page token for {job['account']} in FB_PAGE_TOKENS")
    token, page = page_token(token)
    page_id = page["id"]
    start = req("POST", f"{GRAPH}/{page_id}/video_reels", token, {"upload_phase": "start"})
    vid = start["video_id"]
    # Facebook fetches the file itself from the public URL (same raw GitHub URL Instagram used).
    up = req("POST", f"{RUPLOAD}/{vid}", token, headers={"file_url": video_url})
    if not up.get("success"):
        raise RuntimeError(f"upload not accepted: {json.dumps(up)[:200]}")
    fin = req("POST", f"{GRAPH}/{page_id}/video_reels", token,
              {"video_id": vid, "upload_phase": "finish", "video_state": "PUBLISHED",
               "description": job.get("caption", "")})
    if not fin.get("success"):
        raise RuntimeError(f"finish not accepted: {json.dumps(fin)[:200]}")
    st = {}
    for _ in range(60):  # processing usually takes 30-120 s
        time.sleep(10)
        st = req("GET", f"{GRAPH}/{vid}", token, {"fields": "status,permalink_url"})
        s = st.get("status", {})
        if s.get("video_status") == "error" or (s.get("processing_phase") or {}).get("status") == "error":
            raise RuntimeError(f"processing error: {json.dumps(s)[:300]}")
        if (s.get("publishing_phase") or {}).get("status") == "complete" or s.get("video_status") == "ready":
            break
    link = st.get("permalink_url") or ""
    if link.startswith("/"):
        link = "https://www.facebook.com" + link
    return {"fb_video_id": vid, "fb_permalink": link or None, "fb_page": page.get("name")}


def main():
    job = json.load(open(sys.argv[1]))
    path = sys.argv[3]
    res = json.load(open(path)) if os.path.exists(path) else {"id": job.get("id"), "account": job.get("account")}
    try:
        res.update(publish(job, sys.argv[2]), fb_ok=True)
    except Exception as e:
        res.update(fb_ok=False, fb_error=str(e)[:500])
    line = json.dumps(res, ensure_ascii=False)
    print(json.dumps({k: res.get(k) for k in ("id", "fb_ok", "fb_permalink", "fb_error")}, ensure_ascii=False))
    open(path, "w").write(line + "\n")


if __name__ == "__main__":
    main()
