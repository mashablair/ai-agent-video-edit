#!/usr/bin/env python3
"""Glorious Goddess thumbnail maker (step 3 of the pipeline).
usage: thumbnail.py NAME --headline "He just didn't *choose* you 🙄" [--n 3] [--at SEC ...] [--sticker 🤨] [--bang]
  NAME = a folder in Videos/ (uses the newest Videos/NAME/NAME_clean[_vN].mp4); a video path also works (then --out DIR).
  *words* = blush italic accent; "|" forces a line break (otherwise lines are balanced automatically, at most 3).
  --sticker EMOJI = a big emoji in the box's empty step corner; --bang = an oversized red ❗ after the last word, poking out of the box
  (emoji stickers, experiment from her own edit of a thumbnail, 2026-11-19).
  Writes Videos/NAME/CODE_thumb_1..3.jpg (CODE = NAME up to the first space, e.g. 1108-4) at the video's own resolution (next set _v2, _v3; never overwrites),
  CODE_thumb_list.txt, and a side-by-side check image in ~/vp/NAME/thumb_compare.jpg.
Look (approved 2026-11-08, from a GPT render she liked): her face big with the whole head in frame, crisp warm grade,
huge DM Serif Display in cream with the accent in blush italic, inside a stepped dark box low in the frame."""
import argparse, json, os, re, subprocess, sys, urllib.request
import numpy as np, cv2, onnxruntime as ort
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))            # .../AI agent video edit/_agent
ROOT = os.path.dirname(HERE)
_FILES = {"rvm.onnx": "rvm_mobilenetv3_fp32.onnx", "yunet.onnx": "face_detection_yunet_2023mar.onnx"}
def A(n):
    if n.endswith(".ttf"): return os.path.join(HERE, "fonts", n)
    if n.startswith("emoji"): return os.path.join(HERE, "thumb-emoji", n[len("emoji"):].lstrip("/"))
    return os.path.join(HERE, _FILES.get(n, n))
W, H = 1080, 1920; K = 1.0                                     # set per video in main(): its own resolution, K = W/1080
CREAM = (250, 240, 226); BLUSH = (240, 178, 176); BOX = (38, 28, 24); BOX_ALPHA = 0.74
def safe(): return int(H * 0.125), int(H * 0.875)              # the IG grid shows the centre 3:4 crop; keep text inside

