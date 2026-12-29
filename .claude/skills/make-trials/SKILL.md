---
name: make-trials
description: Maria's daily trial reels. Turn posted GG videos (Amani's picks, as Instagram links or codes) into trial reels with a new opening, a new hook and a caption, in Trials/, editable in the Video Editor, then post them with post-to-instagram. Use for "make trials", "make a trial from <video/link>", "prep today's trials".
---

# Trial reels (built 2026-12-28)

**Why it exists.** She posts 3 trial reels a day. Trials are shown to non-followers first. Amani picks the candidates, monitors the trials and tells her which to graduate.

The lesson from BuzzFi (an app that auto-posts "slight variations" of her old reels): mirror flips, filters, crops and caption-only changes are duplicates to Instagram and to viewers. **A trial must change the first seconds**: a new hook text and/or a tighter opening. The rest of the video stays as it was.

## Where things are
- `Trials/<code> trialN <topic>/` (her folder, generated) holds one trial each:
  - `<name>_glorious[_vN].mp4`, the file to post;
  - `<code>_caption.txt`;
  - `editor files/`: cut + visuals project, `source.mp4` (what re-cuts render from), voice, proxy.
- `Videos/` is for main videos only.
- The Video Editor lists trials as "🧪 Trial · …". "render my edits for 1218-5 trial1" works as usual.
- Sources:
  - `Videos/<code> …/`, while the main video's folder exists;
  - `~/Desktop/GG_Videos/clean-videos/` (her clean videos; `post.py` adds each main video's newest clean video when it posts it);
  - `~/Desktop/GG_Videos/transcripts/`;
  - `_agent/archive/<code>/` (its projects, glorious list, stickers, `trials.json` = the hooks already used). The archive was backfilled 2026-12-28 from old backups in `_agent/tmp`; those may predate the final cut, and `make_trial.py` only reuses a project whose length matches the clean video.
- Script: `~/vidpolish/.venv/bin/python _agent/make_trial.py SOURCE --hook "..." [--trim S] [--hook-end S] [--topic "..."] [--dry]`.
  - SOURCE is a code, one of her reel links, or a file.
  - About 2 minutes per trial.

## Steps for "make trials" (+ Amani's 3 links or codes)
1. **Resolve each source.** Run `--dry` first: it says which clean video and project it found and which hooks that video has already used.
   - A link is downloaded through the Instagram API and matched to its video by post history or transcript.
   - With no clean video, it falls back to the **posted version**: captions burned in, so captions stay off, and the new hook box covers the top where the old hook was. Check that frame closely: an old hook peeking out under the new box looks bad. If it does, raise `size` or `box` in the hook, or tell her.
2. **Pick the new opening** (one per trial; different from every hook in `trials.json` and from the hook the video was posted with):
   - **The hook text:**
     - first choice: an unused option from the video's `editor files/<code>_glorious_list.txt` (older videos: next to the videos) or the archived project's `hookText.options`;
     - otherwise, write a new one following `.claude/skills/glorious-visuals/hooks.md` (read it). Audience: women 35+.
   - **Tighter opening (`--trim S`)** when the first seconds are slow: a doubled opener ("Feminine energy. Feminine energy is…"), a greeting, a setup sentence. Put S at the quietest point before the kept word. Measure it like `polish.py prof` (20 ms dB around the spot; 1218-5 used 0.68 s, at -49 dB).
   - Don't move a later line to the front yet ("punchline first" isn't supported: the cut pipeline keeps pieces in order).
3. **Make it:** `make_trial.py SOURCE --hook "Line one|*accent*" [--trim S]`.
   - It names the folder and copies the video's visuals: captions with her keywords, accents, B-roll, zooms, stickers, end text.
   - It sets the hook, which ends before the first accent word, and places it (`placehook`).
   - It logs the hook in `trials.json` and renders through `render_edits.py`.
4. **Check by looking:**
   - the contact sheet `~/vp/<name>_g/sheet.jpg`;
   - a strip of the first ~4 s: hook readable, over her head, not covering her face or an accent;
   - the first word starts clean (no clipped sound);
   - loudness matches the original (ebur128 within ~0.5 LU).
5. **Caption:** write `Trials/<name>/<code>_caption.txt` the way the post-to-instagram skill says.
   - First line in the new trial's angle, not the main post's first line.
   - Her ManyChat keyword if the video has one.
6. **Reply once for all three.** Per trial: folder, new hook, what changed in the opening, the caption, and anything to look at.
   - End with: she can edit any of them in the Video Editor (reload; pick "🧪 Trial · …"; Save; "render my edits for <name>"), then "post trials" or "post <name> as trial".

## Posting
- `post.py post "<code> trialN" --trial` (from `~/ai-agent-posting`, see post-to-instagram). It finds `Trials/` folders by that prefix.
- Each trial folder is its own post, so a second trial of the same video isn't blocked as a duplicate.
- "post trials" = post every trial made today that isn't posted yet, one after another, each with its own caption.

## Rules (hers, 2026-12-28)
- She approves every trial before it's posted, and can edit it first.
- Amani decides which trials graduate; Maria does it in the app ("Share to everyone"). Never repost a trial as a main.
- A video may come back as a trial later with a different hook. Case by case while they're testing.
- No thumbnail or cover for trials: the first frame (with the hook) is the cover.
- She deletes `Trials/<name>/` folders herself when done. Nothing in them is needed after posting, because the archive keeps the source.
