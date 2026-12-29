---
name: repurpose-videos
description: Make Maria's older, already-posted videos (dropped in Repurpose/) editable in the Video Editor without processing them, so she can cut them punchier and add stickers (e.g. a comment screenshot) before reposting. Use for "prep my repurpose videos", "prep <video> for reposting", or a video she drops in Repurpose/.
---

# Repurpose: repost an older video (her workflow, 2026-12-21)

She reposts videos that did well on Instagram, with small changes: a sticker (usually a screenshot of a comment) and/or cuts to make it punchier. She drops them in `Repurpose/` (her folder: never modify, move or delete anything in it). Do **not** process them: no cleanup cuts, no studio voice, no captions, hook, B-roll, zooms, sound effects or thumbnail. Just make each one available in the Video Editor.

Her defaults (2026-12-21, don't re-ask):
- The files are the **posted versions** (captions and text already burned in), unless she says otherwise. So the visuals project has captions **off**. If she says a file is an original clean recording, ask whether she wants captions on.
- **No new thumbnail or cover**: she reuses the cover she already has on Instagram. The file to post is `<name>_glorious[_vN].mp4`.
- The sound stays **as posted**: her re-cuts only cut it (12 ms fades at the joins); no noise remover, EQ, compression or loudness change (noise level `asis`).

## Steps ("prep my repurpose videos")
1. **Find the new files**: everything in `Repurpose/` (video files) that no cut project points at yet (`"src"` in `Trials/*/editor files/*_cut_project.json` or `Videos/*/…` is `Repurpose/<file>`). Nothing new: say so.
2. **Name each one.** Code = the file stem made safe and short: spaces to `-`, only letters, digits and `-`, at most ~20 characters (an Instagram download like `SnapInsta.to_AQNxyz...` becomes e.g. `rp-1221-1`, date + number). Name = `<code> repost <topic>`: 2-5 plain words from what she says (transcribe first if needed: the `repost` step does it). Same character rules as every video name (no apostrophes, quotes, colons or slashes).
3. **Prep:** `~/vidpolish/.venv/bin/python _agent/polish.py repost "Repurpose/<file>" "<name>" Trials` (about 10 s per minute of video). Since 2026-12-28 reposts are posted as **trial reels**, so they go in `Trials/<name>/` (the editor lists them as "🧪 Trial"); the ones prepped before then stay in `Videos/`. It writes: `<name>_clean.mp4` (a stream copy, metadata/GPS stripped), the transcript, a cut list note, and `editor files/` (cut project with the posted sound as `voice_asis.wav`, proxy, visuals project with captions off, `"repost": true`, no visuals).
4. **Look** at one frame of each clean video (note burned-in captions and where they sit, so stickers can avoid them) and reply briefly: a table of the videos ready in the Video Editor (name, length), and how to use them: open `Editors/Video Editor.html` (reload), pick the video, cut in the Cut tab, add stickers in the Stickers tab (⌘V pastes a screenshot), Save, then "render my edits for <name>".

## "Render my edits for <name>" on a repost
The usual `_agent/render_edits.py <name>`. For a repost it renders her cuts with the posted sound (no loudnorm), her stickers, no captions or sound effects, delivers `<name>_glorious[_vN].mp4`, makes no cover (says so) and writes no usage-log line unless she added B-roll. Check the contact sheet and that the sound level matches the source (ebur128 `I:` within ~0.5 LU). Captions she sees are the burned-in ones: a cut can leave half a burned-in caption on screen for a moment at a join; mention any join where that shows.

## Posting (2026-12-28)
A repost goes out as a **trial**: write `<code>_caption.txt` (her original caption unless she says otherwise; she or Amani may add a ManyChat line), show it to her, and on "post <name> as trial" run `cd ~/ai-agent-posting && /usr/bin/python3 post.py post "<name>" --trial`. Sticker placement follows the quick-trials skill (comment after the burned-in hook box is gone, everything in free space). After posting she deletes the folder; nothing in it is needed again.
