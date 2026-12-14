#!/usr/bin/env python3
"""refresh_ig_tokens.py OUT_FILE
Refreshes every long-lived Instagram token in env IG_TOKENS (JSON {"<username>": "<token>"}) so it stays
valid (a token lives 60 days; refreshing gives it 60 new days; it must be at least 24 h old).
Writes the new JSON to OUT_FILE (the workflow stores it back into the IG_TOKENS secret) and prints only
usernames and days left, never a token. A token that fails to refresh is kept as it was and reported."""
import sys, os, json, urllib.request, urllib.parse, urllib.error

tokens = json.loads(os.environ.get("IG_TOKENS") or "{}")
if not tokens:
    sys.exit("refresh: IG_TOKENS secret is empty")
out, failed, changed = {}, [], False


def eaa_status(user, tok):
    """Checks a Unified-login token still works by resolving its Instagram account (same call the uploader uses).
    Meta doesn't let these tokens read their own expiry (debug_token needs an app token), so this is a live check."""
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import ig_api
    ig_api.resolve(tok, user)
    return "token works"


for user, tok in tokens.items():
    if tok.startswith("EAA"):
        # Unified-login (Business Integration System User) token: not refreshed through ig_refresh_token;
        # whether it expires is set in the dashboard configuration. Kept as is, but its expiry is checked.
        out[user] = tok
        try:
            print(f"{user}: Unified-login token, no refresh needed; {eaa_status(user, tok)}")
        except (urllib.error.HTTPError, urllib.error.URLError, ValueError, RuntimeError, KeyError) as e:
            msg = e.read().decode("utf-8", "replace")[:200] if isinstance(e, urllib.error.HTTPError) else str(e)
            failed.append(user)
            print(f"{user}: Unified-login token check FAILED ({msg})")
        continue
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": tok})
    try:
        with urllib.request.urlopen(f"https://graph.instagram.com/refresh_access_token?{q}", timeout=60) as r:
            d = json.load(r)
        new = d["access_token"]
        print(f"::add-mask::{new}")
        out[user] = new
        changed = changed or new != tok
        print(f"{user}: refreshed, {int(d.get('expires_in', 0)) // 86400} days left")
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, ValueError) as e:
        out[user] = tok
        failed.append(user)
        msg = e.read().decode("utf-8", "replace")[:200] if isinstance(e, urllib.error.HTTPError) else str(e)
        print(f"{user}: refresh FAILED ({msg}); kept the old token")
if changed:
    # Only then is there anything to save back; with no file the workflow's save step is skipped.
    with open(sys.argv[1], "w") as f:
        json.dump(out, f)
else:
    print("no token changed, nothing to save back into IG_TOKENS")
if failed:
    sys.exit(f"refresh failed for: {', '.join(failed)} (make a new token and replace it in IG_TOKENS)")
