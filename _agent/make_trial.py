#!/usr/bin/env python3
"""Make one trial reel (her trial workflow, 2026-12-28): a posted GG video with a new opening, ready to review and edit
in the Video Editor and to post with ~/ai-agent-posting/post.py.

  make_trial.py SOURCE --hook "Text|*accent*" [--trim S] [--hook-end S] [--topic "two words"] [--dry]

SOURCE: a code ("1108-4"), an Instagram reel link (Amani's picks), or a video file.
- The clean video is found in Videos/<code> .../ (newest _clean[_vN]), else ~/Desktop/GG_Videos/clean-videos/.
  A link is matched to its video by post history, else by comparing its words with every saved transcript; when there is no
  clean video, the posted version itself is used (its captions are burned in, so captions stay off; the new hook box covers
  the top of the frame where the old hook was).
- The visuals come from the video's own project (Videos/ or _agent/archive/<code>/) when its length matches the clean video
  (within 0.15 s): captions with her keywords, accents, B-roll, zooms, stickers, end text. Otherwise fresh captions (her
  default style) and no other visuals.
- New: hookText (her pick from the options Claude writes), placed with glorious.py placehook; --trim drops the first S seconds
  (a slow opening); the trial is logged in _agent/archive/<code>/trials.json so the same hook isn't used twice.
Writes Trials/<code> trialN <topic>/ (polish.py repost: stream copy, her sound untouched) and renders it with render_edits.py.
"""
import argparse, difflib, glob, json, os, re, shutil, subprocess, sys, urllib.request, datetime as dt

VID = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AG = f"{VID}/_agent"
PY = os.path.expanduser("~/vidpolish/.venv/bin/python")
GG = os.path.expanduser("~/Desktop/GG_Videos")
POSTER = os.path.expanduser("~/ai-agent-posting")
HOME = os.path.expanduser("~")
LAST = {}
CLEAN_RE = re.compile(r"_clean(?:_v(\d+))?\.mp4$")
J = lambda p: json.load(open(p))


def die(m):
    sys.exit("ERROR: " + m)


def run(*a, quiet=False):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True)
    if r.returncode:
        print(r.stdout[-2000:], r.stderr[-2000:])
        die("failed: " + " ".join(str(x) for x in a[:3]))
    if not quiet:
        print(r.stdout.strip())
    return r.stdout


