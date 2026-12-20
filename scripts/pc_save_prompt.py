#!/usr/bin/env python3
"""pc_save_prompt.py <slug> <file>   (batch 16, 20 Dec 2026; Jeroen in chat: "I want the loader")
Saves a scheduled task's full prompt to prompts/tasks/<slug>.md on GitHub main, using the clipper PC's
gh_token.txt (the uploader's fine-grained token for this repo). Run from a chat on the clipper PC.
Since batch 16 the clipper-PC tasks only hold a short loader prompt that fetches prompts/tasks/<slug>.md,
so later prompt changes are repo edits and need no approval on the clipper PC.
Prints one JSON line {"ok": true, "path", "commit"} or {"ok": false, "error"}. Never prints the token."""
import sys, os, json, base64, urllib.request, urllib.error

SECRETS = os.environ.get("CLIPPER_SECRETS") or r"C:\Users\clipper\clipper-secrets"
REPO = os.environ.get("CLIPPER_REPO") or "rotteyjeroen-ship-it/clipper-pipeline"


def call(method, url, token, body=None):
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "clipper-pc-save-prompt"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main():
    slug, path = sys.argv[1], sys.argv[2]
    text = open(path, encoding="utf-8-sig").read()
    if not text.startswith(f"# TASK {slug}"):
        text = f"# TASK {slug}\n\n" + text
    token = open(os.path.join(SECRETS, "gh_token.txt"), encoding="utf-8-sig").read().strip()
    url = f"https://api.github.com/repos/{REPO}/contents/prompts/tasks/{slug}.md"
    sha = None
    try:
        sha = call("GET", url + "?ref=main", token).get("sha")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = {"message": f"task prompt {slug} (saved from the clipper PC)", "branch": "main",
            "content": base64.b64encode(text.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = call("PUT", url, token, body)
    print(json.dumps({"ok": True, "path": f"prompts/tasks/{slug}.md", "commit": r["commit"]["sha"][:7]}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # noqa: BLE001
        msg = str(e)
        if isinstance(e, urllib.error.HTTPError):
            msg = f"HTTP {e.code} {e.read().decode('utf-8', 'replace')[:200]}"
        print(json.dumps({"ok": False, "error": msg[:300]}))
        sys.exit(1)
