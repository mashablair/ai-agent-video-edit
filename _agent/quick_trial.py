#!/usr/bin/env python3
"""Quick trial reposts (her everyday trial workflow, 2026-12-28): a posted reel, slightly changed: Amani's comment
screenshots as stickers, 1-2 reaction GIFs, cuts only where the video clearly needs them. Captions stay as posted (burned in).

  quick_trial.py prep URL_OR_FILE [--topic "two words"]   -> Trials/<code> trialN <topic>/ (posted sound, captions off),
                                                             prints the words with times and makes a frame sheet to look at
  quick_trial.py sticker NAME IMAGE --a S --b S --x X --y Y --w W [--anim pop|fade|slide|none] [--look shadow|card|plain]
                                                             (times in the ORIGINAL video's time; copies the image into the trial)
  quick_trial.py cut NAME A-B [A-B ...]                     -> keep only these stretches (original time), at quiet points
  quick_trial.py clear NAME                                  -> remove all stickers (start the placement over)
  quick_trial.py render NAME                                 -> render_edits.py (cuts + stickers), contact sheet
NAME = the trial folder or its prefix ("1218-5 trial2").
"""
import argparse, glob, json, os, re, shutil, subprocess, sys, datetime as dt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import make_trial as MT

VID, AG, PY = MT.VID, MT.AG, MT.PY
J = MT.J


def trial_dir(name):
    d = [x for x in glob.glob(f"{VID}/Trials/*") if os.path.isdir(f"{x}/editor files")
         and (os.path.basename(x) == name or os.path.basename(x).startswith(name + " "))]
    if len(d) != 1:
        sys.exit(f"ERROR: no single trial folder for {name!r}: {[os.path.basename(x) for x in d]}")
    return d[0]


