---
name: quick-trials
description: Maria's everyday trial reposts. Amani's folder (reel links, comment PNGs, instructions) dropped in Trials/ becomes trial reels: the posted reel with her comment stickers, 1-2 reaction GIFs and cuts only where clearly needed, for Maria's OK, then posted as trials. Use for "repost trials", "make today's trials", "prep the trials from Amani's folder". The heavier make-trials (new hook, re-render from the clean video) only when she asks for it.
---

# Quick trial reposts (her everyday trial workflow, 2026-12-28)

**What she wants.** Every day Amani picks posted reels that are worth a trial and preps a folder: the reel URLs, comment screenshots (PNG) to use as stickers, and her instructions. Maria drops that folder into `Trials/`. We change each reel **slightly**:
- her comment sticker(s);
- 1-2 reaction GIFs;
- cuts only where the video clearly needs them.

Then Maria approves, or edits in the Video Editor, and they go out as trial reels.

The comment on screen in the first seconds is what makes it a new video, both to viewers ("she's replying to this") and to Instagram's duplicate check.
- Not BuzzFi-style flips, filters or crops.
- No new hook text or captions: the reel's own captions are burned in.

The heavier `make-trials` skill (new hook, re-render from the clean video) is only for when she asks for it.

## Her rules (2026-12-28, don't re-ask)
- **Cuts.**
  - No target length, and never cut just to make it shorter.
  - Short videos are barely cut, if at all.
  - Cut only what clearly hurts it: dead air, a slow opening, a repeated or tangled stretch.
  - If a video clearly needs real shortening to go viral, **propose it and ask her (case by case)**; don't do it unasked.
- **Comment stickers** come from Amani's PNGs, and more are in `Stickers/comments/`.
  - Keep each one up as long as it works: often 8-15 s, sometimes the **whole video**, depending on the other visuals.
  - Not just 3 s.
- **Reaction GIFs:** **I pick them**, from `Stickers/reactions-gif/` (applause, bye, cat-funny, chef-kiss, coffee-sip, eye-roll, facepalm, king, laughing, mic-drop, mind-blown, nope, popcorn, queen, sassy, shocked, shrug, side-eye, slow-clap, wink-kiss).
  - 1-2 per video, on a moment they match (a punchline, a "can you believe it", a sassy line).
  - More than that looks like spam.
  - Not one the reel already has burned in.
- Captions stay as posted, and the sound stays as posted (no studio voice, no loudness change).
- No thumbnail. post.py uses the frame at 1 s as a trial's cover, so the comment is already on screen.
- She approves every trial before posting. Amani decides what graduates, and Maria graduates in the app; never repost a trial as a main.

## Amani's folder
- It's **hers**: never modify, move or delete anything in it, and don't write into it.
- Read the instructions file (txt, md or whatever she wrote) and match each URL to its comment PNG(s) and notes. Amani's notes win over the defaults here.
- If something doesn't match (a URL with no comments, a PNG with no URL), say so in the reply. Don't guess.
- **Every comment PNG Amani sends goes into `Stickers/comments/`** (her rule, 2026-12-28: so she can reuse them in the Video Editor's Stickers tab). `quick_trial.py sticker` does it automatically when the image comes from outside `Stickers/`; add-only, keep Amani's file names, never overwrite (a different image with a taken name: add `-v2`). Copy any PNG you didn't use as well, and say in the reply which ones were added.

## Steps
`Q="~/vidpolish/.venv/bin/python _agent/quick_trial.py"` (run each command from her folder; don't put it in a shell variable in zsh).
1. **Prep each URL:** `quick_trial.py prep "<url>"`.
   - It downloads the reel through the Instagram API and names it `Trials/<code> trialN <topic>/` (matched by post history or transcript; `rp-MMDD` if unknown).
   - It makes it editable: posted sound, captions off.
   - It skips the 3-frame thumbnail cover our posted reels start with.
   - It prints the words with times and a frame sheet (`~/vp/<name>_frames.jpg`).
   - View the sheet. Note where her face is, where the burned-in captions sit (usually chest height), any burned-in hook text, and any GIFs or stickers already in it.
2. **Decide the cuts** by reading the words like a viewer (her rules above).
   - Usually none, or just the slow first second.
   - `quick_trial.py cut "<name>" A-B C-D` keeps those stretches, in the original time. Put every edge at a quiet point (20 ms dB profile, as in the polish skill's `prof`) and between sentences, never mid-word.
   - Look at each join for a burned-in caption cut in half; move the join if one shows.
3. **Stickers:** `quick_trial.py sticker "<name>" <png> --a S --b S --x X --y Y --w W [--anim pop|fade|slide|none] [--look shadow|card|plain]`.
   - Times are in the original video's time (before cuts); the cut step moves them.
   - **Comment:**
     - Usually at the top over her head: x 0.5, y about 0.12-0.16, w 0.8-0.9. It must not cover her eyes; the top of her hair is fine.
     - From 0 s for as long as it works, or the whole video.
     - Look `plain` if the PNG is already a card (Amani's usually are), else the default `shadow`.
     - Keep it clear of burned-in GIFs or text already at the top; if they'd clash, move it or end it before them.
   - **A second comment** can come in later, at the moment it answers.
   - **Reaction GIF:** beside her face (x about 0.8 or 0.2, y about 0.4-0.5, w about 0.3), about 1.5-2.5 s, never over her face or the captions.
   - `quick_trial.py clear "<name>"` starts the placement over.
4. **Render:** `quick_trial.py render "<name>"`.
   - It takes seconds with no cut, about a minute with cuts.
   - Check the frame count OK. Make a strip of the first ~2 s, every sticker's middle and every join, and view it.
   - Loudness must match the source (ebur128 within ~0.5 LU).
5. **Caption:** write `Trials/<name>/<code>_caption.txt` as the post-to-instagram skill says.
   - The first line can riff on the comment ("She said it best: …").
   - Use her ManyChat keyword if the reel has one.
   - Audience: women 35+.
6. **Reply once for the batch.** A table per trial: folder, comment(s) used, GIF(s) with the moment, cuts (or "no cuts"), the caption's first line. Mention anything she should look at, and any shortening you'd propose (ask, don't do).
   - End with: edit any of them in the Video Editor (reload; "🧪 Trial · …"; Stickers and Cut tabs; Save; "render my edits for <name>"), then "post trials".
7. **"post trials":** for each approved trial, `cd ~/ai-agent-posting && /usr/bin/python3 post.py post "<code> trialN" --trial`, one after another. Reply with the links.

## Notes
- A reel posted in the app may be a different edit from our files (xmas-over's posted reel is 30 s; our clean video is 69 s). The quick flow always uses the posted reel, so that's fine.
- Trial folders are hers to delete after posting.