def run(cmd): return subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
def duration(v): return float(run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",v]))
def size(v): return [int(x) for x in run(["ffprobe","-v","error","-select_streams","v","-show_entries","stream=width,height","-of","csv=p=0",v]).split(",")[:2]]
def grab(v, t, w=None):
    p = subprocess.run(["ffmpeg","-v","error","-ss",f"{t:.3f}","-i",v,"-frames:v","1"]+(["-vf",f"scale={w}:-2"] if w else [])+["-f","image2pipe","-vcodec","png","-"], capture_output=True, check=True).stdout
    return cv2.imdecode(np.frombuffer(p, np.uint8), cv2.IMREAD_COLOR)

# ---------- 1. pick frames: a smile with eyes on the camera (her pick, 2026-11-08) ----------
def score_frames(v, step=0.4):
    """Per frame: mouth darkness (open mid-word), visible teeth, mouth-corner height (corners up = smile), eyes open, facing camera, sharpness.
    Calibrated on frames she and Claude judged in 1108-2/1108-4: smiles and calm looks had dark<=0.21 and corners at 0.38-0.44,
    talking/shouting/pucker dark>=0.29 and corners 0.47-0.61; closed eyes ~25% under the video's typical eye contrast."""
    d = duration(v); det = cv2.FaceDetectorYN.create(A("yunet.onnx"), "", (540, 960), 0.7)
    raw = subprocess.run(["ffmpeg","-v","error","-i",v,"-vf",f"fps={1/step},scale=540:960","-f","rawvideo","-pix_fmt","bgr24","-"], capture_output=True, check=True).stdout
    fr = np.frombuffer(raw, np.uint8).reshape(-1, 960, 540, 3); rows = []
    for i, f in enumerate(fr):
        t = i*step
        if t < 1.0 or t > d-1.5: continue
        _, faces = det.detect(f)
        if faces is None: continue
        x,y,w,h = faces[0][:4]; L = faces[0][4:14].reshape(5,2); g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        ed = np.linalg.norm(L[1]-L[0]); fx = g[max(0,int(y)):int(y+h), max(0,int(x)):int(x+w)]
        if not fx.size: continue
        r = max(3,int(ed*0.22)); eyes = [g[int(p[1])-r:int(p[1])+r, int(p[0])-r:int(p[0])+r] for p in L[:2]]
        mx0,mx1 = sorted([int(L[3][0]),int(L[4][0])]); my = int((L[3][1]+L[4][1])/2); m = g[my-int(ed*.15):my+int(ed*.2), mx0:mx1]
        rows.append(dict(t=t, conf=float(faces[0][14]), eye=float(np.mean([e.std() for e in eyes if e.size])),
            sharp=float(cv2.Laplacian(fx, cv2.CV_64F).var()),
            dark=float((m < np.percentile(fx,12)).mean()) if m.size else 1, teeth=float((m > np.percentile(fx,80)).mean()) if m.size else 0,
            lift=float(((L[3][1]+L[4][1])/2-L[2][1])/ed), sym=float(abs((L[2][0]-L[0][0])-(L[1][0]-L[2][0]))/ed)))
    if not rows: sys.exit("no face found")
    med = {k: float(np.median([r[k] for r in rows])) for k in ("eye","sharp","teeth","lift")}
    for r in rows:
        r["score"] = (6*(r["teeth"]-med["teeth"]) - 6*(r["lift"]-med["lift"]) - 10*max(0, r["dark"]-0.21)
                      - (4 if r["eye"] < 0.82*med["eye"] else 0) - 2*r["sym"] + 0.5*min(r["sharp"]/med["sharp"], 1.5) + r["conf"])
    return rows

def pick(rows, n, gap=4.0):
    out = []
    for r in sorted(rows, key=lambda r: -r["score"]):
        if all(abs(r["t"]-o["t"]) >= gap for o in out): out.append(r)
        if len(out) == n: break
    return out

# ---------- 2. cut-out (Robust Video Matting) ----------
_sess = None
def matte(v, t):
    global _sess
    _sess = _sess or ort.InferenceSession(A("rvm.onnx"), providers=["CPUExecutionProvider"])
    rec = [np.zeros((1,1,1,1), np.float32)]*4; ds = np.array([0.25], np.float32); pha = None
    for tt in [max(0,t-1.2+i*0.2) for i in range(6)] + [t]:      # warm up the recurrent state
        f = grab(v, tt, 1080); src = (f[:,:,::-1].astype(np.float32)/255).transpose(2,0,1)[None]
        fgr, pha, *rec = _sess.run(None, {"src":src,"r1i":rec[0],"r2i":rec[1],"r3i":rec[2],"r4i":rec[3],"downsample_ratio":ds})
    return pha[0,0]

# ---------- 3. frame: big face, whole head in frame, crisp grade ----------
def framed(v, t, facew=0.42, facey=0.27):
    """Her frame cropped so the face is ~42% of the width with the eyes in the upper third, zooming out only
    as far as needed to keep the top of her head in frame (no invented headroom). Returns frame, alpha (at W x H)."""
    hi = grab(v, t); a = cv2.resize(matte(v, t), (hi.shape[1], hi.shape[0]))
    sc = hi.shape[1]/540; det = cv2.FaceDetectorYN.create(A("yunet.onnx"), "", (540, int(hi.shape[0]/sc)), 0.6)   # same scale as the scorer:
    _, fc = det.detect(cv2.resize(hi, (540, int(hi.shape[0]/sc))))       # at full size it once took a patch of hair for a face
    if fc is None: sys.exit(f"no face at {t:.1f}s")
    fx,fy,fw,fh = max(fc, key=lambda f: f[2]*f[3])[:4]*sc                 # her face = the biggest one
    Z = min(1.8, max(1.0, facew*hi.shape[1]/fw)); cx, cy = fx+fw/2, fy+fh/2
    top = int(np.argmax(a[:, int(fx):int(fx+fw)].max(1) > 0.5))         # top of her hair, from the cut-out
    while True:
        cw, ch = hi.shape[1]/Z, hi.shape[0]/Z; y0 = max(0, min(cy-facey*ch, top-0.035*ch))
        if top-y0 >= 0.03*ch or Z <= 1.0: break
        Z = max(1.0, Z-0.03)
    x0 = min(max(0, cx-0.5*cw), hi.shape[1]-cw); y0 = min(y0, hi.shape[0]-ch)
    M = lambda im: cv2.resize(im[int(y0):int(y0+ch), int(x0):int(x0+cw)], (W, H), interpolation=cv2.INTER_LANCZOS4)
    return M(hi), M(a)

def crisp(x):   # clean and warm, a touch of contrast and colour (replaced the hazy cream wash, 2026-11-08)
    x = x.astype(np.float32)/255*np.array([0.96,1.0,1.04]); x = 0.5+(x-0.5)*1.10
    hsv = cv2.cvtColor(np.clip(x*255,0,255).astype(np.uint8), cv2.COLOR_BGR2HSV).astype(np.float32); hsv[...,1] *= 1.08
    return cv2.cvtColor(np.clip(hsv,0,255).astype(np.uint8), cv2.COLOR_HSV2BGR).astype(np.float32)

def base(frame, a):   # she stays sharp; the background gets a soft blur so she pops
    a3 = cv2.GaussianBlur(a, (0,0), 1.2*K)[...,None]; p = crisp(frame)
    return p*a3 + cv2.GaussianBlur(p, (0,0), 5*K)*0.97*(1-a3)

# ---------- 4. headline: DM Serif Display in a stepped box ----------
def fonts(s): return (ImageFont.truetype(A("DMSerifDisplay-Regular.ttf"), s), ImageFont.truetype(A("DMSerifDisplay-Italic.ttf"), int(s*1.12)))
EMO = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
APPLE = "/System/Library/Fonts/Apple Color Emoji.ttc"
def emoji_img(ch, px):
    """Apple's emoji (what her viewers see on iPhone, crisp at 160 px); Twemoji PNG as the fallback off a Mac."""
    if os.path.exists(APPLE):
        im = Image.new("RGBA", (200, 200)); ImageDraw.Draw(im).text((0, 0), ch, font=ImageFont.truetype(APPLE, 160), embedded_color=True)
        if im.getbbox(): im = im.crop(im.getbbox()); return im.resize((max(1, round(px*im.width/im.height)), px), Image.LANCZOS)   # px tall, own shape (❗ is narrow)
    cp = "-".join(f"{ord(c):x}" for c in ch if ord(c)!=0xfe0f); p = A(f"emoji/{cp}.png")
    if not os.path.exists(p):
        os.makedirs(A("emoji"), exist_ok=True)
        urllib.request.urlretrieve(f"https://raw.githubusercontent.com/jdecked/twemoji/main/assets/72x72/{cp}.png", p)
    if open(p, "rb").read(4) != b"\x89PNG": os.remove(p); sys.exit(f"emoji {cp}: the download was not a PNG")
    return Image.open(p).convert("RGBA").resize((px,px), Image.LANCZOS)

def segs(w): return re.findall(r"[\U0001F300-\U0001FAFF☀-➿]|[^\U0001F300-\U0001FAFF☀-➿️]+", w)
def wlen(w, f): return sum(f.size*0.99 if EMO.match(g) else f.getlength(g) for g in segs(w))
def tokens(text):
    out = []
    parts = re.split(r"\*", text)
    for i, part in enumerate(parts):
        ws = part.split(); glued = i and parts[i-1][-1:] not in ("", " ") and part[:1] not in ("", " ")
        if ws and out and glued and out[-1][0] != "|": out[-1] = (out[-1][0]+ws.pop(0), out[-1][1])   # "*fast*!" -> "fast!"
        out += [(w, i % 2 == 1) for w in ws]
    return out

def layout(headline, tail=lambda s: 0):
    """Largest size whose lines (forced with |, else the most balanced split into <=3 lines) fit the frame with the box.
    tail(s) = how far something after the last line (the ❗) reaches past the box's right edge."""
    allt = tokens(headline.replace("|", " | ")); toks = [t for t in allt if t[0] != "|"]; forced = None
    if "|" in headline:                                                    # an *accent* may span a forced break
        forced = [[]]
        for t in allt:
            if t[0] == "|": forced.append([])
            else: forced[-1].append(t)
    split_acc = lambda L: sum(1 for x, y in zip(L, L[1:]) if x[-1][1] and y[0][1])   # a break inside an *accent* phrase
    for whole in (True, False):                     # keeping the accent phrase on one line beats a bigger size
        for s in range(int(200*K), int(60*K), -max(1, int(4*K))):
            reg, ita = fonts(s); sp = reg.getlength(" ")
            width = lambda ln, reg=reg, ita=ita, sp=sp: sum(wlen(w, ita if a else reg) for w, a in ln) + sp*(len(ln)-1)
            room = W - 2*int(s*0.36) - int(64*K) - int(44*K)
            if forced: splits = [forced]
            else:
                n = len(toks); splits = [[toks]] + [[toks[:i], toks[i:]] for i in range(1, n)] + [[toks[:i], toks[i:j], toks[j:]] for i in range(1, n) for j in range(i+1, n)]
            ok = [L for L in splits if max(width(l) for l in L) <= room and width(L[-1]) + max(0, tail(s)) <= room and (forced or not whole or not split_acc(L))]
            if ok: return s, min(ok, key=lambda L: (max(width(l) for l in L) - min(width(l) for l in L)) + (0 if len(L) > 1 else 1e9)), width
    sys.exit("headline too long for a thumbnail")

BANG_H = 1.25                                                           # ❗ height / font size (hers: taller than the caps)
def headline_layers(headline, sticker=None, bang=False, scale=1.0, bottom=None, align="left"):
    """scale = text size vs the largest that fits (Video Editor's Thumbnail tab; shrinks again if a line would leave the frame);
    bottom = the box's bottom edge as a fraction of the height (default: the IG grid-safe line, 0.875);
    align = "left" (the approved look: lines start at x0, stepped on the right) or "center" (each line centred, stepped on both sides; her request 2026-12-08)."""
    bw = lambda s: emoji_img("❗", int(BANG_H*s)).width
    s, L, width = layout(headline, (lambda s: int(s*0.06) + bw(s) - int(s*0.36)) if bang else (lambda s: 0))
    if scale != 1.0:
        s0 = s; s = max(int(40*K), int(s0*scale))
        while True:
            reg, ita = fonts(s); sp = reg.getlength(" ")
            width = lambda ln, reg=reg, ita=ita, sp=sp: sum(wlen(w, ita if a else reg) for w, a in ln) + sp*(len(ln)-1)
            tail = (int(s*0.06) + bw(s) - int(s*0.36)) if bang else 0
            if s <= s0 or max(width(l) for l in L[:-1] + [L[-1]]) + max(0, tail) <= W - 2*int(s*0.36) - int(64*K) - int(44*K): break
            s -= max(1, int(4*K))
    reg, ita = fonts(s); sp = reg.getlength(" ")
    lh = [int((ita if any(a for _, a in ln) else reg).size*1.02) for ln in L]
    padx, pady, x0, r = int(s*0.36), int(s*0.22), int(64*K), int(s*0.26)
    y = ytop = int(bottom*H if bottom else safe()[1]) - int(30*K) - sum(lh) - 2*pady   # default: the whole box inside the grid-safe area
    box = Image.new("L", (W, H), 0); d = ImageDraw.Draw(box); rows = []
    for i, (ln, h) in enumerate(zip(L, lh)):                               # one rounded rect per line (y0, y1, left, right)...
        wl = width(ln)+2*padx; xl = int((W-wl)/2) if align == "center" else x0
        rows.append((y-(pady if i == 0 else 0), y+h+(pady if i == len(L)-1 else 0), xl, xl+wl)); y += h
    for i in range(1, len(rows)-1):                                        # no notch: a middle line shorter than both neighbours
        a, b, c = rows[i-1], rows[i], rows[i+1]; wt = min(a[3]-a[2], c[3]-c[2])   # widens to the narrower one (1205-3, 2026-12-31:
        if b[3]-b[2] < wt:                                                 # the gap showed her hand and mic sharp, like a hole)
            xl = int((W-wt)/2) if align == "center" else b[2]; rows[i] = (b[0], b[1], xl, xl+wt)
    for y0, y1, xl, xr in rows: d.rounded_rectangle([xl, y0, xr, y1], radius=r, fill=255)
    for (a0, a1, al, ar), (b0, b1, bl, br) in zip(rows, rows[1:]):        # ...joined into one stepped shape
        d.rectangle([max(al, bl), a1-r, min(ar, br), b0+r], fill=255)
    boxl = Image.new("RGBA", (W, H), BOX+(0,)); boxl.putalpha(box.point(lambda v: int(v*BOX_ALPHA)).filter(ImageFilter.GaussianBlur(K)))
    txt = Image.new("RGBA", (W, H)); dt = ImageDraw.Draw(txt); y = ytop
    for ln, h, row in zip(L, lh, rows):
        x = row[2]+padx
        for w, acc in ln:
            f = ita if acc else reg; col = BLUSH if acc else CREAM; yy = y - f.getbbox("A")[1]*0.55
            for g in segs(w):
                if EMO.match(g):
                    px = int(f.size*0.9); e = emoji_img(g, px); txt.alpha_composite(e, (int(x), int(yy+f.size*0.12))); x += e.width + px*0.1
                else: dt.text((x, yy), g, font=f, fill=col+(255,)); x += f.getlength(g)
            x += sp
        y += h
    stk = Image.new("RGBA", (W, H))                                        # stickers sit on top, with their own shadow
    if bang:                                                               # bottom on the last line's baseline
        e = emoji_img("❗", int(BANG_H*s)); base_y = y - h + reg.getbbox("A")[3] - reg.getbbox("A")[1]*0.55
        stk.alpha_composite(e, (int(x - sp + s*0.06), int(base_y - e.height + s*0.04)))
    if sticker:
        e = emoji_img(sticker, int(s*0.92)); m = int(44*K)
        step = [(a, b) for a, b in zip(rows, rows[1:]) if b[3] - a[3] >= e.width*1.15]   # a line reaching further right than the one above
        if step:                                                           # in that empty corner, near its right end, resting on the lower line
            (a0, a1, al, ax), (b0, b1, bl, bx) = step[0]; ex = max(ax + int(s*0.12), bx - int(s*0.5) - e.width); ey = b0 - int(e.height*0.72)
        else:                                                              # no step: on the top-right corner of the box
            ex = rows[0][3] - int(e.width*0.55); ey = rows[0][0] - int(e.height*0.62)
        stk.alpha_composite(e, (int(min(ex, W - m - e.width)), int(ey)))
    return boxl, txt, stk, dict(size=s, lines=[" ".join(w for w, _ in ln) for ln in L], sticker=sticker or "", bang=bang)

def make(v, t, headline, out, sticker=None, bang=False):
    frame, a = framed(v, t); canvas = Image.fromarray(np.clip(base(frame, a),0,255).astype(np.uint8)[:,:,::-1]).convert("RGBA")
    boxl, txt, stk, info = headline_layers(headline, sticker, bang); canvas.alpha_composite(boxl)
    for lay, op in ((txt, 0.35), (stk, 0.4)):
        sh = Image.new("RGBA", (W, H)); sh.putalpha(lay.getchannel("A").point(lambda v: v*op))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4*K)), (0, int(3*K))); canvas.alpha_composite(lay)
    canvas.convert("RGB").save(out, quality=94)
    return dict(file=out, t=round(t,2), **info)

