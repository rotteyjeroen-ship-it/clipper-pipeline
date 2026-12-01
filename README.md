# clipper-pipeline

The token-free half of the clipping system. GitHub Actions does the mechanical work for free, and
Claude's scheduled tasks only read the results and make the creative decisions.

## What runs here
| Workflow | When | Does |
|---|---|---|
| `watch-streams` | every hour at :05 UTC | Checks whether the streamers in `config/streamers.json` are live (`state/live.json`). When a VOD has ended, it downloads 160p, transcribes it (faster-whisper base.en, in 15-minute chunks) and ranks moments. Results go to `vods/<streamer>/<vod id>/` and the newest-first index `state/ready.json`. A short check with nothing to do takes about 30 s. |
| `clip-stats` | 10:10 and 15:10 Brussels | Pulls Instagram/YouTube post stats from Windsor.ai → `state/stats_summary.md` (medians, dead posts, slots, streamers, skip rate, repost candidates). Needs the repo secret `WINDSOR_API_KEY`. |

## For Claude's tasks (read-only, plain HTTPS, no login needed)
- Who is live: `https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/live.json`
- VODs ready to clip: `.../main/state/ready.json` → each entry has `path`; read `.../main/<path>/candidates.txt`
  (ranked windows plus a D-list of discovery moments). Open `transcript.txt` only around a timestamp.
- Stats: `.../main/state/stats_summary.md`

## Scripts (also used inside Claude's cloud workspace)
- `scripts/find_moments.py <vod url> <out dir>`: 160p download + chunked transcription
- `scripts/candidates.py <out dir> [n] [ctx] --lane gta|streamer_irl`: best windows + discoveries
- `scripts/render_clip.py spec.json [--preview-only]`: full clip render (layout, hooks, captions, punch-in, A/B variants; optional translated captions)
- `scripts/captions.py clip.json`: captions, YouTube title and credit line per campaign (`config/campaigns.json`)
- `scripts/stats.py`: see above
- `scripts/watch.py [--check] [--baseline] [--only VOD]`: the watcher

## Changing things
- New streamer: add a line to `config/streamers.json` (lane, campaign, title filter). The first run marks its existing VODs as already seen.
- New campaign: add its credit line to `config/campaigns.json`.
- Re-process one VOD: Actions → watch-streams → Run workflow → VOD id.
