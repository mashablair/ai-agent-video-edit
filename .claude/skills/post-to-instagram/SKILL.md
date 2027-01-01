---
name: post-to-instagram
description: Post Maria's finished videos to her GG Instagram as a main reel or a trial reel, now or scheduled for a time, on her command, and write the post caption when she gives none. Use for "post <video> to main", "post <video> as trial", "schedule <video> as trial at 14:00", "what's scheduled", "cancel/move <video>", "what did we post".
---

# Post to Instagram (built 2026-12-28)

**What exists on Cloudflare, Meta and this Mac (accounts, IDs, tokens, how to replace or revoke them): `~/ai-agent-posting/SETUP.md`. Read it before touching any of the setup; Maria won't remember these details.**

The poster lives outside this project: `~/ai-agent-posting/` (`post.py`, `README.md`, `config.json`, `history.json`, `logs/post.log`). Run it with the system python:
`cd ~/ai-agent-posting && /usr/bin/python3 post.py ...` (stdlib only; not the vidpolish venv). `$P` below is short for `/usr/bin/python3 post.py` run from that folder; don't put it in a shell variable (zsh doesn't split it).

Her setup (2026-12-28):
- **GG account only** (@masha_blair_goddess).
- **On command only.** She says what to post and when: now (`post`) or at a time she names (`schedule`, built 2026-12-29). **Trial slots (her rule, 2027-01-01): 9:30, 12:15 and 15:30 Eastern**, in that order; when she approves trials without naming times, schedule them into the next free slots (today's if still ahead, else tomorrow's). A time she names wins. Mains: she still gives the time (her later plan is 9:00 Eastern; don't auto-fill that until she says so).
- Route, from Amani's answers (Meta expert, 2026-12-28; file in her Downloads): Instagram API with Instagram Login, app in Development mode, video by public `video_url`.
  - Trials get `trial_params MANUAL` and no `share_to_feed`.
  - Resumable upload is not used, because Meta may ignore the trial setting there and show a trial to everyone.

## Commands
| She says | Run |
|---|---|
| "post 1218-1 to main" | `$P post 1218-1 --main` |
| "post 1218-2 as trial" | `$P post 1218-2 --trial` |
| "schedule 1218-2 as trial at 14:00" | `$P schedule 1218-2 --trial --at 14:00` (Eastern; also `2pm`, `tomorrow 9:00`, `12-30 14:00`) |
| "what's scheduled?" / "did my posts go out?" | `$P queue` |
| "cancel 1218-2" / "move 1218-2 to 15:00" | `$P cancel 1218-2` / `$P move 1218-2 --at 15:00` |
| "what did we post?" | `$P history` |
| "is Instagram connected?" | `$P whoami` (and `$P r2-test` for the upload storage) |

`--dry` checks the video and caption without posting.

**The file:** post.py picks the newest `_glorious[_vN]_cover.mp4` in `Videos/<name>/`, else the newest `_glorious`. With `thumb_offset=0`, the cover frame becomes the reel's thumbnail. A video with neither (clean only) can't be posted: say so.

**Trial to main:** don't repost (Amani's advice; Maria 2026-12-29: her advice is a suggestion, use judgment, and this one holds up). Her answer is "Graduate. Always": a re-upload is a duplicate and gets shown less. There is no API for graduating. She does it in the app (reel → ⋯ → Share to everyone) after her 48-hour, crowd-quality check. post.py refuses a main post of a video already posted as a trial unless `--force`; only use that when she insists after hearing why.