# ---------- 5. from the Video Editor's Thumbnail tab (2026-12-08): exactly what she set there ----------
def crop_box(sw, sh, zoom=1.0, cx=0.5, cy=0.5):
    """The 9:16 window she framed: the largest 9:16 rect of the source, divided by zoom, centred on (cx, cy) (fractions of the source), kept inside.
    Same rule as thCrop() in Editors/Video Editor.html."""
    cw, ch = (sh*9/16, sh) if sw/sh > 9/16 else (sw, sw*16/9)
    cw, ch = cw/max(1.0, zoom), ch/max(1.0, zoom)
    return min(max(0, cx*sw - cw/2), sw - cw), min(max(0, cy*sh - ch/2), sh - ch), cw, ch

def editor_frame(v, te, t, fps):
    """Safety check (her rule after 1205-4, 2026-12-08: the thumbnail must be the frame she saw). The editor's preview is the cut project's
    proxy at the raw time her cuts map te to (the last frame at or before it, cropped like the clean video). Compare that frame with the
    clean video's frames around t and return the time of the one that matches; stop if none does, rather than deliver another frame."""
    vdir = os.path.dirname(os.path.abspath(v)); code = os.path.basename(vdir).split(" ")[0]
    cp = os.path.join(vdir, "editor files", f"{code}_cut_project.json")
    if not os.path.isfile(cp): print("  frame check skipped: no cut project"); return t
    C = json.load(open(cp)); K = C.get("renderedKeep") or C["keep"]; off = 0.0; r = None
    for a, b in K:
        if te < off + (b - a): r = a + max(0.0, te - off); break
        off += b - a
    if r is None: r = K[-1][1]
    px = os.path.join(ROOT, C["proxy"])
    if not os.path.isfile(px): print("  frame check skipped: no proxy"); return t
    pw, ph = size(px); f = pw / C.get("w", pw); cr = C.get("crop") or [0, 0, C.get("w", pw), C.get("h", ph)]
    small = lambda im: cv2.resize(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (135, 240), interpolation=cv2.INTER_AREA).astype(np.float32)
    ref = grab(px, max(0.0, int(r*fps + 1e-3)/fps - 0.001))
    ref = small(ref[int(cr[1]*f):int((cr[1]+cr[3])*f), int(cr[0]*f):int((cr[0]+cr[2])*f)])
    cands = [t + k/fps for k in range(-3, 4) if t + k/fps >= 0]
    errs = [(float(np.abs(small(grab(v, c)) - ref).mean()), c) for c in cands]
    e, best = min(errs); e0 = dict((c, x) for x, c in errs)[t]
    if e > 6: sys.exit(f"frame check FAILED: no clean-video frame near {te:.3f}s looks like the editor's (best diff {e:.1f}); not delivering")
    if best != t: print(f"  frame check: the editor showed the frame {round((best-t)*fps):+d} from {te:.3f}s (diff {e:.1f} vs {e0:.1f}); using it")
    else: print(f"  frame check OK: same frame as the editor (diff {e:.1f})")
    return best

