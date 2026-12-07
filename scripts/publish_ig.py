#!/usr/bin/env python3
"""publish_ig.py <job.json> <video_url>
Publishes one Instagram Reel through the Instagram API with Instagram Login (no Chrome, no Claude tokens).
job.json: {"id": "...", "account": "<instagram username, a key of IG_TOKENS>", "caption": "...",
           "trial": false, "share_to_feed": true}
video_url must be publicly reachable while Instagram fetches it (the publish-ig workflow uses the raw GitHub
URL of the file on the outbox branch). Prints one JSON result line and writes it to $RESULT_FILE if set.
Needs env IG_TOKENS ({"<username>": "<token>"}) with tokens that include the instagram_business_content_publish
permission (the stats-only tokens from before 3 Dec 2026 do not: log in again with that scope).
Never prints a token.
"""
import sys, os, json, time, urllib.request, urllib.parse, urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ig_api  # IGAA tokens -> graph.instagram.com, EAA (Unified login) tokens -> graph.facebook.com
API = None


def call(method, path, token, **params):
    params["access_token"] = token
    data = urllib.parse.urlencode(params)
    if method == "GET":
        req = urllib.request.Request(f"{API}/{path}?{data}")
    else:
        req = urllib.request.Request(f"{API}/{path}", data=data.encode(), method="POST")
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"{method} {path.split('?')[0]}: HTTP {e.code} {body}") from None


def publish(job, video_url):
    tokens = json.loads(os.environ.get("IG_TOKENS") or "{}")
    token = tokens.get(job["account"])
    if not token:
        raise RuntimeError(f"no token for {job['account']} in IG_TOKENS")
    global API
    API, ig_id, _ = ig_api.resolve(token, job["account"])
    me = call("GET", ig_id, token, fields="username")
    if me.get("username", "").lower() != job["account"].lower():
        raise RuntimeError(f"token belongs to @{me.get('username')}, not @{job['account']}")
    params = {"media_type": "REELS", "video_url": video_url, "caption": job.get("caption", ""),
              "share_to_feed": "true" if job.get("share_to_feed", True) else "false"}
    if job.get("trial"):
        # Trial Reels: shown to non-followers first; MANUAL = Jeroen/Claude decide later whether to share it.
        params["trial_params"] = json.dumps({"graduation_strategy": "MANUAL"})
    trial_fallback = False
    try:
        container = call("POST", f"{ig_id}/media", token, **params)["id"]
    except RuntimeError as e:
        # 2207081 = account too small for Trial Reels: post it as a normal Reel instead of failing.
        if "trial_params" not in params or "2207081" not in str(e):
            raise
        params.pop("trial_params")
        trial_fallback = True
        container = call("POST", f"{ig_id}/media", token, **params)["id"]
    status = "IN_PROGRESS"
    for _ in range(60):  # Instagram fetches and processes the video; usually 20-90 s
        time.sleep(10)
        st = call("GET", container, token, fields="status_code,status")
        status = st.get("status_code")
        if status == "FINISHED":
            break
        if status in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"container {status}: {st.get('status')}")
    else:
        raise RuntimeError(f"container still {status} after 10 min")
    media = call("POST", f"{ig_id}/media_publish", token, creation_id=container)["id"]
    link = call("GET", media, token, fields="permalink").get("permalink")
    out = {"media_id": media, "permalink": link}
    if trial_fallback:
        out["trial_fallback"] = "too few followers for Trial Reels; posted as a normal Reel"
    return out


def main():
    job = json.load(open(sys.argv[1]))
    res = {"id": job.get("id"), "account": job.get("account"), "trial": bool(job.get("trial")),
           "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        res.update(publish(job, sys.argv[2]), ok=True)
    except Exception as e:
        res.update(ok=False, error=str(e)[:500])
    line = json.dumps(res, ensure_ascii=False)
    print(line)
    if os.environ.get("RESULT_FILE"):
        open(os.environ["RESULT_FILE"], "w").write(line + "\n")
    sys.exit(0 if res["ok"] else 1)


if __name__ == "__main__":
    main()
