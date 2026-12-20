# Prompt changes to apply from a chat on the clipper PC (DESKTOP-B98PMAG)

## BATCH 16: written 20 Dec 2026 16:05, STATUS: APPLIED on 20 Dec 2026 (16:05-16:20 Brussels) from a chat on the clipper PC. That chat had no shell, so pc_save_prompt.py was copied to the uploader folder (Q1) but the task files were pushed to prompts/tasks/ from the chat's cloud side (same result). Converted to the LOADER (re-signed by DESKTOP-B98PMAG): live-clip-maker, chrome-poster, live-check, clipping-hq-check, campaign-scout, clipping-opus-fallback (its file says to read prompts/tasks/<slug>.md behind a loader). Paused, not converted: Daily clip batch, Clip link submitter, Instagram API pusher (cloud), Vyro checks, Weekly YouTube compilation. "Weekly long video" created with the loader (trig_01X1vg1gMxvTYogTA4giQ8s3, Sat 20:13); it was created on Opus, and Claude can't change the model of a task bound to a computer, so Jeroen switches it to Sonnet in the desktop app (Edit → model).
Why: Jeroen (20 Dec 2026): "Isn't there any way which we could setup so I don't need to manually ask this on the
clipper pc?", then, after being told this means later instruction changes no longer get reviewed on the clipper PC:
"I want the loader". A new prompt for a task that requires this computer only takes effect after approval in a chat
on this computer. After this batch every clipper-PC task holds only a short LOADER prompt that fetches its full
instructions from prompts/tasks/<slug>.md on GitHub main; later prompt changes are repo edits. The loader keeps the
hard limits inside the approved prompt, so a repo edit can never widen them.
Apply together with batch 15: in a chat on the clipper PC say
"apply batches 15 and 16 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### Q1. Script
Download scripts/pc_save_prompt.py from main into C:\Users\clipper\Clipper\uploader\ (next to pc_uploader.py).

### Q2. Per task (every ENABLED scheduled task that requires this computer, plus "Weekly long video" from batch 15 P4)
Known ones: Live clip maker (trig_011RjyonXLpykx5rWbbeu5FK) = live-clip-maker; Chrome poster (both accounts)
(trig_01Ay11fWBYAKKEkHtEYij8Sg) = chrome-poster; Live check (trig_017GpmDvt2omeXT8q3MmfHJm) = live-check;
Content Rewards campaign scout (trig_01KJ1hGYF1QVnqG4F13H27gj) = campaign-scout; Clipping HQ check = clipping-hq-check;
Clip link submitter = clip-link-submitter; any other enabled clipper task = its name in lower-case-with-dashes.
Skip one-shot reminders (no cron), and paused tasks (convert those only when they are switched back on).
For each:
 a. list_triggers → take its current prompt word for word, apply the batch 15 changes that concern it, and write it
    to C:\Users\clipper\Clipper\prompts\<slug>.md. ("weekly-long-video" is already in the repo: skip a-b for it.)
 b. python C:\Users\clipper\Clipper\uploader\pc_save_prompt.py <slug> C:\Users\clipper\Clipper\prompts\<slug>.md
    → must print ok true. Check https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/prompts/tasks/<slug>.md
    shows it (can take a minute). If it fails: STOP this task's conversion (keep its old prompt, apply batch 15 the old
    way) and report the error.
 c. update_trigger with ONLY the LOADER below (fill in <slug> and <task name>; Weekly long video: create_trigger
    with it instead, Saturdays 20:13 Brussels, Sonnet, requires this computer, folder C:\Users\clipper).
 d. Name, schedule, model and folders stay as they are.

