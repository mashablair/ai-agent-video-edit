---
name: "video-posted"
description: "Clean up after Maria posts a video and deletes its Videos/<name>/ folder: remove every leftover copy, list file and work dir for it on the agent's side. Use for \"posted <video>\", \"I posted <video>\", \"done with <video>\" or \"clean up posted videos\"."
---

# Video posted: clean up its leftovers (her command, 2026-11-19)

She says "posted 1108-7" (or "posted", for every video she has deleted). She deletes `Videos/<name>/` herself (archived first, step 0); this removes what's left on our side. Trial folders (`Trials/`) are hers to delete too; the prune keeps their old copies while either folder of that code exists.

0. **Archive first** (since 2026-12-28, for trial reels): if `Videos/<name>/` still exists, run `cd ~/ai-agent-posting && /usr/bin/python3 post.py archive "<code>"`. It copies the newest clean video to `~/Desktop/GG_Videos/clean-videos/`, the transcript to `GG_Videos/transcripts/` (her folders, add-only, nothing overwritten), and the projects, glorious list and stickers to `_agent/archive/<code>/`. A main video posted through post.py was archived already, and running it again is harmless. If the folder is already gone and `_agent/archive/<code>/archive.json` doesn't exist, say so: trials of that video will need its reel link.
1. Check the folder is really gone (`ls Videos`). If it still exists, tell her it's archived and she can delete it; never delete her folder yourself.
2. Run `~/vidpolish/.venv/bin/python _agent/render_edits.py --prune`. For every video whose folder is gone it deletes the superseded videos and list files in `_agent/tmp/superseded/` and its `~/vp/` work dirs (for videos still there it keeps only the newest old copy of each).
3. **Keep** its usage-log line in `~/Desktop/b-roll collection/_catalog/CATALOG.md`: it blocks reusing the same clips next time and tells "process my new videos" it was posted. Never touch her raw file in `Drop raw videos here/` (she clears that herself).
4. Reply in 2-3 lines: what was deleted (and roughly how much space), what was kept, and the next video to post.
