# clipper-pipeline

The token-free half of the clipping system. GitHub Actions does the mechanical work for free, and
Claude's scheduled tasks only read the results and make the creative decisions.

## What runs here
| Workflow | When | Does |
|---|---|---|
| `fetch-source` | by hand (workflow_dispatch) | Campaign-provided footage (e.g. a YouTube upload the cloud tasks can't download): downloads it once at 480p, transcribes + ranks it like an ended VOD, adds it to `state/ready.json` and attaches the video to a GitHub release (`meta.json` → `source_mp4`) so clip tasks cut from that. |
| `watch-streams` | every hour at :05 UTC | Checks whether the streamers in `config/streamers.json` are live (`state/live.json`). When a VOD has ended, it downloads 160p, transcribes it (faster-whisper small.en with beam search and a GTA/streamer vocabulary, in 15-minute chunks; falls back to base.en if a VOD would not fit the time budget; a near-empty transcript counts as a failure and is retried) and ranks moments. Results go to `vods/<streamer>/<vod id>/` and the newest-first index `state/ready.json`. A short check with nothing to do takes about 30 s. |
| `clip-stats` | 06:47, 08:17 and 15:10 Brussels (winter; GitHub starts them 0.5–2.5 h late, so both morning runs are planned well before the 10:40 Clipping HQ check) | Pulls post stats for every account in `config/accounts.json` → `state/stats_summary.md` (per account: medians, dead posts, slots, streamers, skip rate, repost candidates, followers). YouTube from the free YouTube Data API (secret `YT_API_KEY`), Instagram from the Instagram API with Instagram Login (secret `IG_TOKENS` = `{"<username>": "<token>"}`). Facebook Page reels from the Graph API (`video_reels` + `video_insights`, secret `FB_PAGE_TOKENS`, same as the publisher). Windsor.ai (`WINDSOR_API_KEY`) is only a fallback for an account without a key/token. |
| `ig-token-refresh` | Mondays 07:20 Brussels | Refreshes the Instagram tokens (they expire after 60 days otherwise) and saves them back into `IG_TOKENS`. Needs `GH_SECRETS_PAT` (fine-grained token, this repo only, Secrets: read and write). |
| `shortlist` | inside `watch-streams` (every hour, only for VODs without one); manual rerun via Actions → shortlist | **Pre-digest**: a free model picks the top 5 clips of each ready VOD, tightens start/end and drafts two hooks → `vods/<streamer>/<vod>/shortlist.md` (+ `.json`), ~1K tokens instead of candidates.txt's ~6K. See "Pre-digest" below. |
| `publish-ig` | on every push to the `outbox` branch | Publishes Instagram Reels through the Instagram API (no Chrome) from an mp4 on the branch or the job's `media_url`, results in `state/published/<id>.json`, then empties the outbox branch. See "Instagram publishing without Chrome". |
| `de-scout` | hourly at :35 UTC; shortlist Mondays 06:50 Brussels | Samples every German-language GTA 6 stream on Twitch (viewers, daily follower totals) → `state/de_scout/daily/`. Mondays it ranks streamers with 30–1,000 avg viewers on growth, consistency and competition (other YouTube channels already posting their GTA 6 clips) → `state/de_scout/shortlist.md`. Secrets `TWITCH_CLIENT_ID`, `TWITCH_CLIENT_SECRET` (Twitch dev app "ViceCityClipsDEHQ"), `YT_API_KEY`. For the German lane / collab outreach. |
| `cr-campaigns` | every 3 h at :20 UTC | Content Rewards campaigns from the public API the discover page uses (no login): `state/cr/summary.md` (scout shortlists per lane: $/1K on IG/YT/FB, budget left, days of budget left, rule flags), full list in `state/cr/discover.json`. Public market data only: which campaigns we joined stays out of this repo (`config/cr_watch.json` is git-ignored, optional for local runs; our campaigns are checked logged in by `pc_housekeeping.py`). Fails loudly when the API format changes. |

## For Claude's tasks (read-only, plain HTTPS, no login needed)
- Who is live: `https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/live.json`
- VODs ready to clip: `.../main/state/ready.json` → each entry has `path`; read `.../main/<path>/shortlist.md` first
  (top 5 picks with draft hooks). Fall back to `.../main/<path>/candidates.txt` (ranked windows plus a D-list of
  discovery moments) only if no pick fits. Open `transcript.txt` only around a timestamp.
- Which Instagram accounts can publish through the API: `.../main/state/publish_ready.json`
- Stats: `.../main/state/stats_summary.md`
- German streamer scout: `.../main/state/de_scout/shortlist.md`
- Content Rewards scout shortlists: `.../main/state/cr/summary.md`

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

## Pre-digest (since 3 Dec 2026, token saving)
`scripts/shortlist.py` sends a VOD's candidates.txt to a free model and writes shortlist.md / shortlist.json.
`scripts/llm.py` tries, in order:
1. **Gemini** free tier (Google AI Studio). Secret `GEMINI_API_KEY`; optional repo variable/env `GEMINI_MODEL`
   (default `gemini-flash-latest`). Best quality. Free-tier prompts may be used by Google; fine for public streams.
2. **Groq** free tier. Secret `GROQ_API_KEY`; optional `GROQ_MODEL` (default `llama-3.3-70b-versatile`).
3. **Local**: Qwen3.5 4B (Q4_K_M, ~3 GB, `ggml-org/Qwen3.5-4B-GGUF`) on the runner's 4 CPUs through
   llama-cpp-python. Needs no key; installed and downloaded on first use, then cached. Gets a compact prompt
   (12 best windows, in-window lines only). Slower (minutes per VOD) and weaker, but free and always there.
4. **Heuristic**: if every model fails, the 5 best windows by candidates.py score, no hooks (header says "by heuristic").
A missing key just skips that backend, so it works with no secrets at all (local only).
Test one backend: Actions → shortlist → Run workflow → backends `local` (or `gemini`), VOD id.

## Instagram publishing without Chrome (built 3 Dec 2026, inactive until the tokens can publish)

Token types (7 Dec 2026): the Meta dashboard now defaults to **Unified login**, which gives `EAA...` tokens
(Business Integration System User). Those only work on `graph.facebook.com` and the account id comes from
`/me/assigned_instagram_accounts`; `scripts/ig_api.py` handles that, and old `IGAA...` tokens still work. EAA tokens
are not refreshed by ig-token-refresh (expiry is set in the Unified-login configuration). Publishing with EAA needs
`instagram_content_publish`. Test an EAA token in a browser:
`https://graph.facebook.com/v27.0/me/assigned_instagram_accounts?fields=id,username&access_token=TOKEN`

1. Jeroen: in the Meta app used for the stats tokens, add the permission `instagram_business_content_publish`,
   log in again for each account with that scope and put the new long-lived tokens in `IG_TOKENS` (same JSON).
2. The clip-stats job then writes `state/publish_ready.json` (ready true per account).
3. A task (or a chat) pushes `outbox/<id>.mp4` + `outbox/<id>.json` {id, account, caption, trial, share_to_feed}
   to the `outbox` branch. publish-ig publishes it, writes `state/published/<id>.json` {ok, permalink | error} on
   main and wipes the outbox branch. Trial reels work this way (not on instagram.com). The `#ad` stays first in the
   caption for paid campaigns.
4. Do one test post, then apply batch 2 / B3 in prompts/APPLY_ON_CLIPPER_PC.md.
YouTube is not done through the API on purpose: uploads from unaudited API projects are locked to private.

Status 7 Dec 2026: live. Test posts worked on both accounts with "trial": false (trial reels are refused: both
accounts are below Instagram's follower minimum). B3 applied to the Chrome poster: Instagram goes through this
workflow first, Chrome (leonidadashcam123) / Buffer (dailystreamdosehq) only as fallback.

### Local uploader on the clipper PC (built 10 Dec 2026)
`scripts/pc_uploader.py`, run every 5 minutes by Windows Task Scheduler on the clipper PC (install with
`scripts/install_uploader.cmd`), publishes without any Claude session. Claude's clip tasks drop a job file
`C:\Users\clipper\Clipper\uploader\outbox\<queue id>.json` {id, account, caption, slot, media_url, facebook,
share_to_feed}; from 2 minutes before the slot the script uploads the clip straight from the PC to Instagram
(resumable upload to rupload.facebook.com, the media_url as fallback) and, with "facebook": true, to the Facebook
Page, then writes `state/published/<id>.json` here (same fields as publish-ig plus `"via": "pc_uploader"`).
Jobs more than 3 h past their slot are not posted (ok false, "expired"), and a job is never retried after a crash,
so nothing is posted twice. Without `ig_tokens.json` (the normal setup) it commits the job to the outbox branch and publish-ig posts it from
the job's media_url with the IG_TOKENS / FB_PAGE_TOKENS repo secrets; then the PC only needs gh_token.txt. Secrets live only on the PC in `C:\Users\clipper\clipper-secrets`
(ig_tokens.json, fb_page_tokens.json, gh_token.txt). A job can also carry `"buffer"` entries (YouTube or Instagram via
Buffer's API with the personal key in clipper-secrets, any `*buffer*.txt`): the clip goes to Buffer from its
media_url and is scheduled for the slot; results in `state/published/<id>.buffer.json`. `"instagram": false` makes a
Buffer-only job. `python pc_uploader.py --check` tests the tokens, `--dry-run`
lists waiting jobs. Log: `uploader.log`, last run: `status.json` (both in the uploader folder). Setup: batch 10 in
prompts/APPLY_ON_CLIPPER_PC.md.

### YouTube Data API uploads (waiting for YouTube's audit, prepared 10 Dec 2026)
`scripts/yt_upload.py` uploads a Short to one of the own channels (OAuth, scope youtube.upload, refresh token per
channel in clipper-secrets). Until the API project passes YouTube's compliance audit, uploads are locked to private.
The project website for the audit form (privacy policy, terms) is in `docs/` and served by GitHub Pages at
https://rotteyjeroen-ship-it.github.io/clipper-pipeline/.

### Facebook Page reels (built 7 Dec 2026, inactive until the Page token exists)
A job with "facebook": true is also published as a Reel on that account's Facebook Page (scripts/publish_fb.py,
Reels Publishing API, max 30 reels per Page per 24 h). Results get fb_ok + fb_permalink | fb_error; "ok" stays the
Instagram result. To switch it on, Jeroen: in the Meta app's Facebook Login for Business → Configurations →
"Create configuration": token type System-user access token (expiry: never), asset = the "Daily Stream Dose" Page,
permissions pages_show_list, pages_read_engagement, pages_manage_posts, publish_video (+ business_management if
offered). Log in once with that configuration and put the token in repo secret
FB_PAGE_TOKENS = {"dailystreamdosehq": "<token>"}; a Page token works too.

## Public dashboard and housekeeping (batch 12, 14 Dec 2026)
- `scripts/build_public.py` (clip-stats Action) → `docs/dashboard.html` + `docs/data/stats.json` (public stats on GitHub Pages:
  https://rotteyjeroen-ship-it.github.io/clipper-pipeline/dashboard.html), `state/history.json`, `state/digest.md` (what the
  Clipping HQ check reads) and `state/campaign_posts.json` (campaign clips in the private artifact's format). No money here.
- `scripts/pc_housekeeping.py` (clipper PC, daily 09:30, installed by `install_housekeeping.cmd`): Content Rewards pages via
  headless Chrome and Buffer cleanup, written to a local file only.
