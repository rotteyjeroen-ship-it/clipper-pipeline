# Prompt changes to apply from a chat on the clipper PC (DESKTOP-B98PMAG)

Written 1 Dec 2026. Scheduled tasks that require the clipper PC accept prompt changes only from a chat
linked to that PC. Jeroen: open a chat on the clipper PC and say
"apply the prompt changes in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

Claude in that chat: fetch this file with
`curl -s https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/prompts/APPLY_ON_CLIPPER_PC.md`,
then do the changes below with update_trigger (prompt only; don't change schedules or models unless listed).
Use list_triggers to read each current prompt before editing it, and keep everything not mentioned here word for word.

## 1. Live check (trig_017GpmDvt2omeXT8q3MmfHJm)
Replace the whole prompt with the text of `prompts/live_check.txt` in this repo (fetch it with curl).
Why: it reads the GitHub watcher's live.json / ready.json instead of running yt-dlp, so it's faster and cheaper,
and ENDED events now come with ready-ranked candidates.

## 2. Clipping HQ daily check
Add near the start of its stats step:
"Stats source (since 1 Dec 2026): first read
https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/stats_summary.md (written by GitHub
Actions at 10:10 and 15:10 Brussels from Windsor: medians, skip rate, avg watch, dead posts, per-slot and per-streamer
medians, repost candidates). Pull Windsor yourself only for what it lacks (TikTok, dailystreamdosehq, older ranges).
If the summary is more than 12 h old, the stats job failed: pull Windsor directly and push Jeroen once
('clip-stats job on GitHub is failing, check the WINDSOR_API_KEY secret')."

## 3. Content Rewards campaign scout + auto-join, and Vyro new-campaign check
Add: "Film / TV / music campaigns (labels, studios, TV shows) are a lane of their own since 1 Dec 2026
(lane "film_tv_music"). Don't drop them as off-niche: record them with payout per 1K, budget left, platforms, end date
and whether source files are provided, and include them in your push to Jeroen as 'film/TV/music option'.
Never join one on your own and never hand one to the join check: it needs its own account, which Jeroen decides on."

## 4. Daily clip batch + Buffer scheduling
No prompt change needed: it follows the gta-clip-maker skill, which now covers the pipeline (section 2),
captions.py (section 4) and the discovery focus (section 0b). Only if its prompt contains its own copy of
find_moments/candidates/render_clip code or caption templates: replace those parts with
"follow the gta-clip-maker skill (sections 2-4)".

## 5. YouTube volume (Jeroen, 1 Dec 2026: "post more Shorts on YouTube")
leonidadashcam123 may post up to 3 YouTube Shorts per day (max 2 through Buffer, the rest through the Chrome poster /
YouTube Studio), and YouTube now comes first when a cap forces a choice. In every clipping task prompt, change any
YouTube cap below 3 for leonidadashcam123 (e.g. "max 2 YouTube uploads per day") to 3 and any "favour Instagram" /
"Instagram first" wording to "YouTube first, then Instagram". The Live clip maker and Chrome poster already allow 3.

When done, reply with one line per task: changed / unchanged / failed (why).