## Captions
- post.py reads `Videos/<name>/<code>_caption.txt`.
- If she gives a caption, save it there exactly as written and post.
- **Trials/SCHEDULED/** (her request, 2026-12-31): scheduling or posting a trial moves its folder to `Trials/SCHEDULED/`; cancel, or a failed post found by sync, moves it back to `Trials/`. post.py finds trials in either place. Once a post is past its time and no failure email came, its folder there is safe for her to delete.
- **Videos/POSTED/** (her request, 2026-12-31): posting or scheduling a main archives it right away (GG_Videos + `_agent/archive/`) and moves its folder to `Videos/POSTED/`; cancel or a failed post moves it back. Everything in POSTED is safe for her to delete.
- **Location:** every post (now and scheduled) is tagged Boca Raton, Florida: `location_id` 105681686132068 in `~/ai-agent-posting/config.json` (from Amani 2026-12-31, tested on an unpublished container). Meta blocks place search for our app, so a new location needs its ID found by hand (instagram.com/explore/locations/<ID>/...). The API can't add a location to a post that is already live.
- If not, write one from `<name>_transcript.txt` and the hook in `editor files/<code>_glorious_list.txt`. Show it to her and post only after she OKs it (only approved captions go out). Write it in her GG voice (she speaks to women 35+, not 40+; but for hashtags use #womenover40, not #womenover35: she finds 35 not popular, 2026-12-29):
  - first line = the hook (it shows before "more"), not word for word the on-screen hook text;
  - 2-5 short lines with the point of the video;
  - CTA with her ManyChat keyword exactly as she uses it (EXIT / CHOOSE / LET GO, or the video's end-text keyword), punctuation outside the quotes: `Comment "CHOOSE" 👇`;
  - 3-5 hashtags at the end (max 30, 2200 characters; post.py checks);
  - soften curse words (f*ck).

## Scheduled posts (built 2026-12-29)
- The Cloudflare Worker **gg-scheduler** (`~/ai-agent-posting/scheduler/`, SETUP.md section 5) posts them, Mac on or off. `schedule` runs the same checks as `post` (caption approved first, duplicate check), uploads the video to R2 `scheduled/<id>.mp4` and writes `jobs/<id>.json`.
- 10 minutes before the time, the Worker has Instagram fetch the video from it; it publishes **once** at the first minute tick at or after the time (within about a minute).
- Up to 7 days ahead. Not started within an hour of its time (Worker down): it fails, nothing posts late. Cancel or move works until it starts publishing.
- A failed or uncertain post emails her Gmail from scheduler@mariablair.com. If she asks what happened: `$P queue` shows the error; post it now or reschedule.
- `queue`, `history`, `post` and `schedule` sync the Worker's results into `history.json` and archive posted mains (same archive as below; it only runs once the Mac syncs, so run `$P queue` when she says a scheduled main went out).
- `--test` runs the whole thing but never publishes (Instagram processes the video; she gets a "test OK" email). Use it after changing the Worker.
- **Key stopped working** (she gets an email with steps; the Worker checks daily too): she makes a new token in the Meta dashboard and says "I have a new Instagram key on my clipboard". Run `pbpaste | /usr/bin/python3 post.py login --ig-id 17841401245698717`: it saves it in the Keychain AND pushes it to the Worker, then `$P whoami` to confirm. Never ask her to paste the key into chat. Then reschedule what failed (`$P queue` shows it).
- After changing `scheduler/src/index.js`: `cd ~/ai-agent-posting/scheduler && npx --yes wrangler@4 deploy`, then one `--test` job a few minutes out.

## After running
- It takes 1-3 minutes: it uploads the video to her private Cloudflare R2 bucket (`r2_bucket` in config.json), gives Instagram a link that expires in 1 hour, waits for processing, deletes the R2 copy, then publishes **once**. `$P r2-test` checks R2 (a tiny file, link and delete).
- It never retries a publish. A failed publish may already have gone out; status `uncertain` means check before posting again.
- A main post archives itself right after publishing (her request, 2026-12-28: she shouldn't have to do these by hand): the posted cover video -> `~/Desktop/GG_Videos/`, the clean video -> `GG_Videos/clean-videos/`, the transcript -> `GG_Videos/transcripts/` (all add-only), projects -> `_agent/archive/<code>/`. Her only step: send Amani the transcript.
- Reply with the link it prints, main/trial, and the caption's first line.
- **First live post** (done 2026-12-28: 1218-5 trial, about 40 s end to end, verified by her). For new kinds of posts (first main reel):
  - make it one trial;
  - ask her to check it shows as a trial (Insights label, not on the grid) and that it didn't go to Facebook;
  - test the ManyChat keyword once with a top-level comment from a second account.

## Limits
- Token (connected 2026-12-28): Meta gave her app Unified Login, so it's a system-user token that never expires, used on graph.facebook.com (`api_host` in config.json); IG user id 17841401245698717. If calls fail with an auth error, she generates a new token in the app's Instagram API setup (2. Generate access tokens) and runs `pbpaste | ... login --ig-id 17841401245698717` (the token can't look up its own account). An Instagram Login token (graph.instagram.com, 60 days) also works and is refreshed automatically.
- 100 API posts per 24 h (`whoami` shows the count).
- Not built yet: Facebook (a separate Facebook Reel per Amani, never trials), TikTok, YouTube.
