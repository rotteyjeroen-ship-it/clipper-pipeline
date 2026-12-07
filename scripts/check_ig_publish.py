#!/usr/bin/env python3
"""check_ig_publish.py
For every token in IG_TOKENS: can it publish? Asks the account's content_publishing_limit, which only answers for
tokens with the instagram_business_content_publish permission. Writes state/publish_ready.json:
{"checked_at": ..., "accounts": {"<username>": {"ready": bool, "quota_used": n, "quota_total": n, "why": "..."}}}
The Chrome poster reads it to decide API vs Chrome per account. Never prints a token."""
import os, json, time, urllib.request, urllib.parse, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ig_api


def get(api, path, token, **params):
    params["access_token"] = token
    with urllib.request.urlopen(f"{api}/{path}?{urllib.parse.urlencode(params)}", timeout=60) as r:
        return json.load(r)


out = {}
for user, tok in json.loads(os.environ.get("IG_TOKENS") or "{}").items():
    try:
        api, ig_id, k = ig_api.resolve(tok, user)
        d = get(api, f"{ig_id}/content_publishing_limit", tok, fields="quota_usage,config")["data"][0]
        out[user] = {"ready": True, "token_type": k, "quota_used": d.get("quota_usage"),
                     "quota_total": (d.get("config") or {}).get("quota_total")}
    except urllib.error.HTTPError as e:
        out[user] = {"ready": False, "why": f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:160]}"}
    except Exception as e:
        out[user] = {"ready": False, "why": f"{type(e).__name__}: {str(e)[:160]}"}
    print(user, "ready" if out[user]["ready"] else "not ready")
os.makedirs(os.path.join(ROOT, "state"), exist_ok=True)
json.dump({"checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "accounts": out},
          open(os.path.join(ROOT, "state", "publish_ready.json"), "w"), indent=1)