def dur(path):
    return float(run("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path, quiet=True).strip())


def newest_clean(files):
    c = [(int(m.group(1) or 1), f) for f in files for m in [CLEAN_RE.search(os.path.basename(f))] if m]
    return max(c)[1] if c else None


def norm(t):
    return re.sub(r"[^a-z0-9 ]", "", t.lower()).split()


# ---------------------------------------------------------------- finding the source
def video_dir(code):
    d = [x for x in glob.glob(f"{VID}/Videos/*") if os.path.basename(x).split(" ")[0] == code]
    return d[0] if len(d) == 1 else None


def find_clean(code):
    d = video_dir(code)
    if d:
        f = newest_clean(glob.glob(f"{d}/*_clean*.mp4"))
        if f:
            return f, os.path.basename(d)
    f = newest_clean([g for g in glob.glob(f"{GG}/clean-videos/*.mp4") if re.match(re.escape(code) + r"[ _]", os.path.basename(g))])
    if f:
        stem = re.sub(r"_clean(_v\d+)?\.mp4$", "", os.path.basename(f))
        return f, stem
    return None, None


def find_project(code, clean):
    """The video's visuals project if its length matches the clean video."""
    cands = []
    d = video_dir(code)
    if d:
        cands += glob.glob(f"{d}/editor files/*_broll_project.json")
    cands += glob.glob(f"{AG}/archive/{code}/*_broll_project.json")
    D = dur(clean)
    for p in cands:
        B = J(p)
        if abs(float(B.get("duration") or 0) - D) <= 0.15:
            return p, B
    if cands:
        print(f"  the saved project for {code} is {J(cands[0]).get('duration')} s, the clean video {D:.2f} s: not reusing its visuals")
    return None, None


def transcripts():
    out = {}
    for f in glob.glob(f"{GG}/transcripts/*.txt") + glob.glob(f"{GG}/*_transcript.txt") + glob.glob(f"{VID}/Videos/*/*_transcript*.txt"):
        code = re.sub(r"\.txt$", "", os.path.basename(f).split(" ")[0].split("_")[0])
        out.setdefault(code, open(f, errors="replace").read())
    return out


def match_words(words):
    """Share of the reel's first 40 words found, in order, in a saved transcript (xmas-over's posted reel: 85%, next best 33%)."""
    a = norm(words)[:40]
    sc = sorted(((sum(x.size for x in difflib.SequenceMatcher(None, a, norm(t), autojunk=False).get_matching_blocks()) / max(1, len(a)), c)
                 for c, t in transcripts().items()), reverse=True)
    if not sc:
        return 0, None
    r, c = sc[0]
    if len(sc) > 1 and r - sc[1][0] < 0.25:
        print(f"  transcript match unclear: {c} {r:.0%} vs {sc[1][1]} {sc[1][0]:.0%}")
        return 0, c
    return r, c


def from_link(url):
    """Download her own reel through the Instagram API; return (file, code or None)."""
    sys.path.insert(0, POSTER)
    import post as P
    cfg = P.load_cfg(); tok = P.get_token(cfg)
    sc = re.search(r"/(?:reel|reels|p)/([A-Za-z0-9_-]+)", url)
    if not sc:
        die("can't read the reel id from %s" % url)
    sc = sc.group(1)
    hist = [p for p in P.load_hist()["posts"] if p.get("permalink") and sc in p["permalink"]]
    page = {"fields": "id,permalink,media_type,timestamp,caption", "limit": "50"}
    media, path = None, "%s/media" % cfg["ig_user_id"]
    for _ in range(40):   # up to 2000 posts back
        r = P.api("GET", path, page, tok, cfg)
        media = next((m for m in r.get("data", []) if sc in (m.get("permalink") or "")), None)
        after = r.get("paging", {}).get("cursors", {}).get("after")
        if media or not after or not r.get("paging", {}).get("next"):
            break
        page["after"] = after
    if not media:
        die("reel %s isn't on @%s (or is older than 2000 posts)" % (sc, cfg["ig_username"]))
    global LAST
    LAST = media   # its caption, for trials that reuse the original caption
    mu = P.api("GET", media["id"], {"fields": "media_url"}, tok, cfg).get("media_url")
    if not mu:
        die("Instagram won't give the video file for %s (licensed music?); ask for the file instead" % sc)
    os.makedirs(f"{HOME}/vp/_dl", exist_ok=True)
    f = f"{HOME}/vp/_dl/{sc}.mp4"
    if not os.path.exists(f):
        urllib.request.urlretrieve(mu, f)
    print(f"  downloaded {sc} ({media['timestamp'][:10]})")
    if hist:
        return f, hist[-1]["code"]
    wd = f"{HOME}/vp/_dl/{sc}"
    if not os.path.exists(f"{wd}/words.json"):
        run(PY, f"{AG}/polish.py", "transcribe", f, wd, quiet=True)
    words = " ".join(w["w"] for w in J(f"{wd}/words.json")["words"])
    r, code = match_words(words)
    print(f"  matched by transcript: {code} ({r:.0%}). CHECK it's the same recording: a posted reel can be a different take or edit of the same script" if r >= 0.6 else f"  no saved transcript matches (best {code} {r:.0%})")
    return f, (code if r >= 0.6 else None)


# ---------------------------------------------------------------- the trial
def sentence_end(words, a, lo=2.5, hi=8.0):
    for w in words:
        if w["e"] - a >= lo and re.search(r"[.?!]$", w["w"]):
            return min(w["e"] + 0.25, a + hi)
    return a + 6.0


def trials_log(code):
    p = f"{AG}/archive/{code}/trials.json"
    return p, (J(p) if os.path.exists(p) else [])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("source"); ap.add_argument("--hook", required=True)
    ap.add_argument("--trim", type=float, default=0.0); ap.add_argument("--hook-end", type=float)
    ap.add_argument("--topic"); ap.add_argument("--dry", action="store_true")
    g = ap.parse_args()

    posted_version = False
    if g.source.startswith("http"):
        dl, code = from_link(g.source)
        clean, stem = find_clean(code) if code else (None, None)
        if not clean:
            clean, stem, posted_version = dl, code or "rp-" + dt.date.today().strftime("%m%d"), True
    elif os.path.isfile(g.source):
        clean = os.path.abspath(g.source); code = os.path.basename(clean).split(" ")[0].split("_")[0]
        stem = os.path.splitext(os.path.basename(clean))[0]; posted_version = "_clean" not in clean
    else:
        code = g.source
        clean, stem = find_clean(code)
        if not clean:
            die(f"no clean video for {code} in Videos/ or GG_Videos/clean-videos/; give the reel link instead")
    code = code or stem.split(" ")[0]

    logp, log = trials_log(code)
    used = [t["hook"] for t in log]
    if g.hook in used:
        die(f"{code} already had a trial with this hook ({g.hook!r})")
    n = 1 + max([int(m.group(1)) for d in glob.glob(f"{VID}/Trials/{code} trial*") for m in [re.search(r" trial(\d+)", d)] if m]
                + [t.get("n", 0) for t in log] + [0])
    topic = g.topic or " ".join(stem.split(" ")[1:]) or "trial"
    topic = re.sub(r"[^A-Za-z0-9 -]", "", topic).strip()
    name = f"{code} trial{n} {topic}"
    proj_path, B0 = (None, None) if posted_version else find_project(code, clean)
    print(f"{name}: from {'the POSTED version (captions burned in)' if posted_version else os.path.relpath(clean, os.path.dirname(VID))}"
          f"; visuals {'reused from ' + os.path.basename(proj_path) if proj_path else 'fresh captions' if not posted_version else 'none (captions off)'}"
          f"; trim {g.trim:.2f} s; earlier hooks: {used or 'none'}")
    if g.dry:
        return

    T = f"{VID}/Trials/{name}"
    os.makedirs(T, exist_ok=True)
    run(PY, f"{AG}/polish.py", "repost", clean, name, "Trials", quiet=True)
    ed = f"{T}/editor files"
    CP, BP = f"{ed}/{code}_cut_project.json", f"{ed}/{code}_broll_project.json"
    C, B = J(CP), J(BP)
    # her later re-cuts render from a source kept in editor files (a hard link: no extra space); the folder's _clean.mp4 moves
    # to superseded once a re-cut is delivered
    keep_src = f"{ed}/source.mp4"
    if not os.path.exists(keep_src):
        try: os.link(f"{T}/{name}_clean.mp4", keep_src)
        except OSError: shutil.copy2(f"{T}/{name}_clean.mp4", keep_src)
    C["src"] = os.path.relpath(keep_src, VID)
    D = B["duration"]
    if B0:   # the video's own visuals, moved onto this copy
        keep = {k: v for k, v in B0.items() if k not in ("video", "rendered", "renderedSig", "thumb", "thumbEdit", "thumbRendered", "status", "savedAt", "cutKeep", "repost")}
        B.update(keep); B["repost"] = True; B["captions"]["enabled"] = B0.get("captions", {}).get("enabled", True)
    elif not posted_version:
        cs = J(f"{AG}/caption-style.json")
        B["captions"] = dict(cs, enabled=True, start=0)
        json.dump(B, open(BP, "w"), indent=1)
        run(PY, f"{AG}/glorious.py", "numbers", BP, quiet=True); B = J(BP)
    stk = []
    for st in B.get("stickers", []):   # stickers live in the old video's folder (or the archive): copy the ones still there
        src = st.get("src", ""); full = src if os.path.isabs(src) else os.path.join(VID, src)
        alt = os.path.join(AG, "archive", code, "stickers", os.path.basename(src))
        full = full if os.path.isfile(full) else alt if os.path.isfile(alt) else None
        if not full:
            print("  sticker dropped (image no longer exists):", src); continue
        os.makedirs(f"{ed}/stickers", exist_ok=True); shutil.copy2(full, f"{ed}/stickers/{os.path.basename(full)}")
        stk.append(dict(st, src=os.path.relpath(f"{ed}/stickers/{os.path.basename(full)}", VID)))
    B["stickers"] = stk
    old = B0.get("hookText") if B0 else None
    a = g.trim
    b = g.hook_end if g.hook_end else sentence_end(B["words"], a)
    nxt = [x["a"] for x in B.get("accents", []) if x["a"] > a + 1.0]   # never on top of an accent word
    if nxt and not g.hook_end:
        b = min(b, min(nxt) - 0.15)
    hook = {k: v for k, v in (old or {}).items() if k not in ("text", "a", "b", "options", "place", "auto")}
    hook.update({"enabled": True, "text": g.hook, "a": round(a, 3), "b": round(b, 3),
                 "options": [{"text": g.hook, "why": "trial %d" % n}]})
    hook.setdefault("style", "serif"); hook.setdefault("size", 0.07); hook.setdefault("box", 0.74); hook.setdefault("y", 0.56)
    B["hookText"] = hook
    B["status"] = "edited"; B["trial"] = {"n": n, "of": code, "source": os.path.basename(clean), "posted_version": posted_version}
    if g.trim > 0:
        C["keep"] = [[round(g.trim, 4), round(D, 4)]]; C["status"] = "edited"
    json.dump(C, open(CP, "w"), indent=1); json.dump(B, open(BP, "w"), indent=1)
    run(PY, f"{AG}/glorious.py", "placehook", BP)
    os.makedirs(os.path.dirname(logp), exist_ok=True)
    log.append({"n": n, "name": name, "hook": g.hook, "trim": g.trim, "made": dt.date.today().isoformat(), "source": os.path.basename(clean)})
    json.dump(log, open(logp, "w"), indent=1)
    print(run(PY, f"{AG}/render_edits.py", name, quiet=True)[-1500:])
    print("TRIAL READY:", os.path.relpath(T, VID))


if __name__ == "__main__":
    main()
