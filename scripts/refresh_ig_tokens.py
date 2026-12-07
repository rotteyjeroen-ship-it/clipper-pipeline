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
out, failed = {}, []
for user, tok in tokens.items():
    if tok.startswith("EAA"):
        # Unified-login (Business Integration System User) token: not refreshed through ig_refresh_token;
        # whether it expires is set in the dashboard configuration. Kept as is.
        out[user] = tok
        print(f"{user}: Unified-login token, no refresh needed/possible here; kept")
        continue
    q = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": tok})
    try:
        with urllib.request.urlopen(f"https://graph.instagram.com/refresh_access_token?{q}", timeout=60) as r:
            d = json.load(r)
        new = d["access_token"]
        print(f"::add-mask::{new}")
        out[user] = new
        print(f"{user}: refreshed, {int(d.get('expires_in', 0)) // 86400} days left")
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError, ValueError) as e:
        out[user] = tok
        failed.append(user)
        msg = e.read().decode("utf-8", "replace")[:200] if isinstance(e, urllib.error.HTTPError) else str(e)
        print(f"{user}: refresh FAILED ({msg}); kept the old token")
with open(sys.argv[1], "w") as f:
    json.dump(out, f)
if failed:
    sys.exit(f"refresh failed for: {', '.join(failed)} (log in again and replace its token in IG_TOKENS)")
