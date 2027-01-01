#!/usr/bin/env python3
"""Render what Maria saved in the Video Editor, in one command:  render_edits.py NAME [--dry]   |   render_edits.py --prune [--dry]

1. Cuts or the background-noise level changed (cut project keep != renderedKeep, noise.level != renderedNoise)? Re-render the clean video from the raw take
   (polish.py fromcut/plan/audio/chunk/assemble/qa), deliver Videos/NAME/NAME_clean_vN.mp4 and refresh the cut project.
   The visuals were already moved to the new cut by the editor (broll project "cutKeep"); polish.py remap only
   moves them when they still sit on the old cut (e.g. after an edit in the old Cut Editor).
2. Re-plan the sound effects for the current visuals (glorious.py sfx), render the Glorious video (glorious.py plan/chunk/assemble) and deliver Videos/NAME/NAME_glorious_vN.mp4.
3. The cover video (NAME_glorious_vN_cover.mp4, the file she posts) is rebuilt with the thumbnail picked in the broll project's "thumb".
   If she set one in the Video Editor's Thumbnail tab ("thumbEdit", not yet made = differs from "thumbRendered"), thumbnail.py --spec makes it first
   (next NAME_thumb_vN_1.jpg) and it becomes "thumb". When nothing but the thumbnail changed (cuts unchanged, visuals the same as at the last render:
   "renderedSig"), the Glorious video is not re-rendered: only the thumbnail and the cover are made (2026-12-08).
4. Superseded versions (old covers too) go to _agent/tmp/superseded/, the usage-log line in CATALOG.md is refreshed, and a contact
   sheet (one frame per B-roll slot plus a few on her face) is written to the work dir for checking.
Work dirs: ~/vp/NAME_cut and ~/vp/NAME_g, one per video, emptied at the start of each render (no stale chunks or hook masks)."""
import sys, os, json, re, glob, shutil, subprocess, time, datetime
HOME=os.path.expanduser("~"); AG=os.path.dirname(os.path.abspath(__file__)); VID=os.path.dirname(AG)
PY=f"{HOME}/vidpolish/.venv/bin/python"; POL=f"{AG}/polish.py"; GLO=f"{AG}/glorious.py"
CAT=f"{HOME}/Desktop/b-roll collection/_catalog/CATALOG.md"
def J(p): return json.load(open(p))
def run(*a,quiet=False):
    r=subprocess.run([PY,*a],cwd=VID,capture_output=True,text=True)
    if r.returncode: sys.exit(f"FAILED: {' '.join(a[:3])}\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    if not quiet: print(r.stdout.rstrip())
    return r.stdout
def same(a,b): return bool(a) and bool(b) and len(a)==len(b) and all(abs(x-y)<5e-4 for o,n in zip(a,b) for x,y in zip(o,n))
def nextv(d,stem):   # NAME_clean.mp4 -> NAME_clean_v2.mp4 -> _v3 ...
    n=1
    for f in glob.glob(f"{d}/{stem}*.mp4"):
        m=re.fullmatch(re.escape(stem)+r"(?:_v(\d+))?\.mp4",os.path.basename(f))
        if m: n=max(n,int(m.group(1) or 1))
    return f"{d}/{stem}_v{n+1}.mp4" if glob.glob(f"{d}/{stem}*.mp4") else f"{d}/{stem}.mp4"
def retire(path):
    if path and os.path.isfile(path):
        os.makedirs(f"{AG}/tmp/superseded",exist_ok=True); dst=f"{AG}/tmp/superseded/{os.path.basename(path)}"
        if os.path.exists(dst): dst=dst[:-4]+f"_{int(time.time())}.mp4"
        shutil.move(path,dst); print("  moved the old version to",os.path.relpath(dst,VID))
def prune(dry=False):
    """Her rule (2026-11-04): in _agent/tmp/superseded keep only the newest old copy of each deliverable (clean / glorious / glorious cover)
    per video, and none once she has deleted that video's folder. Matches by the video's code (1108-4), so copies made before the
    folders got topic names (2026-11-13) are found too."""
    T=f"{AG}/tmp/superseded"
    if not os.path.isdir(T): return
    codes=sorted({d.split(" ")[0] for r in ("Videos","Videos/POSTED","Trials","Trials/SCHEDULED","Trials/LATER") if os.path.isdir(f"{VID}/{r}")   # SCHEDULED/LATER: 2026-12-31
                  for d in os.listdir(f"{VID}/{r}") if os.path.isdir(f"{VID}/{r}/{d}")},key=len,reverse=True)   # trials keep their main video's copies too
    groups={}
    for f in os.listdir(T):
        c=next((c for c in codes if f.startswith(c+"_") or f.startswith(c+" ")),None)
        if not f.endswith(".mp4"):   # old list .txt files: only removed once the video is gone
            if c is None and re.match(r"\d{4}-\d+[_ ]",f):
                print(f"  {'would delete' if dry else 'deleted'} {f} (its video folder is gone)")
                if not dry: os.remove(f"{T}/{f}")
            continue
        kind="clean" if "_clean" in f else "cover" if "_cover" in f else "glorious" if "_glorious" in f else None
        if c is None: groups.setdefault(("gone",f),[]).append(f)
        elif kind: groups.setdefault((c,kind),[]).append(f)
    vp=f"{HOME}/vp"   # work dirs of videos she has deleted (posted)
    for d in (os.listdir(vp) if os.path.isdir(vp) else []):
        if re.match(r"\d{4}-\d+[_ ]",d) and not any(d.startswith(c+"_") or d.startswith(c+" ") for c in codes):
            print(f"  {'would delete' if dry else 'deleted'} work dir ~/vp/{d} (its video folder is gone)")
            if not dry: shutil.rmtree(f"{vp}/{d}",ignore_errors=True)
    for (c,kind),fs in groups.items():
        fs.sort(key=lambda f:os.path.getmtime(f"{T}/{f}"))
        for f in (fs if c=="gone" else fs[:-1]):
            print(f"  {'would delete' if dry else 'deleted'} superseded {f}" + (" (its video folder is gone)" if c=="gone" else ""))
            if not dry: os.remove(f"{T}/{f}")
VOLATILE={"status","savedAt","rendered","thumb","thumbEdit","thumbRendered","renderedSig","sfx"}
def _norm(x):   # the editor (JS) writes 1 where Python wrote 1.0, and rounds differently
    if isinstance(x,float): return int(x) if x==int(x) else round(x,4)
    if isinstance(x,dict): return {k:_norm(v) for k,v in x.items()}
    if isinstance(x,list): return [_norm(v) for v in x]
    return x
def _sounds_sig():
    """Her Sounds/ folder (names + change times): swapping a sound there re-renders (2026-12-28)."""
    d=os.path.join(VID,"Sounds"); out=[]
    for r,_,fs in os.walk(d):
        for f in sorted(fs):
            if not f.startswith("."): q=os.path.join(r,f); out.append([os.path.relpath(q,d),int(os.path.getmtime(q))])
    return sorted(out)
def vsig(B):   # what the Glorious render depends on
    X=B.get("sfx") or {}; on=X.get("enabled",True)
    D=dict(_norm({k:v for k,v in B.items() if k not in VOLATILE}),_sfx=[on,X.get("volume",1.0)]+([_sounds_sig(),[{k:c.get(k) for k in ("t","file","sound","vol","dur","off")} for c in X.get("cues",[]) if c.get("manual")]] if on else []))
    return json.dumps(D,sort_keys=True,ensure_ascii=False)
def make_thumb(name,D,BP,B):
    """Her Thumbnail-tab settings -> a new thumbnail (never overwrites), stored as "thumb". Returns True if one was made."""
    te=B.get("thumbEdit")
    if not te or (te==B.get("thumbRendered") and B.get("thumb") and os.path.isfile(os.path.join(VID,B["thumb"]))): return False
    out=run(f"{AG}/thumbnail.py",name,"--spec",json.dumps(te,ensure_ascii=False),quiet=True)
    th=[l[6:] for l in out.splitlines() if l.startswith("THUMB ")][-1]
    B=J(BP); B["thumb"]=os.path.relpath(th,VID); B["thumbRendered"]=te; json.dump(B,open(BP,"w"),indent=1)
    print("  thumbnail from the Thumbnail tab:",os.path.relpath(th,VID)); return True
def fresh(wd):   # the same folder every time (was timestamped and piled up in ~/vp), emptied so nothing stale is reused
    shutil.rmtree(wd,ignore_errors=True); os.makedirs(wd); return wd

def dedupe_words(BP):
    """Drop a caption word that repeats the word before it AND overlaps it in time: a copy, not a spoken double (a real
    "but but" has two separate times). Re-cuts left "earn earn", "But But", "and and" on screen in 1002-1 (2026-12-18)."""
    B=J(BP); W=B.get("words") or []; nz=lambda w: re.sub(r"[^a-z0-9]","",w.lower()); out=[]
    for w in sorted(W,key=lambda w:w["s"]):
        p=out[-1] if out else None
        if p and nz(p["w"])==nz(w["w"]) and w["s"]<p["e"]-0.02:
            if not p.get("emph") and w.get("emph"): p["emph"]=w["emph"]
            p["e"]=max(p["e"],w["e"]); continue
        out.append(w)
    if len(out)<len(W):
        B["words"]=out; json.dump(B,open(BP,"w"),indent=1); print(f"  caption words: removed {len(W)-len(out)} overlapping copies")

def main(name,dry=False):
    # "1108-4" or "1108-4 stop chasing" in Videos/; trials (2026-12-28) in Trials/: "1218-5 trial2" or the full folder name
    m=[("Videos",d) for d in os.listdir(f"{VID}/Videos") if d==name or d.split(" ")[0]==name]
    if os.path.isdir(f"{VID}/Trials"):
        t=[("Trials",d) for d in os.listdir(f"{VID}/Trials") if d==name or d.startswith(name+" ")]
        if any(d==name for _,d in t): m=[x for x in t if x[1]==name]
        elif t and (len(name.split(" "))>1 or not m): m=t
    if len(m)!=1: sys.exit(f"no single video folder for {name!r} in Videos/ or Trials/: {[d for _,d in m]}")
    root,name=m[0]; c=name.split(" ")[0]
    D=f"{VID}/{root}/{name}"; ED=f"{D}/editor files"; CP=f"{ED}/{c}_cut_project.json"; BP=f"{ED}/{c}_broll_project.json"
    C=J(CP); B=J(BP)
    cv=(B.get("trial") or {}).get("cover_end")
    if cv and C["keep"] and C["keep"][0][0]>0:   # trial reels keep the posted reel's thumbnail frames (her rule, 2026-12-29)
        k=C["keep"]
        if k[0][0]<=cv+0.02: k[0][0]=0
        else: k.insert(0,[0,cv])
        json.dump(C,open(CP,"w"),indent=1); print(f"  kept the thumbnail frames (0-{cv:.3f} s) at the start")
    cut_changed=not same(C["keep"],C.get("renderedKeep"))
    lv,rlv=(C.get("noise") or {}).get("level","standard"),C.get("renderedNoise","standard"); noise_changed=lv!=rlv
    print(f"{name}: cuts {'CHANGED' if cut_changed else 'unchanged'} ({sum(b-a for a,b in C['keep']):.2f}s vs rendered {sum(b-a for a,b in C.get('renderedKeep') or []):.2f}s); "
          f"background noise {lv}{f' (was {rlv}: CHANGED)' if noise_changed else ''}; visuals status {B.get('status')}")
    cut_changed=cut_changed or noise_changed
    if dry: return
    if cut_changed:
        raw=os.path.join(VID,C["src"])
        if not os.path.isfile(raw): sys.exit(f"The raw video {C['src']} is gone, so the cut changes can't be rendered. Ask Maria to put it back.")
        wd=fresh(f"{HOME}/vp/{name}_cut")
        print("== cuts ==")
        json.dump(C.get("renderedKeep") or [],open(f"{wd}/oldkeep.json","w"))   # for capsync: which joins are new
        run(POL,"fromcut",CP,wd); run(POL,"plan",wd,quiet=True); run(POL,"audio",wd,quiet=True)
        n=len(J(f"{wd}/plan.json")["chunks"])
        for k in range(n): run(POL,"chunk",wd,str(k),quiet=True)
        out=run(POL,"assemble",wd,f"{wd}/final.mp4")
        if "MISMATCH" in out: sys.exit("clean video frame count mismatch")
        qa=run(POL,"qa",wd,f"{wd}/final.mp4",quiet=True)
        for l in qa.splitlines():
            if l.startswith(("fillers left","doubled words")): print(" ",l)
        new=nextv(D,f"{name}_clean"); old=os.path.join(VID,B["video"]) if B.get("video") else None
        shutil.copy(f"{wd}/final.mp4",new); print("  delivered",os.path.relpath(new,VID))
        run(POL,"remap",CP,BP)   # no-op when the editor already moved the visuals
        run(POL,"cutproject",wd,name,os.path.relpath(new,VID),quiet=True)
        B=J(BP); C=J(CP); B["video"]=os.path.relpath(new,VID); B["cutKeep"]=C["keep"]; B["duration"]=round(sum(b-a for a,b in C["keep"]),3)
        json.dump(B,open(BP,"w"),indent=1)
        print(" ",run(POL,"capsync",BP,new,f"{wd}/oldkeep.json",quiet=True).strip().splitlines()[-1])   # listen: caption words at the new joins
        if old!=new: retire(old)
    if cv:   # nothing drawn over the thumbnail frames: stickers/GIFs start after them
        B=J(BP); moved=0
        for st in B.get("stickers") or []:
            if st["a"]<cv: st["a"]=round(cv,3); st["b"]=max(st["b"],st["a"]+0.5); moved+=1
        if moved: json.dump(B,open(BP,"w"),indent=1); print(f"  {moved} sticker(s) now start after the thumbnail frames ({cv:.3f} s)")
    if not cut_changed and B.get("renderedSig")==vsig(B) and B.get("rendered") and os.path.isfile(os.path.join(VID,B["rendered"])):
        if B.get("repost"):   # reposts/trials keep their Instagram cover: Thumbnail-tab settings are ignored (2026-12-29)
            print("  nothing to render (a repost keeps its Instagram cover; Thumbnail-tab settings are ignored)")
            B=J(BP); B["status"]="rendered"; json.dump(B,open(BP,"w"),indent=1); return
        print("== thumbnail only (cuts and visuals unchanged: the Glorious video is kept) ==")
        if not make_thumb(name,D,BP,B): print("  nothing changed"); B=J(BP); B["status"]="rendered"; json.dump(B,open(BP,"w"),indent=1); return
        B=J(BP); vid=os.path.join(VID,B["rendered"]); olds=glob.glob(vid[:-4]+"_cover*.mp4")
        newc=run(f"{AG}/cover.py",vid,os.path.join(VID,B["thumb"]),quiet=True).strip().splitlines()[0]
        print("  delivered",os.path.relpath(newc,VID),"(starts on",os.path.basename(B["thumb"])+")")
        for f in olds:
            if os.path.abspath(f)!=os.path.abspath(newc): retire(f)
        B["status"]="rendered"; json.dump(B,open(BP,"w"),indent=1); prune(); return
    print("== visuals ==")
    dedupe_words(BP); B=J(BP)
    # sounds follow her B-roll/accent/zoom edits (the editor has no Sounds controls, so cues went stale: 1108-1, 2026-11-16)
    if (B.get("sfx") or {}).get("enabled",True): run(GLO,"sfx",BP,quiet=True); print("  sound effects re-planned:",len(J(BP)["sfx"]["cues"]),"cues")
    wd=fresh(f"{HOME}/vp/{name}_g")
    pl=run(GLO,"plan",BP,quiet=True); n=int(re.findall(r"chunks (\d+)",pl)[-1])
    for k in range(n): run(GLO,"chunk",BP,wd,str(k),quiet=True)
    out=run(GLO,"assemble",BP,wd,f"{wd}/final.mp4")
    m=re.search(r"frames (\d+) expected (\d+)",out)
    if not m or m.group(1)!=m.group(2): sys.exit("glorious frame count mismatch")
    B=J(BP); new=nextv(D,f"{name}_glorious"); old=os.path.join(VID,B["rendered"]) if B.get("rendered") else None
    shutil.copy(f"{wd}/final.mp4",new); print("  delivered",os.path.relpath(new,VID))
    B["status"]="rendered"; B["rendered"]=os.path.relpath(new,VID); B["renderedSig"]=vsig(B); json.dump(B,open(BP,"w"),indent=1)
    C=J(CP)
    if C.get("status")=="edited" and same(C["keep"],C.get("renderedKeep")) and (C.get("noise") or {}).get("level","standard")==C.get("renderedNoise","standard"): C["status"]="rendered"; json.dump(C,open(CP,"w"))
    if old and old!=new:
        for f in glob.glob(old[:-4]+"_cover*.mp4"): retire(f)
        retire(old)
    # the file she posts always starts on the thumbnail (her rule, 2026-11-13): rebuild the cover video with the picked one
    make_thumb(name,D,BP,B); B=J(BP)
    th=os.path.join(VID,B["thumb"]) if B.get("thumb") else None
    if th and os.path.isfile(th): print("  delivered",os.path.relpath(run(f"{AG}/cover.py",new,th,quiet=True).strip().splitlines()[0],VID),"(starts on",os.path.basename(th)+")")
    elif B.get("repost"): print("  no cover video: a repost keeps its Instagram cover (her rule, 2026-12-21); post",os.path.relpath(new,VID))
    else: print("  NO COVER: no thumbnail picked for this video yet (broll project \"thumb\"); make one with the glorious-thumbnail step")
    # usage log: replace this video's line, keep its topic
    txt=open(CAT).read() if os.path.isfile(CAT) else ""
    if txt and ("## Theme finder" not in txt or "## Usage log" not in txt):   # never rewrite a damaged catalog (it was cut down to the log on 2026-11-08)
        print("  USAGE LOG NOT UPDATED: CATALOG.md is missing its Theme finder or Usage log section; restore it first")
    elif txt and not (B.get("repost") and not B["slots"]):   # a repost with no B-roll has nothing to log
        L=txt.rstrip("\n").split("\n"); clips=", ".join(s["clip"] for s in sorted(B["slots"],key=lambda s:s["a"]))
        stem=os.path.basename(B["video"])[:-4]; pat=re.compile(rf"^- (\d{{4}}-\d\d-\d\d), {re.escape(name)}(_clean\S*)? (\(.*?\)):")
        for i in range(len(L)-1,-1,-1):
            mm=pat.match(L[i])
            if mm: L[i]=f"- {mm.group(1)}, {stem} {mm.group(3)}: {clips}"; break
        else: L.append(f"- {datetime.date.today()}, {stem} (Glorious): {clips}")
        open(CAT,"w").write("\n".join(L)+"\n")
    # contact sheet for checking by eye
    run(GLO,"sheet",BP,new,f"{wd}/sheet.jpg")
    prune()

if __name__=="__main__":
    a=[x for x in sys.argv[1:] if not x.startswith("--")]
    if "--prune" in sys.argv: prune("--dry" in sys.argv)   # render_edits.py --prune [--dry]: just clean up _agent/tmp/superseded
    else: main(a[0],"--dry" in sys.argv)