def make_spec(v, spec, out):
    """spec (broll project "thumbEdit"): src "frame" (t = seconds in the clean video) or "image" (image = path from her folder),
    headline, size (text scale), boxY (box bottom, fraction of the height), zoom/cx/cy (framing), blur (frame only), grade, sticker, bang."""
    if spec.get("src") == "image":
        try: import pillow_heif; pillow_heif.register_heif_opener()
        except Exception: pass
        from PIL import ImageOps
        im = ImageOps.exif_transpose(Image.open(os.path.join(ROOT, spec["image"]))).convert("RGB")
        hi = np.array(im)[:, :, ::-1].copy(); a = None
    else:
        # the editor shows the last frame at or before the playhead; ffmpeg -ss gives the first at or after it (1205-4: a blink one frame later)
        n, d = map(int, run(["ffprobe","-v","error","-select_streams","v","-show_entries","stream=r_frame_rate","-of","csv=p=0",v]).strip().split("/"))
        fps = n/d; t = max(0.0, int(float(spec.get("t", 0))*fps + 1e-3)/fps - 0.001)
        t = editor_frame(v, float(spec.get("t", 0)), t, fps); hi = grab(v, t)
        a = cv2.resize(matte(v, t), (hi.shape[1], hi.shape[0])) if spec.get("blur", True) else None
    x0, y0, cw, ch = crop_box(hi.shape[1], hi.shape[0], float(spec.get("zoom", 1)), float(spec.get("cx", 0.5)), float(spec.get("cy", 0.5)))
    M = lambda im: cv2.resize(im[int(y0):int(y0+ch), int(x0):int(x0+cw)], (W, H), interpolation=cv2.INTER_LANCZOS4)
    frame = M(hi)
    p = crisp(frame) if spec.get("grade", spec.get("src") != "image") else frame.astype(np.float32)
    if a is not None:
        a3 = cv2.GaussianBlur(M(a), (0,0), 1.2*K)[..., None]; p = p*a3 + cv2.GaussianBlur(p, (0,0), 5*K)*0.97*(1-a3)
    canvas = Image.fromarray(np.clip(p, 0, 255).astype(np.uint8)[:, :, ::-1])
    if cw < 0.8*W: canvas = canvas.filter(ImageFilter.UnsharpMask(2, 60, 2))       # a small source (her phone screenshot) scaled up
    canvas = canvas.convert("RGBA")
    boxl, txt, stk, info = headline_layers(spec["headline"], spec.get("sticker") or None, bool(spec.get("bang")),
                                           float(spec.get("size", 1.0)), spec.get("boxY"), spec.get("align", "left"))
    canvas.alpha_composite(boxl)
    for lay, op in ((txt, 0.35), (stk, 0.4)):
        sh = Image.new("RGBA", (W, H)); sh.putalpha(lay.getchannel("A").point(lambda v: v*op))
        canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(4*K)), (0, int(3*K))); canvas.alpha_composite(lay)
    canvas.convert("RGB").save(out, quality=94)
    return dict(file=out, t=spec.get("t"), **info)