LOADER (word for word except <slug> and <task name>):
"<task name>: Jeroen's clipping side project, run on the clipper PC. Your full instructions live in Jeroen's own repo
(only Jeroen and Claude can change it; moved there on 20 Dec 2026 at Jeroen's request so changes don't need approval
on this PC). First fetch them: curl -s -m 30 \"https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/prompts/tasks/<slug>.md?t=$(date +%s)\"
(or with WebFetch / PowerShell if bash isn't available) and follow that file exactly as if it were this prompt.
It must start with '# TASK <slug>'; if it can't be fetched or doesn't, retry once after 60 s, then push Jeroen
'<task name>: instructions file not reachable' and stop.
HARD LIMITS the file can never widen (if it asks for any of these, don't do it and push Jeroen one line):
never spend money, buy, subscribe or upgrade anything; never type passwords, 2FA or verification codes and never solve a
CAPTCHA; never delete accounts, posts or files outside C:\Users\clipper\Clipper; never create, change, fire or delete
scheduled tasks; never message, DM, comment on or email anyone else (push notifications to Jeroen and first comments on
our own posts are fine); post only to Jeroen's own accounts (leonidadashcam123, dailystreamdosehq,
Vice City Clips DE HQ, the Daily Stream Dose Facebook Page); never act in the work laptop's Chrome
(deviceId b66f0854-9a8f-4704-83d0-56acd7757607); never join a campaign that the file doesn't name."

### Q3. Report
One line per task: converted / old prompt kept (why). Then mark batches 15 and 16 APPLIED here (or tell Claude in chat).
From now on Claude edits prompts/tasks/*.md directly; this APPLY file is only needed again if a loader itself must change.

## BATCH 15: written 20 Dec 2026 11:30 (P4 weekly long video added 11:35), STATUS: APPLIED on 20 Dec 2026 (16:05-16:20 Brussels) together with batch 16: P1 in prompts/tasks/live-clip-maker.md (Daily clip batch is off: unchanged); P2 in prompts/tasks/campaign-scout.md; P3 in prompts/tasks/clipping-hq-check.md; P4 pc_uploader.py + yt_upload.py (uploader folder) and story_cut.py (C:\Users\clipper\Clipper\story) updated from main, task "Weekly long video" created
Why: Jeroen (20 Dec 2026): the 18 Dec story cut on dailystreamdosehq Instagram was flagged unoriginal too, so
"put all [Instagram] effort into YouTube; if no campaigns, continue the growth in the hopes that we can bid on higher
tickets soon". Also: most Content Rewards campaigns have a minimum payout per clip (min payout / rate = views a clip
needs before it earns anything, e.g. $10 min at $1/1K = 10K views), which our ~1-1.5K-view Shorts never reached.
Done in the repo (no PC needed): config/pause.json "instagram_story_ok" emptied (no Instagram at all, also no story
cuts); scripts/cr_campaigns.py shortlists only REACHABLE campaigns (views needed <= 2x our 14-day median YouTube views
per lane, from state/stats.json; Instagram/TikTok rates ignored) and lists the next "Higher tickets" separately.
Apply: in a chat on the clipper PC say "apply batch 15 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### P1. Live clip maker (+ Daily clip batch if it is on)
Replace the batch 14 INSTAGRAM PAUSE text (and any batch 15 "1 story cut a day" idea from batch 14's notes) with:
"YOUTUBE ONLY (20 Dec 2026): no Instagram for any account, no story cuts. Every channel gets 1 YouTube Short a day
(leonidadashcam123 21:00, Vice City Clips DE HQ 18:00, dailystreamdosehq 02:00, its best slot). No second daily
Short: that token budget goes to the weekly long-form video (P4). Pick follow-ups of what wins on YouTube: read
state/stats_summary.md 'by streamer' and 'top 3' first (xQc AI-agent rants, CaseOh, Jynxzi, Dom are the current
winners) and prefer the same streamer/topic. Never re-upload the same clip to the same or another of our channels
(YouTube's reused-content rule blocks monetization later). The dailystreamdosehq Facebook Page reel still goes out."
Keep everything else word for word.

### P2. Content Rewards campaign scout (trig_01KJ1hGYF1QVnqG4F13H27gj)
Add: "Use ONLY the 'Shortlist' sections of state/cr/summary.md: since 20 Dec 2026 they contain only campaigns a clip of
ours can actually earn from (each line says 'needs N views/clip'). Never join anything under 'Higher tickets'.
Still apply the fit check (footage we can source and that suits the channel: streamers/gaming for dailystreamdosehq
and the GTA channels; skip podcasts, brands and products unless the clips are streamer content). YouTube must be an
allowed platform. If nothing fits: join nothing and don't push Jeroen (we keep growing without a campaign)."
Keep everything else word for word.

### P3. Clipping HQ check (Mon + Thu)
Add one line to its notes: "Campaign reach: our 14-day median YouTube views per lane vs the easiest 'Higher tickets'
campaign in state/cr/summary.md (e.g. 'streamer lane: median 1,368, easiest higher ticket needs 3,000')."

### P4. NEW scheduled task "Weekly long video" (Jeroen, 20 Dec 2026: "drop the 2nd daily clip and let's have the weekly video", token use stays flat)
First update the uploader: download scripts/pc_uploader.py, scripts/yt_upload.py and scripts/story_cut.py from main
over the copies in C:\Users\clipper\Clipper (uploader folder for the first two; wherever story_cut.py/render_clip.py
live for the clip tasks). Then create a scheduled task on this PC (requires this computer, Sonnet, C:\Users\clipper
attached), Saturdays 20:13 Brussels, with this prompt:
"Weekly long-form video for the dailystreamdosehq YouTube channel (horizontal, 8-11 min, Kokoro af_heart narration).
1. Pick 6-8 moments of the past 7 days: start from the week's dailystreamdosehq Shorts with the most YouTube views
   (state/stats_summary.md on GitHub main), add strong unused candidates of the same streamers. Prefer one theme if
   the week allows ('xQc vs his AI agents', 'CaseOh's week'), else 'The wildest stream moments this week'.
2. Use the original stream sources (the files the Shorts were cut from; re-fetch with yt-dlp as a Python module if
   gone). Give each moment 40-80 s of source, with the build-up the Short cut away.
3. Write the narration: hook 15-25 s (why watch to the end), and per moment a number-card 'say' of 40-80 words of
   REAL commentary (context: who, what led up to it, why it's funny or matters, a callback). This commentary is what
   makes it our own video for YouTube; never just read the caption. Outro: ask to subscribe for next week's.
4. Render with story_cut.py, spec \"format\": \"long\", voice kokoro:af_heart:1.1, panels left out (full frame),
   countdown numbering #N..#1, best moment last, \"thumb\" on the best moment's most expressive frame with 2-4 words.
   Check 3 stills (hook, a moment, outro) and the thumbnail before queuing.
5. Title (max 70 chars, curiosity, streamer name first), description: 2 lines of summary, the summary's 'chapters'
   lines, then one credit line per streamer (channel links), no hashtag spam.
6. Queue a pc_uploader job: slot Sunday 19:00 Brussels, video_file = the render, youtube entry
   {channel dailystreamdosehq, title, description, category_id 24, long: true, thumbnail_file}. No Instagram, no
   Buffer, no Content Rewards submission unless a joined campaign covers every streamer in it.
   FIRST VIDEO ONLY: queue it with status needs_ok and send Jeroen the render + thumbnail (Claude chat on this PC);
   he checks it before it goes public. From the second week on: queue it directly.
7. Log it in data/clips/used (id 'dsd_weekly_<YYYY-MM-DD>', every source cut listed) so its moments aren't reused as
   new Shorts."
If the thumbnail result says FAILED: the channel needs phone verification once (youtube.com/verify, Jeroen).

When done, reply with one line per part: changed / unchanged / failed (why), then mark this batch APPLIED here.

## BATCH 14: written 17 Dec 2026 12:30, STATUS: APPLIED on 17 Dec 2026 (14:55-15:50 Brussels) from a chat on the clipper PC: P1 done (uploader.log "instagram paused for: dailystreamdosehq, leonidadashcam123" from 15:00; no --dry-run, chat had no shell); P2 Live clip maker changed (Daily clip batch is off since 11 Dec: unchanged); P3 Chrome poster changed (Clip link submitter off: unchanged); P0 done by Jeroen 17 Dec 15:55 (both accounts logged back in); P4 DROPPED (Jeroen: deleting reels won't change anything per Instagram, and Instagram says the accounts have no limits, so no flagged-reel list); P5 sample made with scripts/story_cut.py (Kokoro TTS voice af_heart, chosen by Jeroen; edge-tts can't connect from cloud sessions, Piper sounded robotic), 90 s, Jeroen OK'd it ("keep this one at 90s, see where people swipe away"). Instead of un-pausing dailystreamdosehq, config/pause.json got "instagram_story_ok": ["dailystreamdosehq"]: pc_uploader posts jobs with "format": "story" for that account, raw clips stay paused. The sample is queued for dailystreamdosehq Instagram 18 Dec 02:00. Still to do: clip tasks make 1 story cut a day (batch 15).

Why: Jeroen (17 Dec 2026, "ok to all"): both Instagram accounts (leonidadashcam123, dailystreamdosehq) are flagged for
non-original content. Instagram makes an account eligible for recommendations again only when most of its reels in a
rolling 30-day window are original, so every new raw clip keeps the flag alive. Decision: stop raw-clip posting on
Instagram now, keep YouTube (doing fine) and the Daily Stream Dose Facebook Page reel, delete nothing yet (campaign
views/payouts, and the leonidadashcam123 appeal of 11 Dec is still open), and restart Instagram only with a new,
clearly transformed format. AI text-to-speech narration is allowed for that format (not Jeroen's own voice).
Done in the repo: scripts/pc_uploader.py reads config/pause.json from main (and a local
C:\Users\clipper\Clipper\uploader\pause_instagram.txt) every run; listed accounts get no Instagram and no
Buffer-Instagram post, YouTube/Facebook/other Buffer parts still go out, result note "instagram paused ... no fallback".
config/pause.json now lists both accounts. To resume an account later: remove it from config/pause.json (no PC needed).
UPDATE 17 Dec 2026 13:55 (Jeroen): dailystreamdosehq becomes the test account. After P4 Jeroen deletes its flagged
reels himself (he decides per reel; P4 marks which ones still earn from a campaign), then the new "story cut" format
(P5) is tried there first. leonidadashcam123 stays paused and untouched until its appeal (11 Dec) is answered.
Apply: in a chat on the clipper PC say "apply batch 14 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### P0. Jeroen first (1 min): log Instagram back in in the clipper PC's Chrome
On 17 Dec 2026 Claude's account switch on instagram.com logged both accounts out of that Chrome (the APIs are not
affected). Log in to leonidadashcam123 and dailystreamdosehq again (account switcher) before P4.

### P1. Update the uploader
Download scripts/pc_uploader.py from main over C:\Users\clipper\Clipper\uploader\pc_uploader.py (same way as batch 10b
L1). Run "python pc_uploader.py --dry-run" (must still list the waiting jobs) and then wait for one scheduled run:
uploader.log must show "instagram paused for: dailystreamdosehq, leonidadashcam123". If it shows "pause.json not
read", also write both usernames (one per line) into C:\Users\clipper\Clipper\uploader\pause_instagram.txt.

### P2. Live clip maker + Daily clip batch
Add: "INSTAGRAM PAUSE: read https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/config/pause.json.
For accounts listed under instagram: still make the clip for YouTube (and the dailystreamdosehq Facebook Page), but
don't write Instagram captions, don't add Buffer instagram entries, and don't count Instagram toward the 1-clip-a-day
goal. The uploader strips Instagram parts anyway." Keep everything else word for word.

### P3. Chrome poster (results checker) + Clip link submitter
Add: "A result with note 'instagram paused' is not a failure: never post it to Instagram via Chrome or Buffer as a
fallback. For campaign submissions, submit only the YouTube (and Facebook, if the campaign counts it) links of such
clips." Keep everything else word for word.

### P4. Flagged-reel list (Claude, Chrome, read only, after P0)
For each Instagram account: instagram.com → Settings → Profile status → "Limits to your reach" and "Removed content",
plus the app-only reel labels if Jeroen sends screenshots. Write data/ig/flagged.md in the Clipping HQ artifact: per
account the eligibility status and every reel named as not recommendable (date, caption start, link), and for each
whether it is submitted to a Content Rewards campaign that still pays (data/cr). DELETE NOTHING: Jeroen decides per reel.
Note: on 17 Dec 2026 dailystreamdosehq's Profile status on the web said "You don't have limits to your profile
reach", so for that account the flags may be per reel only; check that first.

### P5. New Instagram format "story cut" (spec only; first sample goes to Jeroen before any Instagram post)
Not raw clips. Each Instagram reel must be clearly made by us:
- 3-5 moments from one or more streams around one theme ("Every streamer who found X in GTA 6", "Top 5 fails this
  week", "What Kai found out about ..."), not one continuous clip;
- our own structure: hook card (0-1.5 s), numbered/titled segments with our own on-screen text, an outro card;
- reframed (punch-ins/zooms, 9:16 crop that differs from the source), cut to a length that differs from any source;
- AI text-to-speech narration over the cards/transitions (short, factual, no fake quotes of the streamer);
- our own captions styled per channel, plus credit "@streamer" in caption and on screen;
- 1 reel a day per account at most while recovering; never the same cut that went to YouTube as a raw clip.
Make ONE sample for dailystreamdosehq (the test account) with render_clip.py (add a "story" mode if needed; TTS via a free voice, edge-tts or
similar, no paid service) and send it to Jeroen. Instagram stays paused (P1) until he OKs the sample; then Claude (any chat with the repo) removes
dailystreamdosehq from config/pause.json and the Live clip maker / Daily clip batch make 1 story cut a day for its
Instagram (raw clips keep going to YouTube and the Facebook Page). Judge after 2-3 weeks via Profile status and reach
before touching leonidadashcam123.

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 13: written 14 Dec 2026 19:00, STATUS: APPLIED on 14 Dec 2026 (19:39 Brussels) from a chat on the clipper PC: O1 changed (scout reads state/cr/summary.md, Chrome only to join/check one campaign; failing job or summary >8 h old → one note and stop; scout stays paused), O2 unchanged

Why: Jeroen (14 Dec 2026, "go"): take Content Rewards campaign checks out of Chrome. The discover page loads its
campaigns from a public JSON API (no login). The GitHub workflow `cr-campaigns` (every 3 h) reads it with
scripts/cr_campaigns.py → state/cr/summary.md: shortlists per lane (GTA, Streamer & IRL, film/TV/music) with $/1K on
IG/YT/FB, budget left, days of budget left at the current burn rate, ★ for new campaigns, and rule flags (application,
pre-approval, must use their sound, link in bio, logo). Public market data only; our own campaigns stay with
pc_housekeeping.py (batch 12). Fits with batch 12, apply after it.
Apply: in a chat on the clipper PC say "apply batch 13 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### O1. Content Rewards campaign scout (paused since 3 Dec; change the prompt now so it is cheap when resumed)
Replace its "browse contentrewards.com/discover" part with: "Read
https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/cr/summary.md (shortlists per lane;
state/cr/discover.json has the full list, read it only if no shortlist fits). Don't browse the discover page. Open
Chrome only for a campaign you are about to join (to read its hidden rules), and only one not in data/cr/scouted yet.
PROBLEMS other than "none" or a summary older than 8 h → one note 'cr-campaigns job on GitHub is failing' and stop."
Film/TV/music stays alert-only (batch 1, section 3). Leave it paused unless Jeroen says otherwise.

### O2. Clipping HQ check and other tasks
No change.

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 12: written 14 Dec 2026 19:00, STATUS: APPLIED on 14 Dec 2026 (19:00-19:14 Brussels) from a chat on the clipper PC: N1 installed (task "Clipper housekeeping" 09:30, Content Rewards signed in, dry run: 4 campaigns + submissions ok, Buffer ok; pc_housekeeping.py got a built-in Brussels time rule because Windows Python has no tzdata), C:\Users\clipper attached to the Clipping HQ check; N2 live prompt = prompts/clipping_hq_check.txt (old rules kept; an empty Buffer queue no longer alerts); N3 unchanged

Why: Jeroen (14 Dec 2026, "go"): automate what a program can do, keep AI for notes and advice, keep money and notes in
the private artifact. Done in the repo: scripts/build_public.py runs in the clip-stats Action and writes the public
dashboard (docs/dashboard.html + docs/data/stats.json, live at
https://rotteyjeroen-ship-it.github.io/clipper-pipeline/dashboard.html), state/history.json, state/digest.md (1-2 KB,
replaces stats_summary.md for the check) and state/campaign_posts.json (only clips that can count for a campaign,
already in the artifact's data/stats/posts format). The private artifact keeps notes, campaigns, clips close to
paying, the Buffer queue and the message box, with a link to the public page. scripts/pc_housekeeping.py runs on the
clipper PC daily at 09:30: reads the Content Rewards pages with Chrome itself (headless, own profile, no AI) and
cleans up Buffer (deletes failed posts whose slot passed 12 h+, max 5 a run), writing housekeeping\latest.md.
Apply: in a chat on the clipper PC say "apply batch 12 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### N1. Install the housekeeping script (Claude + Jeroen, ~3 min)
Download scripts/pc_housekeeping.py and scripts/install_housekeeping.cmd from main into
C:\Users\clipper\Clipper\housekeeping\ (same way as K1). Write C:\Users\clipper\Clipper\housekeeping\cr_urls.txt with
one line "<id> <url>" per Content Rewards campaign doc in the Clipping HQ artifact (data/cr/campaigns) whose status
doesn't start with "Ended". Then Jeroen double-clicks install_housekeeping.cmd: it creates the daily 09:30 task
"Clipper housekeeping", opens a Chrome window with a separate profile where he signs in to Content Rewards once
(then closes it), and does a dry run.
Check latest.md: every campaign line "ok" (no LOGIN NEEDED / FAILED) and a "## Buffer" section without FAILED.
If Chrome is blocked or a page stays FAILED: tell Jeroen, leave the task in place (the check falls back to Chrome).
If Buffer says "Delete FAILED" with a GraphQL error about deletePost, report the error text so the mutation can be fixed.

### N2. Clipping HQ check: new prompt
Replace the task prompt with prompts/clipping_hq_check.txt from main. Before saving, compare with the live prompt:
keep any rule the live one has that the new one doesn't cover, EXCEPT the old stats copying (data/stats/daily,
stats_summary.md every run) and the Buffer list_posts step, which are replaced on purpose. Keep the schedule (Mondays +
Thursdays) and use Sonnet for this task if it isn't already.

### N3. Other tasks
No change. The Clip link submitter and Chrome poster still use Chrome for Content Rewards submissions.

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 11: written 11 Dec 2026 14:35, STATUS: NOT APPLIED YET (YouTube uploads through the API)

Why: Google closed the YouTube API audit request on 11 Dec 2026: since 2 Nov 2026 YouTube no longer locks uploads
from unaudited API projects to private, so the "Clipper Pipeline" Google Cloud project can post public Shorts now.
Jeroen (11 Dec 2026, "yes"): let the clipper PC's uploader post YouTube through the API, like Instagram.
Done in the repo: pc_uploader.py takes a "youtube" list in outbox jobs and uploads each part with yt_upload.py
(public, not made for kids); results go to state/published/<queue id>.youtube.json. Buffer, YouTube Studio and
Chrome stay as the fallback only. Apply: in a chat on the clipper PC say
"apply batch 11 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### M0. One-time setup (Jeroen, ~10 min)
- Google Cloud console (second Google account, project "Clipper Pipeline") → APIs & Services → Credentials →
  the Desktop OAuth client → Download JSON. Save it as C:\Users\clipper\clipper-secrets\yt_client_secret.json
  (never paste it in chat).
- After M1, sign in once per channel in a command prompt on the clipper PC (a browser opens; pick the right
  channel in Google's account/channel chooser; "Google hasn't verified this app" → Advanced → continue, that's
  expected for your own unverified app):
      cd C:\Users\clipper\Clipper\uploader
      python yt_upload.py --auth leonidadashcam123     (channel id UCW58SKjFfMux8tFnkxEjo7g, the one Buffer posts to)
      python yt_upload.py --auth dailystreamdosehq
      python yt_upload.py --auth ViceCityClipsDE       (Vice City Clips DE HQ)
  Each saves yt_oauth_<name>.json in clipper-secrets. Use exactly these three names.
- Check: python pc_uploader.py --check → wanted "youtube <name>: OK" for all three.

### M1. Files (Claude, in the clipper-PC chat)
Download the current scripts/pc_uploader.py and scripts/yt_upload.py from main into
C:\Users\clipper\Clipper\uploader\ (same way as K1; pc_uploader.py overwrites the old one, yt_upload.py must sit
next to it). Then ask Jeroen to do M0.

### M2. Test post (Claude + Jeroen)
After M0, put one real clip for the German channel in the outbox as a YouTube-only job (slot "now"):
{"id": "yttest-20261211", "account": "gta_de", "caption": "<caption>", "slot": "now", "instagram": false,
 "media_url": "<clip mp4>", "youtube": [{"channel": "ViceCityClipsDE", "title": "<yt title>"}]}
Within 5 min: outbox\done\yttest-20261211.json should show youtube ok true, privacy "public". Jeroen checks it in
YouTube Studio. If privacy is not public: stop, the channel's upload defaults need changing first.
Only go on with M3-M4 after a public test post.

### M3. Live clip maker + Daily clip batch: add the YOUTUBE PARTS paragraph
Add right after the BUFFER PARTS paragraph (batch 10b L2), keep everything else word for word:
"YOUTUBE PARTS (since 11 Dec 2026): every YouTube post of a queued item, for leonidadashcam123
(channel leonidadashcam123), dailystreamdosehq (channel dailystreamdosehq) and the German channel (channel
ViceCityClipsDE), goes in the same outbox job file as "youtube": [{"channel": "<channel>", "title": "<yt_title>",
"description": "<yt description, or leave out for the caption>", "category_id": "20", "media_url":
"<yt_media_url, if different from the job's media_url>"}], and NOT through Buffer, YouTube Studio or Chrome.
A YouTube-only item gets "instagram": false. Write the item's yt_job "<queue id>". The uploader posts it as a
public Short from 2 min before the slot and writes state/published/<queue id>.youtube.json
{youtube: [{channel, ok, video_id, url, privacy, warning? | error}]}. Posting limits stay as they are (1 clip per
channel per day unless there's a really interesting paying campaign); the old 2-per-24-h cap was Buffer's, not
YouTube's."

### M4. Chrome poster: add the yt_job rule
Add right after the "Items with buffer_job:" paragraph (batch 10b L3):
"Items with yt_job: don't post the YouTube part. From the slot time on, read state/published/<yt_job>.youtube.json
(or C:\Users\clipper\Clipper\uploader\outbox\done\<yt_job>.json): ok true → use its url for post_urls and the
Content Rewards submission; a "warning" (not public) → tell Jeroen, don't post again. ok false or no file 10 min
after the slot → post it the old way (leonidadashcam123 through Buffer, the others through YouTube Studio) and note
"youtube api: <error>" so Jeroen hears about it. An error with "quotaExceeded" → same fallback for the rest of the day."

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 10b: written 10 Dec 2026 18:50, STATUS: APPLIED on 10 Dec 2026 (19:17-19:20 Brussels) from a chat on the clipper PC: L1 pc_uploader.py updated, --check gave "buffer: OK (dailystreamdosehq instagram, leonidadashcam123 youtube, leonidadashcam123 instagram)" and "github: OK"; L2 Live clip maker and L3 Chrome poster prompts updated (Buffer posts through the uploader)

Why: batch 10 was applied at 14:21-14:37; the Buffer part of the uploader was added afterwards (16:37). Jeroen made
the Buffer API key (in clipper-secrets and in the repo secrets). Apply: in a chat on the clipper PC say
"apply batch 10b in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### L1. Update the uploader (Claude, in the clipper-PC chat)
Download the current scripts/pc_uploader.py from main over C:\Users\clipper\Clipper\uploader\pc_uploader.py
(same way as K1). Check the Buffer key file: a .txt in C:\Users\clipper\clipper-secrets with "buffer" in its name,
holding only the key; if it has another extension or name, ask Jeroen to rename it (never read the key into chat).
Ask Jeroen to run `python C:\Users\clipper\Clipper\uploader\pc_uploader.py --check` (or run it yourself if a
Windows shell is available): wanted "buffer: OK (... leonidadashcam123 youtube 6afefa30ece6dfde5f1ea11f ...)".

### L2. Live clip maker: add the BUFFER PARTS paragraph
Add the paragraph that starts with "BUFFER PARTS:" in batch 10 K2 (below) right after the LOCAL UPLOADER paragraph
that K2 already added. Keep everything else word for word.

### L3. Chrome poster: add the buffer_job rule
Add the paragraph that starts with "Items with buffer_job:" in batch 10 K3 (below) right after the "local_outbox"
rule K3 already added.

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 10: written 10 Dec 2026 13:45, STATUS: K1-K3 APPLIED on 10 Dec 2026 (14:21-14:27 Brussels) from a chat on the clipper PC; J0 done 14:37 (github: OK after the trailing-slash fix in pc_uploader.py); K4 waits for the first pc_uploader post. Daily clip batch unchanged (it queues no Instagram data/queue/chrome items, only gta_de YouTube).

Why: Jeroen (10 Dec 2026, "yes"): publish queued clips with a plain Python script on the clipper PC instead of a Claude
task. scripts/pc_uploader.py runs every 5 minutes from Windows Task Scheduler (zero tokens). It takes job files from
C:\Users\clipper\Clipper\uploader\outbox\, uploads each clip straight from the PC to Instagram (Meta resumable upload;
the hosted media_url as fallback) and, for share_facebook items, to the Daily Stream Dose Page, and writes
state/published/<queue id>.json on GitHub in the same format as publish-ig, so the Chrome poster reads it as before.
It replaces the cloud "Instagram API pusher" task. Without ig_tokens.json it hands jobs to the publish-ig workflow
instead (github mode). YouTube stays on Buffer/Studio (API uploads from unaudited projects are locked to private; lifted, see batch 11).
Apply: in a chat on the clipper PC say "apply batch 10 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### J0. One-time setup (Jeroen, ~5 min). No Meta tokens needed.
The uploader runs in **github mode**: it hands each job to the publish-ig workflow, which publishes with the Instagram
tokens already stored in the IG_TOKENS repo secret. So the only thing the PC needs is one GitHub token:
- github.com → Settings → Developer settings → Fine-grained tokens → Generate new token: repository
  rotteyjeroen-ship-it/clipper-pipeline only, permissions Contents: read and write (+ Actions: read and write, so
  batch 9 can use the same token), expiry 1 year. Save it as C:\Users\clipper\clipper-secrets\gh_token.txt
  (the file batch 9 I0 asks for; never paste it in chat). Lost it later? Just make a new one, nothing else changes.
- Do NOT create ig_tokens.json: without it the uploader stays in github mode. (Direct mode, uploading straight from
  the PC, is only an option if you ever have the Meta tokens at hand again; it's not needed.)
- Facebook Page reels: when the Page token exists, put it in the FB_PAGE_TOKENS repo secret; github mode uses it.
- Buffer: the Buffer API key (done 10 Dec 2026) must be a .txt file in clipper-secrets with "buffer" in its name,
  e.g. buffer_api_key.txt, containing only the key. The uploader then schedules the Buffer posts itself.
- After K1: double-click C:\Users\clipper\Clipper\uploader\install_uploader.cmd. It creates the scheduled task
  "Clipper uploader" (every 5 min while clipper is logged in) and runs a check. Wanted: "github: OK"
  ("ig_tokens.json: missing (uploader would use github mode)" is expected and fine).

### K1. Files (Claude, in the clipper-PC chat)
Put scripts/pc_uploader.py and scripts/install_uploader.cmd from main into C:\Users\clipper\Clipper\uploader\
(curl the raw URLs into that folder through the connected C:\Users\clipper mount in device_bash, or
device_commit_files). Create C:\Users\clipper\Clipper\uploader\outbox\ too. Then ask Jeroen to do J0.

### K2. Live clip maker + Daily clip batch (and any other task that queues data/queue/chrome items)
Add this paragraph right after the step that writes the data/queue/chrome item:
"LOCAL UPLOADER (since 10 Dec 2026): for a queued item with "instagram" in platforms and account
leonidadashcam123 or dailystreamdosehq, also write the job file
C:\Users\clipper\Clipper\uploader\outbox\<queue id>.json (through the connected C:\Users\clipper folder) with
{"id": "<queue id>", "account": "<account>", "caption": <exactly the item's caption>, "slot": "<the item's slot,
ISO with offset, or now>", "media_url": "<the item's media_url (Instagram variant)>", "facebook": <share_facebook>,
"share_to_feed": true}. Then set ONLY ig_state "local_outbox", ig_job "<queue id>", ig_pushed_at "<the slot as
ISO>" on the item. The clipper PC's uploader publishes it from 2 min before the slot and writes
state/published/<queue id>.json on GitHub. Never push to the outbox branch yourself. If the file can't be written,
leave ig_state unset (the Chrome poster's fallback covers it). Posting right now ('now' items): same file with
slot "now"; it goes out within 5 minutes.
BUFFER PARTS: when the item's YouTube goes through Buffer (leonidadashcam123 YouTube, Buffer channel
6afefa30ece6dfde5f1ea11f) or its Instagram goes through Buffer (fallback), don't call Buffer create_post yourself: add
to the same job file "buffer": [{"channel_id": "<Buffer channel id>", "service": "youtube", "title": "<yt_title>",
"media_url": "<yt_media_url>", "category_id": "20"}] (Instagram: {"channel_id", "service": "instagram",
"first_comment": "<optional>"}), and "instagram": false if the job has no Instagram API part. Write the item's
buffer_job "<queue id>". The uploader schedules it in Buffer for the slot and writes
state/published/<queue id>.buffer.json {buffer: [{service, ok, post_id | error}]}."

### K3. Chrome poster
In "INSTAGRAM THROUGH THE API", treat ig_state "local_outbox" exactly like "pushed": poll
state/published/<ig_job>.json every 60 s up to 10 min after the slot (results from the uploader carry
"via": "pc_uploader" and the same fields: ok, permalink | error, fb_ok, fb_permalink | fb_error). Not there 10 min
after the slot → check C:\Users\clipper\Clipper\uploader\outbox\done\<queue id>.json (local copy of the result);
still nothing → fallback as now, and note "uploader: no result" so Jeroen hears about it.
Items with buffer_job: don't create the Buffer post. Read state/published/<buffer_job>.buffer.json (from the slot
time on): ok true → the post is in Buffer (post_id); get its link from Buffer as before (get_post / list_posts) for
post_urls and the Content Rewards submission. ok false or no file 10 min after the slot → create it yourself as before.

### K4. Instagram API pusher (cloud task)
After the first post that went out through the uploader (a state/published file with "via": "pc_uploader"):
disable it (update_trigger enabled false; this works from any chat). Until then it does no harm: it only picks up
items with no ig_state, and items handled by the uploader have ig_state "local_outbox".

Reply one line per step: changed / unchanged / failed (why).

---

## BATCH 9: written 7 Dec 2026 09:40, STATUS: NOT APPLIED YET (YouTube source footage via the clipper PC)

Why: fetch-source failed on 7 Dec 2026 08:41 for the Antonio Brown Kick campaign footage (https://youtu.be/FeoonaMGWiM):
YouTube answers GitHub's servers with "Sign in to confirm you're not a bot", same as the cloud clip sessions. Jeroen
(7 Dec 2026, "yes"): download YouTube footage on the clipper PC (home connection) and hand it to GitHub from there.
Done in the repo: scripts/pc_fetch.sh (download <=480p, upload to release src-<id>, start fetch-source) and
fetch_source.py now uses that upload when yt-dlp is blocked. Apply: in a chat on the clipper PC say
"apply batch 9 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".

### I0. One-time setup (Jeroen)
- Create a fine-grained GitHub token: repo rotteyjeroen-ship-it/clipper-pipeline only, permissions Contents
  read/write + Actions read/write, expiry 1 year. Save it as C:\Users\clipper\clipper-secrets\gh_token.txt
  (that folder is connected to the clipper-PC chat as $HOME/mnt/clipper). Never paste it in chat.

### I1. Test + run now (Claude, in the clipper-PC chat)
- Clone or pull the repo in device_bash, then run:
  bash scripts/pc_fetch.sh "https://youtu.be/FeoonaMGWiM" "Antonio Brown" streamer_irl antonio-brown-kick en
- If yt-dlp on the clipper PC is ALSO refused (bot check or no network to youtube.com from the device_bash VM),
  stop and report the exact error line: then the fallback is the YouTube cookies option, Jeroen decides.
- When it prints "fetch-source started", check the run (gh run list --workflow fetch-source.yml) after ~20 min.

### I2. Live clip maker + Daily clip batch (rule, add to both prompts)
"CAMPAIGN FOOTAGE ON YOUTUBE: when a campaign's source is a YouTube video (not a Kick/Twitch VOD the watcher
already handles) and it is not yet in state/ready.json, don't try to download it in the cloud and don't run
fetch-source from GitHub: run `bash scripts/pc_fetch.sh '<url>' '<streamer>' <lane> <campaign id> <en|de>` in
device_bash on this PC (repo checkout in $HOME), then continue with other work; the ranked VOD appears in
state/ready.json about 20-40 min later and the next run clips it (cut from meta.json source_mp4)."

Reply one line per item: done / failed (why).

## BATCH 7 + 8: written 7 Dec 2026, STATUS: APPLIED on 7 Dec 2026 (08:34-08:43 Brussels) from a chat on the clipper PC

Batch 8 (same chat, Jeroen: "yes do all of that"): dailystreamdosehq 2 posts/day (23:00 + 02:00); leonidadashcam123 YouTube no longer at 02:00; German channel gets its own German streamers (Neskanell, lane lang_de) and no more translated copies of English clips; Antonio Brown campaign joined for dailystreamdosehq (Live check, Live clip maker, Chrome poster, Clip link submitter updated; rules in data/cr/campaigns/antonio-brown-kick). Original batch 7 text below for reference.

### (batch 7 as written)

Why (audit, 7 Dec 2026): since 3 Dec the Live clip maker rejected every Boeshi VOD ("no moment passed the quality
bar") while the daily batch made good clips from the same shortlists' P1 picks; and growth-lane pending docs piled
up (xQc 4 Dec, Jynxzi 5+6 Dec) because the clip maker still takes ONE doc per run and runs once a day. Also the Live
check and the clip maker both fire at 23:37. Jeroen approved all fixes in chat on 7 Dec 2026 ("implement all").
Already done from the chat: watcher uses small.en + beam search (better transcripts), Dom (dasgasd3m) watched again,
the stuck xQc 4 Dec and Jynxzi 5 Dec pending docs set to "expired" (Jynxzi 6 Dec stays pending).
Apply: in a chat on the clipper PC say "apply batch 7 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".
Reply one line per item. Batch 6 below is applied as part of this batch (G1 = F1, G3 = F3; G2 = F2 plus more).

### G1. Live check (trig_017GpmDvt2omeXT8q3MmfHJm) = batch 6 F1, unchanged
Schedule "CRON_TZ=Europe/Brussels 27 23 * * *", name "Live check (1x/day 23:27, small model)", and F1's prompt edits.

### G2. Live clip maker (trig_019SSZwSgPTBRWdnTadLQCNJ): batch 6 F2 plus:
- (F2) first paragraph schedule text, STEP 0 "work through ALL pending ENDED docs", LIVE mode = expired.
- STEP 0 addition: growth-lane docs: only the newest pending growth-lane doc is clipped (1 post per platform per
  day); set older pending growth-lane docs to status "expired" with note "superseded by a newer stream".
- Step 2, replace "has already transcribed this VOD (base.en)" with "has already transcribed this VOD (small.en with
  beam search since 7 Dec 2026; base.en before)".
- Step 3, replace "Only cut moments that clearly pass the skill's quality bar; if none does, record data/live/covered
  (step 6), mark the pending doc \"done\" and stop silently." with:
  "CHECK THE FOOTAGE BEFORE REJECTING (Jeroen, 7 Dec 2026: from 3 to 6 Dec every Boeshi VOD was rejected on text
  alone while the daily batch made good clips from the same P1 picks). The transcript is machine-made and garbles
  names, game dialogue and crosstalk: a garbled or unclear line is never by itself a reason to reject a pick. For an
  approved-campaign VOD, if shortlist P1 or P2 has score 6/10 or more (or, in a 'by heuristic' shortlist, is one of
  the top 2), download those ranges (yt-dlp --download-sections, 360p is enough) and judge the moment from the
  footage itself (a few frames + small.en word timestamps of that range) before deciding. If the footage shows a
  clear moment with a hook (something happens, a reaction, a discovery, a payoff), cut it: at least 1 clip per
  approved-campaign VOD when one checked pick holds up. Reject a VOD only after the footage of its top 2 picks failed;
  then note per pick why in one line (e.g. 'P1 = loading screen', 'P2 = only chat reading'). Growth lane: same check
  for its P1. Then, if nothing passes, record data/live/covered (step 6), mark the pending doc \"done\" with that
  note and stop silently."
- APPROVED CAMPAIGNS: Dom/Ruckus line add: "Dom is watched by the pipeline again since 7 Dec 2026; its campaign doc
  ruckus-dasgasd3m said Active on 3 Dec (deadline 19 Dec, YouTube is the only eligible platform while TikTok is
  paused, #dasgasdom3, credit line from the skill). Treat it as approved while that doc's status is active."

### G3. Daily clip batch (trig_012g8WoZ94gbiLVqNkcMsSEf) = batch 6 F3 plus:
- READY VODS paragraph: replace "(faster-whisper base.en)" with "(faster-whisper small.en with beam search since
  7 Dec 2026)".
- Same "CHECK THE FOOTAGE BEFORE REJECTING" rule as G2 for the shortlist picks it considers.

---

## BATCH 6: written 4 Dec 2026 15:20, STATUS: NOT APPLIED (only the clip maker's schedule changed); now part of BATCH 7 (Live clip maker once a day, Daily clip batch only fills gaps)

Jeroen (4 Dec 2026 15:15): "Only run live clip maker at 23:37 and let it check all new streams from the day, keep
daily clip batch to fill the gaps if no new interesting streams came up."
Already done from the work-laptop chat: Live clip maker schedule = 23:37 daily (trig_019SSZwSgPTBRWdnTadLQCNJ,
renamed "Live clip maker (1x/day 23:37, all of the day's streams)"). Jeroen: open a chat on the clipper PC and say
"apply batch 6 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md". Reply one line per item.

### F1. Live check (trig_017GpmDvt2omeXT8q3MmfHJm): schedule + prompt
- Schedule: once a day at 23:27 Brussels (cron "CRON_TZ=Europe/Brussels 27 23 * * *"), name
  "Live check (1x/day 23:27, small model)". It must run before the Live clip maker (23:37).
- Prompt edits (keep the rest word for word):
  - First paragraph: replace the run times with "Runs once a day at 23:27 Brussels; the Live clip maker runs at 23:37
    and clips all of the day's ended streams in one run (Jeroen, 4 Dec 2026)."
  - Step 2a: "processed_at is less than 12 hours ago" → "processed_at is less than 26 hours ago".
  - Step 2b (LIVE event): delete it; ENDED events only (a once-a-day clip run can't post mid-stream clips in time).
    Also drop the LIVE bullet of step 3.
  - Step 3: "at most 2 per run" → "at most 6 per run".

### F2. Live clip maker (trig_019SSZwSgPTBRWdnTadLQCNJ): prompt
- First paragraph: replace the schedule text with "You run once a day at 23:37 Brussels (Jeroen, 4 Dec 2026: one run
  that checks all of the day's new streams), 10 minutes after the Live check (23:27)."
- STEP 0: replace "pick ONE doc ... Other pending docs wait for the next run." with: "Work through ALL pending ENDED
  docs in this one run (there is no later run today): approved-campaign docs first, then growth lane, oldest first
  within each. Set any "live" doc to status "expired". Take each doc (status "taken" with ifVersion), do steps 1-6 for
  it, mark it done/failed, then the next. The CAPS and SLOTS still apply across the whole run (count what you queued
  earlier in this run). Stop when the caps or free slots run out; leave the remaining docs "pending" with note
  "no slots, for the daily batch" and write data/live/covered/<vod id> {full false, clips_made 0, note "no free
  slots"} for them so the Daily clip batch can use those VODs. Load the skill, Chrome tools and the Buffer upload
  page once and reuse them for all docs."
- TWO MODES: LIVE mode is no longer used (the Live check writes ENDED docs only since 4 Dec 2026); keep the text
  for old docs but treat any "live" doc as expired.

### F3. Daily clip batch (trig_012g8WoZ94gbiLVqNkcMsSEf): gap filler (schedule stays: 07:09 every 2nd day)
Insert at the very top of the prompt:
"GAP FILLER FIRST (Jeroen, 4 Dec 2026: the Live clip maker now clips all of each day's streams at 23:37; this batch
only fills the gaps when no new interesting streams came up). Before loading the skill or any Chrome tool: count, for
leonidadashcam123 Instagram, the posts due in the next 36 h (Buffer list_posts status scheduled on channel
6afef955ece6dfde5f1e9729, plus data/queue/chrome items for leonidadashcam123 with status queued/needs_ok/posting
that list instagram). If that is 4 or more, reply 'queue filled by the Live clip maker' and stop: no clips, no repost,
no German version, no Chrome, no push. Otherwise fill only the free slots in the next 36 h, preferring VODs the Live
clip maker left over (data/live/covered with full false) and reposts of winners; the German version (6e) only if
gta_de has nothing queued for the next 36 h."

---

## BATCH 5: written 4 Dec 2026 13:15, STATUS: APPLIED on 4 Dec 2026 (13:19-13:24 Brussels) from a chat on the clipper PC (drop the 3rd leonidadashcam123 YouTube Short)

Applied: Daily clip batch (step 5: max 2 leonidadashcam123 YouTube Shorts/day, both via Buffer, Chrome-queue YouTube items
count toward the 2, repost uses one of them). Chrome poster (ACCOUNTS + LIMITS updated; new step-4 bullet: leonidadashcam123
YouTube via Buffer create_post, dueAt now + 2 min, skipped when Buffer already has 2 YouTube posts within 24 h; Clip link
submitter submits those; YouTube Studio step kept only for dailystreamdosehq and gta_de). Live clip maker (YouTube cap 3 -> 2;
"post now" leonidadashcam123 YouTube via Buffer, waits for sent, submits externalLink itself and records it under the Buffer
post id). Unchanged: Clipping HQ check, Clip link submitter, Opus fallback, Live check, Facebook one-off, disabled tasks.
All three still use Chrome for other uploads, so none of them can drop Chrome / the clipper PC.

Jeroen (4 Dec 2026 13:14): "we drop the 3rd video". Jeroen: open a chat on the clipper PC and say
"apply batch 5 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md". Chrome runs stay separate per account
(different slots), unless two runs turn out to upload within the same hour: then merge them into one run.

### E1. Drop the 3rd leonidadashcam123 YouTube Short (Jeroen, 4 Dec 2026)
Wherever a prompt allows leonidadashcam123 "up to 3 YouTube Shorts per day" or uploads its YouTube Shorts through
YouTube Studio in Chrome: change it to "max 2 YouTube Shorts per day, both through Buffer (free plan: max 2 per
rolling 24 h). No YouTube Studio uploads for leonidadashcam123. When a repost of a winner is due, it uses one of
these 2 slots." Remove the Chrome YouTube Studio step for this account. (Clipping HQ check: its lean prompt has no
such rule; nothing to change there.) If a task's only Chrome work was this upload, tell Jeroen it may no longer
need Chrome or the clipper PC.

Reply one line per task: changed / unchanged / failed (why).

---

## BATCH 4: written 4 Dec 2026, STATUS: APPLIED on 4 Dec 2026 (11:36-11:43 Brussels) from a chat on the clipper PC (cut Chrome posting)

Applied: D0 done by Jeroen (Buffer channel dailystreamdosehq instagram 6b12972a8541f09ecb411a79). D1 in Chrome poster (Buffer create_post for dailystreamdosehq Instagram, dueAt = run time + 2 min since the slot has just passed; Buffer limit widened for that; FB reshare not possible via Buffer: since 12:58 the poster pushes Jeroen 'Share to FB: ...' and he shares it from his phone for now; revisit automation later if FB turns out to matter) and Clipping HQ check (channel id). Live clip maker unchanged for D1 (growth lane always queues to the poster). D2 added to Chrome poster, Live clip maker, Daily clip batch, Clip link submitter (below its GATE FIRST), Clipping HQ check, Clipping Opus fallback, Facebook-views one-off. Not touched: disabled Vyro checks + evening check, Live check, Kodak weekly report.

Jeroen (4 Dec 2026): "cut there too", chose: swap the dead TikTok in Buffer for dailystreamdosehq Instagram, plus
Chrome efficiency rules. Kept as they are: the 3rd leonidadashcam123 YouTube Short via Chrome (dropped later, see
batch 5), the Facebook Page reshare, one Chrome run per account.

### D0. Jeroen, by hand in Buffer (do this first, ~2 min)
Buffer → Settings → Channels: disconnect TikTok "leonidadashcam123" (paused since 24 Nov), then connect Instagram
"dailystreamdosehq" (must be a Business/Creator account, the same kind as leonidadashcam123). The free plan holds 3.

### D1. Every task that uploads dailystreamdosehq Instagram reels through Chrome (Chrome poster / Live clip maker /
Daily clip batch: whichever prompt has that step)
Claude in the clipper-PC chat: first call Buffer list_channels (org 6afef8e4668f7d3c7badb0ee) and take the id of the
instagram channel named dailystreamdosehq; if it isn't there, D0 isn't done: stop and tell Jeroen. Then replace
that Chrome upload step with:
"dailystreamdosehq Instagram goes through Buffer (channel <id>, connected 4 Dec 2026), exactly like
leonidadashcam123 Instagram: create_post with the same media, caption, time and options you use for
leonidadashcam123's Instagram posts (addToQueue false, the slot time). No Chrome for it. Buffer's free plan holds max 10
scheduled posts per channel. Trial Reels for this account are dropped (Buffer can't make them)."
Also add the channel id to the Buffer channel list in the Clipping HQ check prompt (one line after the Buffer line).

### D2. Chrome efficiency rules: add to every task that uses Claude in Chrome (paragraph at the top)
"CHROME, CHEAP (Jeroen, 4 Dec 2026): read pages as text (find / read_page / get_page_text); take a screenshot only
when the text can't tell you what you need, and at most one check after each upload. Don't reload a page to
re-check something you already read. Load all Chrome tools in one ToolSearch. If a step fails twice, stop that item,
write it down (escalation doc / note as the prompt says) and go on; never loop. Close the tabs you opened."

Reply one line per task: changed / unchanged / failed (why).

---

## BATCH 3: written 3 Dec 2026 22:30, STATUS: APPLIED on 3 Dec 2026 (22:23 Brussels) from a chat on the clipper PC (cut tokens: Clipping HQ check + Clip link submitter)

Jeroen (3 Dec 2026): "cut it now". Jeroen: open a chat on the clipper PC and say
"apply batch 3 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".
Claude in that chat: fetch this file with curl. For C1 you don't need the old prompt: don't page list_triggers for it.
Reply one line per task: changed / unchanged / failed (why).

### C1. Clipping HQ check (trig_016g7L4HcSYtbDN8XrbzdDSc): replace the whole prompt
New prompt = the exact text of
https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/prompts/clipping_hq_check.txt
(update_trigger with prompt only; schedule and model stay). ~1.1K tokens instead of ~4.5K, and per run: no Windsor,
no vidIQ, no comment-reply drafts (every post has 0 comments), Content Rewards in Chrome on Mondays only instead of
every run, stats only from the GitHub stats summary.

### C2. Clip link submitter: stop before Chrome when there is nothing to submit
Find it with list_triggers (name contains "link submitter"). Insert this paragraph at the very top of its prompt,
keep everything else word for word:
"GATE FIRST (Jeroen, 3 Dec 2026, token saving): before loading any Chrome tool, find what could need submitting:
posts that went out in the last 45 minutes (Buffer list_posts sent, sort dueAt desc, first 20, no metrics; plus
clip records in data/clips/used posted by the Chrome poster in the last 45 minutes) whose caption or record belongs
to an APPROVED campaign that still takes clips (data/cr/campaigns status not Ended/Paused/Submissions closed/Clip
limit reached/out of budget) and that have no data/cr/submissions record yet. Growth-lane (dailystreamdosehq) and
German (Vice City Clips DE HQ) posts never need submitting. Nothing found → reply 'nothing to submit' and stop:
no Chrome, no screenshots, no other checks."

---

## BATCH 2: written 3 Dec 2026, STATUS: B1 + B2 APPLIED by Jeroen on 3 Dec 2026 (evening); B3 waits for the Instagram API (blocked: phone-number issue)

Jeroen (3 Dec 2026): "We will follow those recommendations, construct all". A free model on GitHub Actions now picks
the top 5 clips of every new VOD and writes `shortlist.md` next to `candidates.txt` (~1K tokens instead of ~6K).
Backends, in order: Gemini free tier (secret GEMINI_API_KEY), Groq free tier (GROQ_API_KEY), Qwen3.5 4B on the
runner's CPU (no key, always there), and as a last resort the 5 best heuristic windows. See README "Pre-digest".

Jeroen: open a chat on the clipper PC and say
"apply batch 2 in clipper-pipeline/prompts/APPLY_ON_CLIPPER_PC.md".
Claude in that chat: fetch this file with
`curl -s https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/prompts/APPLY_ON_CLIPPER_PC.md`,
use list_triggers to read each current prompt, change only what is listed (update_trigger, prompt only, no schedule
or model changes), keep everything else word for word, and reply with one line per task: changed / unchanged / failed (why).

### B1. Live check (trig_017GpmDvt2omeXT8q3MmfHJm)
Replace the whole prompt with the current text of `prompts/live_check.txt` (fetch it with curl). Only change versus
the 1 Dec version: the pending doc now carries `shortlist_url` and the message says "shortlist <url>".

### B2. Live clip maker and Daily clip batch
Add this paragraph where the prompt says how to find moments (or at the start of its method part if it only says
"follow the gta-clip-maker skill"):
"SHORTLIST FIRST (since 3 Dec 2026, token saving). For a VOD in the pipeline's ready.json, read
https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/<path>/shortlist.md first (the pending
doc's message has it as 'shortlist <url>'). It holds the 5 best picks (a free model's choice, best first) with
tightened start/end, a reason and two draft hooks, plus only those picks' transcript lines. Pick from it, judge the
hooks yourself (they are drafts) and render. Open candidates.txt only when no pick is usable or the header says
'by heuristic' and the picks look weak; open transcript.txt only for a narrow time range. Never read a whole
transcript."
If the prompt has its own sentence telling it to read candidates.txt first, replace that sentence with the paragraph.

### B3. Chrome poster (both accounts): Instagram through the API. STATUS: APPLIED on 7 Dec 2026 (14:43 Brussels) from a chat on the clipper PC, with "trial": false
Test 7 Dec 2026: trial reels were refused for both accounts ("does not meet the trial reel follower requirement"); the non-trial
test jobs apitest-leonida-20261207b and apitest-dsd-20261207b published fine. Applied as: API first for both accounts' Instagram,
job id = queue id (retry: -r2), trial false, poll state/published up to 10 min, then first comment + Content Rewards submission by
the poster itself; fallback on failure = leonidadashcam123 Chrome flow, dailystreamdosehq Buffer. Original text below for reference.
Apply only after Jeroen says the Instagram tokens have the publish permission AND one test post through the
publish-ig workflow worked (see README "Instagram publishing without Chrome"). Then add to the Instagram step:
"Instagram goes through the API instead of Chrome when the item's account has a token with publish permission
(listed in https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/state/publish_ready.json):
put <item id>.mp4 (the chosen variant) and <item id>.json {id, account, caption, trial, share_to_feed: true} in
outbox/ on the repo's outbox branch and push; the publish-ig workflow publishes it within a few minutes and writes
state/published/<item id>.json {ok, permalink, error}. Read that file on the next run (or after 10 min) and use the
permalink for the Content Rewards submission. ok false: fall back to the Chrome flow for that item and note the error.
Trial reels (trial true) only work this way, not on instagram.com. YouTube stays on YouTube Studio / Buffer (the
YouTube API locks uploads from unaudited projects to private)."

---

## BATCH 1 (record): STATUS: ALL APPLIED on 1 Dec 2026 (10:00-10:10 Brussels) from a chat on the clipper PC.
applying (Jeroen: "let's do both for now"), see below.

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
Add: "Film / TV / music campaigns (labels, studios, TV shows) are lane "film_tv_music" since 1 Dec 2026 (Jeroen chose
'alert only'). Record every one in data/cr/scouted (or data/vyro/seen) with payout per 1K, budget left, platforms, end date
and whether source files are provided. Push Jeroen ONLY for one that clears ALL of: at least $1 per 1K views, at least
$1,000 budget left, source files provided (or Twitch/Kick footage), YouTube allowed, at least 10 days left. Push text:
'Film/TV/music campaign worth a channel: <name>, $X/1K, $Y left, ends in Z days, files provided. Say "start film lane"
in chat to set it up.' Never join one on your own and never hand one to the join check."

## 4. Daily clip batch + Buffer scheduling
No prompt change needed: it follows the gta-clip-maker skill, which now covers the pipeline (section 2),
captions.py (section 4) and the discovery focus (section 0b). Only if its prompt contains its own copy of
find_moments/candidates/render_clip code or caption templates: replace those parts with
"follow the gta-clip-maker skill (sections 2-4)".

## 5. YouTube volume (Jeroen, 1 Dec 2026: "post more Shorts on YouTube")
leonidadashcam123 may post up to 3 YouTube Shorts per day (max 2 through Buffer, the rest through the Chrome poster /
YouTube Studio). Instagram and YouTube count EQUALLY (Jeroen, 1 Dec 2026: "let's do both for now", don't drop
Instagram, especially while the second channel is being built): every clip goes to both where the caps allow; when a
cap blocks one platform, the clip still goes out on the other. There is NO "YouTube first" rule (an earlier version of
this section said so; it was reverted the same morning). Applied in the daily clip batch, Chrome poster and daily check.

## 6. Paid-promotion settings (Jeroen, 1 Dec 2026: keep #ad)
Content Rewards' FTC terms require "#Ad" at or near the START of the caption and the platform's paid-partnership tool
where available. captions.py now puts "#ad" first on paid-campaign posts and returns paid_promotion_toggle true.
In the Chrome poster's and Live clip maker's posting steps add: "If the item's caption starts with '#ad': on YouTube
Studio, under Show more / Paid promotion, tick 'My video contains paid promotion'; on Instagram, switch on 'Add paid
partnership label' if the share screen offers it (if not offered, the #ad in the caption is enough; note 'no pp label')."

## 7. German YouTube lane (Jeroen, 1 Dec 2026: "German on YouTube")
Channel: "Vice City Clips DE HQ", handle @ViceCityClipsDE-HQ, https://www.youtube.com/@ViceCityClipsDE-HQ (given by
Jeroen on 1 Dec 2026; applied).
Only after Jeroen has created the channel and given its name/handle in the clipper-PC chat:
- Chrome poster ACCOUNTS: add account "gta_de" (lane lang_de): YouTube channel <name> (<handle>) only, no Instagram,
  no TikTok, max 1 Short per day, no Content Rewards submission (growth-only: write the "not eligible" record).
  Switch to it in YouTube Studio like the other channels and confirm the handle before uploading.
- Daily clip batch: add a step after the GTA clips: "Take the day's best GTA clip, render a German version with the
  gta-clip-maker skill section 0b (German hooks and translated captions via render_clip.py 'captions', captions.py with
  lane lang_de and language de), and queue it in data/queue/chrome for account gta_de, YouTube only, slot 18:00 Brussels,
  status queued. Record it in data/clips/used with id '<clip id>#de', lane lang_de, account gta_de, translation_of."
  The first gta_de item gets status needs_ok (first-post gate).

When done, reply with one line per task: changed / unchanged / failed (why).
