"""ig_api.py: shared helper for the Instagram scripts. Works with both token types Meta hands out:

- IGAA... = Instagram User token (Instagram API with Instagram Login). Host graph.instagram.com, account via /me.
- EAA...  = Business Integration System User token (Instagram API with Unified Login, the dashboard default
            since late 2026). Host graph.facebook.com; /me does NOT return the Instagram account, it comes from
            /me/assigned_instagram_accounts.

resolve(token, username) -> (base_url, ig_user_id, kind). All further calls are f"{base}/{ig_id}/...".
Never prints a token."""
import os, json, urllib.request, urllib.parse, urllib.error

IG_VERSION = os.environ.get("IG_API_VERSION", "v26.0")
FB_VERSION = os.environ.get("FB_API_VERSION", "v27.0")


def kind(token):
    return "unified" if token.startswith("EAA") else "instagram"


def base(token):
    if kind(token) == "unified":
        return f"https://graph.facebook.com/{FB_VERSION}"
    return f"https://graph.instagram.com/{IG_VERSION}"


def _get(url, token, **params):
    params["access_token"] = token
    try:
        with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(params)}", timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}") from None


def resolve(token, username=None):
    b = base(token)
    if kind(token) == "instagram":
        me = _get(f"{b}/me", token, fields="user_id,username")
        return b, me["user_id"], "instagram"
    try:
        accs = _get(f"{b}/me/assigned_instagram_accounts", token, fields="id,username").get("data", [])
    except RuntimeError:
        accs = _get(f"{b}/me/assigned_instagram_accounts", token).get("data", [])
    if not accs:
        raise RuntimeError("token has no Instagram account assigned (reconnect it in the Unified login setup)")
    if username:
        for a in accs:
            if (a.get("username") or "").lower() == username.lower():
                return b, a["id"], "unified"
        if len(accs) > 1:
            names = ", ".join(a.get("username") or a["id"] for a in accs)
            raise RuntimeError(f"token has several Instagram accounts ({names}), none named {username}")
    ig_id = accs[0]["id"]
    if username:
        real = (_get(f"{b}/{ig_id}", token, fields="username").get("username") or "")
        if real.lower() != username.lower():
            raise RuntimeError(f"this token is linked to @{real}, not @{username}: generate the token again "
                               f"while logged in to Instagram as @{username}")
    return b, ig_id, "unified"