def listfile(outdir, name, tag):
    """her rule (2026-12-29): the list goes in editor files/, not next to the thumbnails (she never reads it; the Thumbnail tab does)"""
    d = os.path.join(outdir, "editor files"); os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{name.split(' ')[0]}_thumb{tag}_list.txt")


def outputs(name, outdir, n):
    """Never overwrite: first set NAME_thumb_1..n, then NAME_thumb_v2_1..n, ..."""
    for v in range(1, 100):
        tag = "" if v == 1 else f"_v{v}"
        files = [os.path.join(outdir, f"{name.split(' ')[0]}_thumb{tag}_{i+1}.jpg") for i in range(n)]
        if not any(os.path.exists(f) for f in files): return tag, files
    sys.exit("too many versions")

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("video", help="Videos/ folder name or a video path")
    ap.add_argument("--headline"); ap.add_argument("--out")
    ap.add_argument("--spec", help="JSON (or a .json file): the Video Editor's Thumbnail tab settings (broll project thumbEdit); writes one thumbnail")
    ap.add_argument("--n", type=int, default=3); ap.add_argument("--at", type=float, nargs="*")
    ap.add_argument("--sticker", help="one emoji in the box's empty step corner"); ap.add_argument("--bang", action="store_true", help="oversized red ❗ after the last word")
    g = ap.parse_args()
    if os.path.isfile(g.video):
        video = g.video; name = re.sub(r"_clean(_v\d+)?$", "", os.path.splitext(os.path.basename(video))[0])
        outdir = g.out or os.path.dirname(os.path.abspath(video))
    else:
        m = [d for d in os.listdir(os.path.join(ROOT, "Videos")) if d == g.video or d.split(" ")[0] == g.video]   # "1108-4" or the full folder name
        if len(m) != 1: sys.exit(f"no single video folder for {g.video!r} in Videos/: {m}")
        name = m[0]; vdir = os.path.join(ROOT, "Videos", name); outdir = g.out or vdir
        cands = {0 if m.group(1) is None else int(m.group(1)): f for f in os.listdir(vdir)     # newest NAME_clean[_vN].mp4
                 for m in [re.fullmatch(re.escape(name) + r"_clean(?:_v(\d+))?\.mp4", f)] if m}
        if not cands: sys.exit(f"no clean video in {vdir} (run step 1 first)")
        video = os.path.join(vdir, cands[max(cands)])
    W, H = size(video); K = W/1080; os.makedirs(outdir, exist_ok=True)
    if g.spec:
        spec = json.load(open(g.spec)) if os.path.isfile(g.spec) else json.loads(g.spec)
        if g.headline: spec["headline"] = g.headline
        if not (spec.get("headline") or "").strip(): sys.exit("the thumbnail has no headline")
        tag, files = outputs(name, outdir, 1); r = make_spec(video, spec, files[0])
        with open(listfile(outdir, name, tag), "w") as fh:
            fh.write(f"Made in the Video Editor's Thumbnail tab\nVideo: {os.path.basename(video)}\nSettings: {json.dumps(spec, ensure_ascii=False)}\n"
                     f"{os.path.basename(r['file'])}: text {r['size']}px, lines {r['lines']}\n")
        print("THUMB", r["file"]); sys.exit(0)
    if not g.headline: sys.exit("--headline is required (or --spec)")
    times = g.at or [r["t"] for r in pick(score_frames(video), g.n)]
    tag, files = outputs(name, outdir, len(times))
    res = [make(video, t, g.headline, f, g.sticker, g.bang) for t, f in zip(times, files)]
    wd = os.path.expanduser(f"~/vp/{name}"); os.makedirs(wd, exist_ok=True)
    cv2.imwrite(os.path.join(wd, f"thumb{tag}_compare.jpg"), np.hstack([cv2.resize(cv2.imread(r["file"]), (360, 640)) for r in res]))
    with open(listfile(outdir, name, tag), "w") as fh:
        fh.write(f"Headline: {g.headline}\nVideo: {os.path.basename(video)}\n" + (f"Stickers: {g.sticker or ''}{' ❗' if g.bang else ''}\n" if g.sticker or g.bang else ""))
        for r in res:
            m, s_ = divmod(r["t"], 60)
            fh.write(f"{os.path.basename(r['file'])}: frame at {int(m)}:{s_:04.1f}, {r['size']}px, lines: {' / '.join(r['lines'])}\n")
    print(json.dumps(res, indent=1)); print("check:", os.path.join(wd, f"thumb{tag}_compare.jpg"))
