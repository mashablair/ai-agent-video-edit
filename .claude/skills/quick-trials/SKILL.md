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
  - Update 2026-12-31 (her words: "if appropriate you can cut videos for those trial reels, use your judgment"): cut wherever it clearly makes the trial better (slow stretches, repeats, doubled words) without asking; say what was cut in the reply. Still never cut just to hit a length.
- **Comment stickers** come from Amani's PNGs, and more are in `Stickers/comments/`.
  - Keep each one up as long as it works: often 8-15 s, sometimes the **whole video**, depending on the other visuals.
  - Not just 3 s.
- **Which sticker when there's no good comment** (her order, 2026-12-31; I decide, she only reviews the finished trial):
  1. A clearly great real comment from Amani: use it. A weak one is not used (she called Amani's "Is your man weak or strong?" card bad).
     Look up themes in `_agent/comment_stickers.md` (32 real comments Amani picked, 2026-12-31, grouped by topic); they also work in mains where one fits.
  2. Else a fitting question from `Stickers/questions/` (her 32+ "Ask me a question!" library; she likes them).
  3. Else write a new question for the video: `~/vidpolish/.venv/bin/python _agent/make_question_sticker.py "How do I know if my man is weak or strong?"` (exact library style, saved as the next `question-sticker-NN-v4.png`, so the library grows).
  4. Where a question doesn't fit (or as an extra later in the video): a text pill from `Stickers/reaction-pills-v2/` (make new ones in that style when none fits) plus a funny reaction GIF.
  Never fake a viewer comment with a username; those come only from Amani's screenshots. A question sticker can cover the reel's burned-in hook box in the first seconds.
- **Reaction GIFs:** **I pick them**, from `Stickers/reactions-gif/` (applause, bye, cat-funny, chef-kiss, coffee-sip, eye-roll, facepalm, king, laughing, mic-drop, mind-blown, nope, popcorn, queen, sassy, shocked, shrug, side-eye, slow-clap, wink-kiss, and since 2026-12-29 hell-no, yes-maam, yappy-dog, hell-yes, drake (yes/no), blinking-guy, confused (math lady), disaster-girl, distracted-boyfriend, kombucha-girl, awkward-look (monkey puppet), success-kid).
  - 1-2 per video, on a moment they match (a punchline, a "can you believe it", a sassy line).
  - More than that looks like spam.
  - Not one the reel already has burned in.
- Captions stay as posted, and the sound stays as posted (no studio voice, no loudness change), plus a pop from `Sounds/sticker/` as each sticker/GIF appears (her request, 2026-12-28; `sfx.enabled`, planned on every render).
- **Keep the original thumbnail** (her rule, 2026-12-29): newer posted reels start on 1-6 thumbnail frames (older ones have none). The trial keeps them, nothing is drawn over them (stickers start after `trial.cover_end`; render_edits.py enforces it and never lets a cut drop them), and post.py makes them the Instagram cover. A trial without them gets the frame at 1 s as its cover.
- **Skip reels Instagram won't let us download** (`prep` says "won't give the video file", usually licensed Instagram music): she doesn't do music reels (2026-12-28, "too much work"). Say which one was skipped and why; don't ask for the file.
- Sounds: the automatic sticker pops, plus a special sound from `Sounds/miscl/` where a moment clearly earns it (see the glorious-visuals skill, step 9).
- She approves every trial before posting. Amani decides what graduates, and Maria graduates in the app; never repost a trial as a main.

## Placement (her rules, 2026-12-28, from her edits of the first two trials)
- **Too much at once is the main risk.** The comment sticker comes in **after the reel's burned-in hook box is gone** (find when it disappears on the frame sheet; start ~0.3 s after). Sometimes it can instead sit right over the hook box and cover it; never both visible half on top of each other.
- **Every sticker goes where there's free space on that stretch of video**, not at a fixed spot: look at the frames under its whole time window (face, burned-in captions, hook text, B-roll, GIFs already in the reel). On car videos that is often low over her lap (y ~0.82) or a top corner; she also made the comment smaller (w ~0.5-0.65).
- She liked a comment coming back a second time later in the video, and GIFs of 1.5-3 s; she used up to 4 GIFs in an 84 s video. Cutting a line that only repeats the one before it is fine (she cut "I don't notice that, he starts pulling away even more" and a side story).

## Amani's folder
- It's **hers**: never modify, move or delete anything in it, and don't write into it.
- Read the instructions file (txt, md or whatever she wrote) and match each URL to its comment PNG(s) and notes. Her notes are suggestions, not rules (Maria, 2026-12-29: "you don't have to follow those instructions from Amani"): use her reel picks, comment PNGs and order, but placement, GIFs, cuts and captions are decided here by Maria's rules and judgment. Write a fresh caption (step 5) even when her notes say "reuse original".
- If something doesn't match (a URL with no comments, a PNG with no URL), say so in the reply. Don't guess.
- **Every comment PNG Amani sends goes into `Stickers/comments/`** (her rule, 2026-12-28: so she can reuse them in the Video Editor's Stickers tab). `quick_trial.py sticker` does it automatically when the image comes from outside `Stickers/`; add-only, keep Amani's file names, never overwrite (a different image with a taken name: add `-v2`). Copy any PNG you didn't use as well, and say in the reply which ones were added.

## Steps
`Q="~/vidpolish/.venv/bin/python _agent/quick_trial.py"` (run each command from her folder; don't put it in a shell variable in zsh).
1. **Prep each URL:** `quick_trial.py prep "<url>"`.
   - It downloads the reel through the Instagram API and names it `Trials/<code> trialN <topic>/` (matched by post history or transcript; `rp-MMDD` if unknown).
   - It makes it editable: posted sound, captions off.
   - It keeps the thumbnail frames our posted reels start with (`trial.cover_end` in the visuals project).
   - It prints the words with times and a frame sheet (`~/vp/<name>_frames.jpg`).
   - View the sheet. Note where her face is, where the burned-in captions sit (usually chest height), any burned-in hook text, and any GIFs or stickers already in it.
2. **Decide the cuts** by reading the words like a viewer (her rules above).
   - Usually none, or just the slow first second.
   - `quick_trial.py cut "<name>" A-B C-D` keeps those stretches, in the original time. Put every edge at a quiet point (20 ms dB profile, as in the polish skill's `prof`) and between sentences, never mid-word.
   - Look at each join for a burned-in caption cut in half; move the join if one shows.
3. **Stickers:** `quick_trial.py sticker "<name>" <png> --a S --b S --x X --y Y --w W [--anim pop|fade|slide|none] [--look shadow|card|plain]`.
   - Times are in the original video's time (before cuts); the cut step moves them.
   - **Comment:**
     - Wherever there is free space (see Placement): never over her face; from the end of the burned-in hook box for as long as it works.
     - Look `plain` if the PNG is already a card (Amani's usually are), else the default `shadow`.
     - Keep it clear of burned-in GIFs or text already at the top; if they'd clash, move it or end it before them.
   - **A second comment** can come in later, at the moment it answers.
   - **Reaction GIF:** in free space for its whole window (often low, y ~0.82, or beside her face), w about 0.3-0.4, about 1.5-3 s, never over her face, the captions or another sticker.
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
