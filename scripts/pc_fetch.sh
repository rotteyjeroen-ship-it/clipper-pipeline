#!/usr/bin/env bash
# pc_fetch.sh <youtube url> [name] [lane] [campaign] [language]
# Run on the CLIPPER PC (Claude's device_bash), never on the work laptop.
# YouTube refuses GitHub's servers ("Sign in to confirm you're not a bot"), so the fetch-source workflow can't
# download YouTube footage itself. This downloads it here (<=480p), uploads it to GitHub release src-<id>, and
# starts fetch-source, which then transcribes + ranks it from that upload as usual.
# Needs a GitHub token (fine-grained, this repo only: Contents read/write + Actions read/write) in $GH_TOKEN
# or in the file $HOME/mnt/clipper/clipper-secrets/gh_token.txt.
set -euo pipefail
URL="${1:?youtube url}"; NAME="${2:-Antonio Brown}"; LANE="${3:-streamer_irl}"
CAMPAIGN="${4:-none}"; LANG_IN="${5:-en}"
REPO="rotteyjeroen-ship-it/clipper-pipeline"
TOKEN="${GH_TOKEN:-$(cat "$HOME/mnt/clipper/clipper-secrets/gh_token.txt" 2>/dev/null | tr -d '[:space:]' || true)}"
[ -n "$TOKEN" ] || { echo "no GitHub token (GH_TOKEN or clipper-secrets/gh_token.txt)"; exit 2; }

WORK="$HOME/pc_fetch"; mkdir -p "$WORK"; cd "$WORK"
python3 -m pip install -q --user --upgrade yt-dlp imageio-ffmpeg 2>/dev/null \
  || python3 -m pip install -q --user --break-system-packages --upgrade yt-dlp imageio-ffmpeg
export PATH="$HOME/.local/bin:$PATH"
FF="$(command -v ffmpeg || python3 -c 'import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())')"

VID="$(yt-dlp --no-warnings --print id "$URL")"
TITLE="$(yt-dlp --no-warnings --print title "$URL" || true)"
OUT="src-$VID.mp4"
[ -s "$OUT" ] || yt-dlp --no-warnings -N 8 --ffmpeg-location "$FF" \
  -f "bv*[height<=480]+ba/b[height<=480]/b" --merge-output-format mp4 -o "$OUT" "$URL"
ls -la "$OUT"

API="https://api.github.com/repos/$REPO"
H=(-H "Authorization: Bearer $TOKEN" -H "Accept: application/vnd.github+json")
REL="$(curl -fsS "${H[@]}" "$API/releases/tags/src-$VID" 2>/dev/null || true)"
if [ -z "$REL" ]; then
  REL="$(curl -fsS "${H[@]}" -X POST "$API/releases" \
    -d "{\"tag_name\":\"src-$VID\",\"name\":\"Source $VID\",\"body\":\"Campaign-provided footage (uploaded from the clipper PC)\"}")"
fi
RID="$(printf '%s' "$REL" | python3 -c 'import sys,json;print(json.load(sys.stdin)["id"])')"
# drop an older asset with the same name, then upload
OLD="$(printf '%s' "$REL" | python3 -c "import sys,json;print(next((a['id'] for a in json.load(sys.stdin).get('assets',[]) if a['name']=='$OUT'),''))")"
[ -z "$OLD" ] || curl -fsS "${H[@]}" -X DELETE "$API/releases/assets/$OLD"
curl -fsS "${H[@]}" -H "Content-Type: video/mp4" --data-binary @"$OUT" \
  "https://uploads.github.com/repos/$REPO/releases/$RID/assets?name=$OUT" > /dev/null
echo "uploaded $OUT to release src-$VID"

python3 - "$URL" "$NAME" "$LANE" "$CAMPAIGN" "$LANG_IN" "$TITLE" > dispatch.json <<'EOF'
import sys, json
u, n, l, c, g, t = sys.argv[1:7]
print(json.dumps({"ref": "main", "inputs": {"url": u, "name": n, "lane": l, "campaign": c, "language": g,
                                            "title": t}}))
EOF
curl -fsS "${H[@]}" -X POST "$API/actions/workflows/fetch-source.yml/dispatches" --data @dispatch.json
echo "fetch-source started for $VID"