def cover_end(path):
    """End (s) of the thumbnail frames a posted reel starts with: a scene jump in the first 0.4 s, else None."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-t", "0.4", "-i", path, "-vf", "select='gte(scene,0)',metadata=print:file=-",
                        "-an", "-f", "null", "-"], capture_output=True, text=True).stdout
    jumps = [float(t) for t, sc in re.findall(r"pts_time:([0-9.]+)\s+lavfi.scene_score=([0-9.]+)", r) if float(sc) > 0.15]
    return round(max(jumps), 4) if jumps else None


def projects(T):
    code = os.path.basename(T).split(" ")[0]
    return f"{T}/editor files/{code}_cut_project.json", f"{T}/editor files/{code}_broll_project.json"


def prep(g):
    if g.source.startswith("http"):
        src, code = MT.from_link(g.source)
    else:
        src, code = os.path.abspath(g.source), None
    stem = None
    if code:
        f, stem = MT.find_clean(code)
    code = code or "rp-" + dt.date.today().strftime("%m%d")
    logp, log = MT.trials_log(code)
    n = 1 + max([int(m.group(1)) for d in glob.glob(f"{VID}/Trials/{code} trial*") + glob.glob(f"{VID}/Trials/*/{code} trial*") for m in [re.search(r" trial(\d+)", d)] if m]
                + [t.get("n", 0) for t in log] + [0])
    topic = g.topic or (" ".join(stem.split(" ")[1:]) if stem else "repost")
    topic = re.sub(r"[^A-Za-z0-9 -]", "", topic).strip() or "repost"
    name = f"{code} trial{n} {topic}"
    T = f"{VID}/Trials/{name}"
    os.makedirs(T, exist_ok=True)
    MT.run(PY, f"{AG}/polish.py", "repost", src, name, "Trials", quiet=True)
    CP, BP = projects(T)
    C, B = J(CP), J(BP)
    keep_src = f"{T}/editor files/source.mp4"
    if not os.path.exists(keep_src):
        try: os.link(f"{T}/{name}_clean.mp4", keep_src)
        except OSError: shutil.copy2(f"{T}/{name}_clean.mp4", keep_src)
    C["src"] = os.path.relpath(keep_src, VID)
    B["trial"] = {"n": n, "of": code, "kind": "quick", "source": g.source}
    # reels we posted start on a short thumbnail cover (cover.py; 1-6 frames after Instagram's re-encode; older reels have none).
    # Her rule (2026-12-29): keep it, so the trial starts on the original thumbnail and post.py makes it the cover.
    c = cover_end(keep_src)
    if c:
        B["trial"]["cover_end"] = c
        print(f"  starts on the original thumbnail (0-{c:.3f} s): kept as the cover; stickers start after it")
    json.dump(C, open(CP, "w"), indent=1); json.dump(B, open(BP, "w"), indent=1)
    log.append({"n": n, "name": name, "kind": "quick", "source": g.source, "made": dt.date.today().isoformat()})
    os.makedirs(os.path.dirname(logp), exist_ok=True); json.dump(log, open(logp, "w"), indent=1)
    D = B["duration"]
    if getattr(MT, "LAST", {}).get("caption"):
        open(f"{T}/original_caption.txt", "w").write(MT.LAST["caption"].strip() + "\n")
        print("original caption saved: original_caption.txt (first line: %s)" % MT.LAST["caption"].strip().splitlines()[0][:90])
    print(f"TRIAL: {name}  ({D:.1f} s)")
    print("words:", " ".join(f"{w['w']}@{w['s']:.2f}" for w in B["words"]))
    sheet = f"{os.path.expanduser('~')}/vp/{name}_frames.jpg"
    step = 2 if D <= 60 else 3
    MT.run("ffmpeg", "-v", "error", "-y", "-i", f"{T}/{name}_clean.mp4", "-vf",
           f"fps=1/{step},scale=216:-1,drawtext=text='%{{pts\\:hms}}':x=4:y=4:fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.5,tile=8x{int(D / step / 8) + 1}",
           "-frames:v", "1", sheet, quiet=True)
    print("frames:", sheet)


def sticker(g):
    from PIL import Image
    T = trial_dir(g.name); CP, BP = projects(T); B = J(BP)
    img = os.path.abspath(g.image)
    with Image.open(img) as im:
        ar = round(im.height / im.width, 4)
    lib = f"{VID}/Stickers"
    if not img.startswith(lib + "/") and not img.lower().endswith(".gif"):
        # her rule (2026-12-28): every comment sticker Amani sends goes into her library too (add-only, never overwrite)
        keep = f"{lib}/comments/{os.path.basename(img)}"
        if not os.path.exists(keep):
            shutil.copy2(img, keep); print(f"  added to her library: Stickers/comments/{os.path.basename(img)}")
    sd = f"{T}/editor files/stickers"; os.makedirs(sd, exist_ok=True)
    dst = f"{sd}/{os.path.basename(img)}"
    if not os.path.exists(dst):
        shutil.copy2(img, dst)
    D = B["duration"]
    cv = (B.get("trial") or {}).get("cover_end") or 0
    st = {"src": os.path.relpath(dst, VID), "a": round(max(cv, g.a), 3), "b": round(min(D, g.b), 3), "x": g.x, "y": g.y, "w": g.w,
          "ar": ar, "anim": g.anim, "look": g.look, "caps": "stay"}
    B.setdefault("stickers", []).append(st); B["status"] = "edited"
    json.dump(B, open(BP, "w"), indent=1)
    top, bot = g.y - g.w * ar * 9 / 32, g.y + g.w * ar * 9 / 32   # height as a fraction of a 9:16 frame
    print(f"sticker {os.path.basename(img)} {st['a']}-{st['b']} s, centre ({g.x},{g.y}), spans y {top:.2f}-{bot:.2f}")


def clear(g):
    T = trial_dir(g.name); CP, BP = projects(T); B = J(BP); B["stickers"] = []; json.dump(B, open(BP, "w"), indent=1); print("stickers cleared")


def cut(g):
    T = trial_dir(g.name); CP, BP = projects(T); C = J(CP)
    keep = []
    for r in g.ranges:
        a, b = (float(x) for x in r.split("-"))
        keep.append([round(a, 4), round(b, 4)])
    keep.sort()
    cv = (J(BP).get("trial") or {}).get("cover_end")
    if cv and keep[0][0] > 0:   # the thumbnail frames always stay
        if keep[0][0] <= cv + 0.02: keep[0][0] = 0
        else: keep.insert(0, [0, cv])
    C["keep"] = keep; C["status"] = "edited"
    json.dump(C, open(CP, "w"), indent=1)
    print(f"keep {len(keep)} pieces, {sum(b - a for a, b in keep):.2f} s of {J(BP)['duration']:.2f} s")


def render(g):
    T = trial_dir(g.name)
    print(MT.run(PY, f"{AG}/render_edits.py", os.path.basename(T), quiet=True)[-1800:])


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("prep"); s.add_argument("source"); s.add_argument("--topic"); s.set_defaults(f=prep)
    s = sub.add_parser("sticker"); s.add_argument("name"); s.add_argument("image")
    for k, d in (("--a", 0.0), ("--b", 4.0), ("--x", 0.5), ("--y", 0.3), ("--w", 0.8)):
        s.add_argument(k, type=float, default=d)
    s.add_argument("--anim", default="pop"); s.add_argument("--look", default="shadow"); s.set_defaults(f=sticker)
    s = sub.add_parser("cut"); s.add_argument("name"); s.add_argument("ranges", nargs="+"); s.set_defaults(f=cut)
    s = sub.add_parser("clear"); s.add_argument("name"); s.set_defaults(f=clear)
    s = sub.add_parser("render"); s.add_argument("name"); s.set_defaults(f=render)
    g = ap.parse_args(); g.f(g)


if __name__ == "__main__":
    main()
