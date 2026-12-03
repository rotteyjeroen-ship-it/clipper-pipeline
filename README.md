# clipper-pipeline

The token-free half of the clipping system. GitHub Actions does the mechanical work for free, and
Claude's scheduled tasks only read the results and make the creative decisions.

## What runs here
| Workflow | When | Does |
|---|---|---|
| `watch-streams` | every hour at :05 UTC | Checks whether the streamers in `config/streamers.json` are live (`state/live.json`). When a VOD has ended, it downloads 160p, transcribes it (faster-whisper base.en, in 15-minute chunks) and ranks moments. Results go to `vods/<streamer>/<vod id>/` and the newest-first index `state/ready.json`. A short check with nothing to do takes about 30 s. |
| `clip-stats` | 10:10 and 15:10 Brussels | Pulls post stats for every account in `config/accounts.json` → `state/stats_summary.md` (per account: medians, dead posts, slots, streamers, skip rate, repost candidates, followers). YouTube from the free YouTube Data API (secret `YT_API_KEY`), Instagram from the Instagram API with Instagram Login (secret `IG_TOKENS` = `{"<username>": "<token>"}`). Windsor.ai (`WINDSOR_API_KEY`) is only a fallback for an account without a key/token. |
| `ig-token-refresh` | Mondays 07:20 Brussels | Refreshes the Instagram tokens (they expire after 60 days otherwise) and saves them back into `IG_TOKENS`. Needs `GH_SECRETS_PAT` (fine-grained token, this repo only, Secrets: read and write). |
| `de-scout` | hourly at :35 UTC; shortlist Mondays 06:50 Brussels | Samples every German-language GTA 6 stream on Twitch (viewers, daily follower totals) → `state/de_scout/daily/`. Mondays it ranks streamers with 30–1,000 avg viewers on growth, consistency and competition (other YouTube channels already posting their GTA 6 clips) → `state/de_scout/shortlist.md`. Secrets `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` (Twitch dev app "ViceCityClipsDEHQ"), `YT_API_KEY`. For the German lane / collab outreach. |

## For Claude's tasks (read-only, plain HTTPS, no login needed)
- Who is live: `https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/live.json`
- VODs ready to clip: `.../main/state/ready.json` → each entry has `path`; read `.../main/<path>/candidates.txt`
  (ranked windows plus a D-list of discovery moments). Open `transcript.txt` only around a timestamp.
- Stats: `.../main/state/stats_summary.md`
- German streamer scout: `.../main/state/de_scout/shortlist.md`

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
- New social account to track: add it to `config/accounts.json` (Instagram also needs its token in `IG_TOKENS`).
- Re-process one VOD: Actions → watch-streams → Run workflow → VOD id.
