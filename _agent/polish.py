#!/usr/bin/env python3
"""Talking-head video polisher. Stages:
  transcribe SRC WD | plan WD | pauses WD | audio WD | chunk WD N | assemble WD OUT | qa WD OUT   (setup: Linux VM only)
  Checking: hear WD (re-transcribe the cut audio before rendering) | prof WD A B (raw loudness around a spot)
  Step 2 helper: words CLEAN OUT.json (caption word timings of a clean video)
  One command: render WD (plan..qa) | deliver WD NAME (into Videos/NAME/, never overwrites, + cut project)
  Cut Editor round trip: cutproject WD NAME [CLEAN] | fromcut PROJECT WD | noiseproject PROJECT [LEVEL] | remap PROJECT BROLLPROJECT | capsync BROLLPROJECT CLEAN OLDKEEP.json | proxy WD NAME | voice WD
WD = work dir (outside the user's folder). Edits are decided by Claude in WD/edits.json
(delete_words items may carry a reason: [a,b,"filler"|"restart"|"ramble"|"trim"]) or come from her Cut Editor ("keep" pieces)."""
import sys, os, json, re, subprocess, math
HOME=os.path.expanduser("~"); MODEL=f"{HOME}/sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8/"
RNN=f"{HOME}/vidpolish/sh.rnnn"
FONT=f"{HOME}/Desktop/AI agent video edit/_agent/fonts/Poppins-ExtraBold.ttf"   # legacy cards only (was Linux Poppins-Bold)
def sh(c,**k): return subprocess.run(c,check=True,**k)
def J(p): return json.load(open(p))
def W_(p,o): json.dump(o,open(p,"w"),indent=0)
def probe(src):
    o=json.loads(subprocess.run(["ffprobe","-v","error","-select_streams","v:0","-show_streams","-show_format","-of","json",src],capture_output=True,text=True).stdout)
    s=o["streams"][0]; w,h=s["width"],s["height"]; rot=0
    rot=int(float((s.get("tags") or {}).get("rotate",0) or 0))
    for sd in s.get("side_data_list",[]) or []:
        if "rotation" in sd: rot=int(sd["rotation"])
    if abs(rot)%180==90: w,h=h,w
    n,d=map(int,s["r_frame_rate"].split("/")); fps=round(n/d) if abs(n/d-round(n/d))<0.05 else n/d
    return w,h,fps,float(o["format"]["duration"])

DEFAULT_TOOLS=f"{HOME}/Desktop/AI agent video edit/_agent"   # agent files (was _tools until 2026-10-27)
MODEL_NAME="sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"
def setup(tools=None):
    """Fast path: install from the saved _agent folder on the user's Mac (seconds, no downloads).
    Slow path (no _agent): download from PyPI/GitHub. `setup --refresh` re-downloads and re-saves _agent."""
    tools=tools or DEFAULT_TOOLS; refresh=tools=="--refresh"
    if refresh: tools=DEFAULT_TOOLS
    os.makedirs(f"{HOME}/vidpolish",exist_ok=True)
    pk=["sherpa-onnx","soundfile","numpy","pillow","opencv-python-headless<5"]
    if os.path.isdir(f"{tools}/wheels") and not refresh:
        sh([sys.executable,"-m","pip","install","-q","--no-index","--find-links",f"{tools}/wheels"]+pk)
        if not os.path.exists(MODEL+"tokens.txt"):
            if os.path.lexists(MODEL.rstrip("/")): os.remove(MODEL.rstrip("/"))
            os.symlink(f"{tools}/{MODEL_NAME}",MODEL.rstrip("/"))
        if not os.path.exists(RNN): sh(["cp",f"{tools}/sh.rnnn",RNN])
        print("setup ok (from saved tools:",open(f"{tools}/VERSION.txt").read().strip().splitlines()[0] if os.path.exists(f"{tools}/VERSION.txt") else "?",")"); return
    sh([sys.executable,"-m","pip","install","-q","--upgrade"]+pk)
    if refresh or not os.path.exists(MODEL+"tokens.txt"):
        if os.path.islink(MODEL.rstrip("/")): os.remove(MODEL.rstrip("/"))
        sh(["curl","-sL","-o",f"{HOME}/pk.tar.bz2",f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/{MODEL_NAME}.tar.bz2"])
        sh(["tar","xjf",f"{HOME}/pk.tar.bz2","-C",HOME]); os.remove(f"{HOME}/pk.tar.bz2")
    if not os.path.exists(RNN):
        sh(["curl","-sL","-o",RNN,"https://raw.githubusercontent.com/GregorR/rnnoise-models/master/somnolent-hogwash-2018-09-01/sh.rnnn"])
    if os.path.isdir(os.path.dirname(tools)):   # save tools to the user's Mac for next time
        os.makedirs(f"{tools}/wheels",exist_ok=True); os.makedirs(f"{tools}/{MODEL_NAME}",exist_ok=True)
        sh([sys.executable,"-m","pip","download","-q","-d",f"{tools}/wheels"]+pk)
        for f in ["encoder.int8.onnx","decoder.int8.onnx","joiner.int8.onnx","tokens.txt"]: sh(["cp",MODEL+f,f"{tools}/{MODEL_NAME}/"])
        sh(["cp",RNN,f"{tools}/sh.rnnn"]); sh(["cp",os.path.abspath(__file__),f"{tools}/polish.py"])
        import datetime, sherpa_onnx
        open(f"{tools}/VERSION.txt","w").write(f"saved {datetime.date.today()} | sherpa-onnx {sherpa_onnx.__version__} | ASR {MODEL_NAME} | RNNoise sh.rnnn\nAgent files: don't delete this _agent folder (setup --refresh re-downloads the models and re-saves it).\n")
    print("setup ok (downloaded)")

def recognizer():
    import sherpa_onnx
    return sherpa_onnx.OfflineRecognizer.from_transducer(encoder=MODEL+"encoder.int8.onnx",decoder=MODEL+"decoder.int8.onnx",joiner=MODEL+"joiner.int8.onnx",tokens=MODEL+"tokens.txt",model_type="nemo_transducer",num_threads=4)

def asr_words(wav):
    import soundfile as sf
    rec=recognizer(); audio,sr=sf.read(wav,dtype="float32"); dur=len(audio)/sr
    out=subprocess.run(["ffmpeg","-i",wav,"-af","silencedetect=n=-35dB:d=0.25","-f","null","-"],capture_output=True,text=True).stderr
    ss=[float(x) for x in re.findall(r"silence_start: ([\d.]+)",out)]; se=[float(x) for x in re.findall(r"silence_end: ([\d.]+)",out)]
    B=[0.0]
    for a,b in zip(ss,se):
        m=(a+b)/2
        if m-B[-1]>=15: B.append(m)
    B.append(dur); B2=[B[0]]
    for b in B[1:]:
        while b-B2[-1]>30: B2.append(B2[-1]+28)
        B2.append(b)
    words=[]
    for a,b in zip(B2[:-1],B2[1:]):
        s=rec.create_stream(); s.accept_waveform(sr,audio[int(a*sr):int(b*sr)]); rec.decode_stream(s)
        cur=None
        for t,st in zip(s.result.tokens,s.result.timestamps):
            if t.startswith(" ") or cur is None:
                if cur: words.append(cur)
                cur={"w":t.strip(),"s":a+st}
            else: cur["w"]+=t
        if cur: words.append(cur)
    for i,w in enumerate(words):
        nxt=words[i+1]["s"] if i+1<len(words) else dur; e=nxt
        for a,b in zip(ss,se):
            if w["s"]+0.1<a<nxt: e=min(e,a)
        w["e"]=e
    return words,list(zip(ss,se)),dur

def verbatim_words(wav):
    import numpy as np, soundfile as sf
    A,sr=sf.read(wav,dtype="float32"); dur=len(A)/sr; rec=recognizer()
    out=subprocess.run(["ffmpeg","-i",wav,"-af","silencedetect=n=-38dB:d=0.18","-f","null","-"],capture_output=True,text=True).stderr
    ss=[float(x) for x in re.findall(r"silence_start: ([\d.]+)",out)]; se=[float(x) for x in re.findall(r"silence_end: ([\d.]+)",out)]
    # speech regions = gaps between silences
    regs=[]; t=0.0
    for a,b in zip(ss,se):
        if a>t+0.05: regs.append((max(0,t-0.05),a+0.05))
        t=b
    if dur>t+0.05: regs.append((max(0,t-0.05),dur))
    # merge tiny regions into ~1-4s phrases
    ph=[]
    for a,b in regs:
        if ph and (b-ph[-1][0]<4.0 and a-ph[-1][1]<0.35): ph[-1]=(ph[-1][0],b)
        else: ph.append((a,b))
    words=[]; pad=np.zeros(sr//5,dtype="float32")
    for a,b in ph:
        s=rec.create_stream(); s.accept_waveform(sr,np.concatenate([pad,A[int(a*sr):int(b*sr)],pad])); rec.decode_stream(s)
        cur=None
        for tk,st in zip(s.result.tokens,s.result.timestamps):
            t0=a+st-0.2
            if tk.startswith(" ") or cur is None:
                if cur: words.append(cur)
                cur={"w":tk.strip(),"s":round(max(a,t0),3)}
            else: cur["w"]+=tk
        if cur: words.append(cur)
    for i,w in enumerate(words):
        nxt=words[i+1]["s"] if i+1<len(words) else dur; e=nxt
        for x,y in zip(ss,se):
            if w["s"]+0.1<x<nxt: e=min(e,x)
        w["e"]=e
    return words,list(zip(ss,se)),dur

def transcribe(src,wd):
    os.makedirs(wd,exist_ok=True); w,h,fps,dur=probe(src)
    W_(f"{wd}/meta.json",{"src":os.path.abspath(src),"w":w,"h":h,"fps":fps,"dur":dur})
    sh(["ffmpeg","-v","error","-y","-i",src,"-vn","-ac","1","-ar","16000",f"{wd}/a16.wav"])
    words,sil,dur=verbatim_words(f"{wd}/a16.wav"); W_(f"{wd}/words.json",{"words":words,"silences":sil,"dur":dur})
    print(f"{w}x{h} {fps}fps {dur:.1f}s, {len(words)} words. Format: idx:word@start [gap>0.4s]")
    line=[]
    for i,x in enumerate(words):
        gap=words[i+1]["s"]-x["e"] if i+1<len(words) else 0
        line.append(f"{i}:{x['w']}@{x['s']:.2f}"+(f" [{gap:.1f}]" if gap>0.4 else ""))
        if len(line)==12: print(" ".join(line)); line=[]
    print(" ".join(line))
    ws=[x["w"].lower().strip(",.?!") for x in words]
    print("FILLERS:",[(i,x["w"]) for i,x in enumerate(words) if ws[i] in ("uh","um","umm","uhm","hmm","mm")])
    print("REPEATS:",[(i-1,i,ws[i]) for i in range(1,len(ws)) if ws[i]==ws[i-1]])

def db10(wav):
    """Loudness every 10 ms (dB RMS). Same measure the editor uses for its smart cuts."""
    import numpy as np, soundfile as sf
    A,sr=sf.read(wav,dtype="float32")
    if A.ndim>1: A=A.mean(1)
    hop=sr//100; fr=A[:len(A)//hop*hop].reshape(-1,hop)
    return 20*np.log10(np.sqrt((fr**2).mean(1))+1e-9)

def pause_level(db):
    """Per-10ms pause level: 6 dB over the local background (was 4 until 2026-11-07: -38 dB room tone in 1103-5 read as sound) (15th percentile over +-5 s), clamped to -42..-34 dB (was -32: in the noisy 1103-2 take +6 dB then reached soft words)
    (soft speech sits around -25..-30 dB, so a higher cap squeezed real words away).
    Car hum sits around -35 dB, so the old fixed -42 dB never saw her thinking pauses (her CapCut re-cut of 1025-1, 2026-10-26).
    Returns (smoothed level, threshold); the 50 ms median keeps single hum spikes from splitting a pause."""
    import numpy as np
    n=len(db); pts=np.arange(0,n,50)
    fl=np.array([np.percentile(db[max(0,i-500):min(n,i+500)],15) for i in pts])
    th=np.clip(np.interp(np.arange(n),pts,fl)+6,-42,-34)
    sm=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(db,2,mode="edge"),5),axis=1)
    return sm,th

def merge_keep(keep,dur):
    segs=sorted([[max(0.0,float(k[0])),min(dur,float(k[1]))] for k in keep],key=lambda g:g[0]); out=[]
    for s,e in segs:
        if e-s<0.03: continue
        if out and s<=out[-1][1]+0.001: out[-1][1]=max(out[-1][1],e)
        else: out.append([s,e])
    return [{"s":s,"e":e} for s,e in out]

def del_ranges(E): return [(d[0],d[1]) for d in E.get("delete_words",[])]

def phantoms(W,E,wav):
    """Drop deletions of a non-word fragment (<=2 letters, not a filler, not a repeat of a neighbour, e.g. "y") that the ASR
    split off the END of the word before. Re-transcribes ~1 s either side on its own (shorter windows mishear: "Because ye it
    says"): if the words before and after come out next to each other and the next word starts after the fragment, the
    fragment's sound belongs to the word before ("Becau|se"), so cutting it chops that word. A real stumble ("financial s-
    status") is absorbed into the NEXT word, and one with silence before it ("Be- in my opinion") has its own onset: both still cut. Fillers/repeats are skipped: the ASR drops those too.
    1124-4: "Because" + "y"; cutting the "y" chopped off "-cause" (2026-12-01)."""
    import soundfile as sf, numpy as np
    keep=[]; audio,sr=sf.read(wav,dtype="float32"); tmp=wav+".phantom.wav"; db=np.array(db10(wav))
    for d in E.get("delete_words",[]):
        a,b=d[0],d[1]; frag=[_norm(W[i]["w"]) for i in range(a,b+1)]
        if not (b-a<=1 and a>0 and b+1<len(W)) or any(len(x)>2 or x in FILLERS for x in frag): keep.append(d); continue
        pv,nx=_norm(W[a-1]["w"]),_norm(W[b+1]["w"])
        if any(x in (pv,nx) for x in frag): keep.append(d); continue
        t=int(W[a]["s"]*100); floor=np.percentile(db[max(0,t-500):t+500],15)
        if db[max(0,t-8):t+8].min()<floor+15: keep.append(d); continue   # real silence before it: its own onset (a stutter "Be-")
        s=max(0.0,min(W[a-1]["s"]-0.15,W[a]["s"]-1.0)); e=min(len(audio)/sr,max(W[b+1]["e"]+0.15,W[b]["e"]+1.0))
        sf.write(tmp,audio[int(s*sr):int(e*sr)],sr); H=asr_words(tmp)[0]; heard=[_norm(x["w"]) for x in H]
        fm=(W[a]["s"]+W[b]["e"])/2-s
        if any(heard[k]==pv and heard[k+1]==nx and H[k+1]["s"]>fm for k in range(len(heard)-1)):
            print(f"phantom word, NOT cut: {W[a]['w']!r} @{W[a]['s']:.2f} (heard alone: {' '.join(heard)})"); continue
        keep.append(d)
    if os.path.exists(tmp): os.remove(tmp)
    return dict(E,delete_words=keep)

def auto_segs(W,dur,E,db,fps,wav=None):
    import numpy as np
    sm,th=pause_level(db); ix=lambda t: min(len(db)-1,max(0,int(t*100)))
    lv=lambda t: sm[ix(t)]; quiet=lambda t: sm[ix(t)]<th[ix(t)]
    # Real silence = within 4 dB of the room noise (15th percentile over +-5 s), not just under the pause level. Her soft word
    # endings and onsets ("happy", "fights?", "Sometimes") sit at -41..-47 dB, under the -42 dB pause level, so edges placed at
    # the pause level chopped them (her 1103-3 re-cut, 2026-11-14: she gave "happy" 0.25 s more tail).
    n_=len(db); pts_=np.arange(0,n_,50)
    room=np.interp(np.arange(n_),pts_,[np.percentile(db[max(0,i-500):min(n_,i+500)],15) for i in pts_])
    still=lambda t: sm[ix(t):ix(t)+15].max()<room[ix(t)]+4   # the next 150 ms are all at room level (a p/t/k closure inside a word is ~60-80 ms: "ha-ppy")
    def fade_end(t0,lim):   # where a word's soft tail reaches real silence, scanning forward from where it went under the pause level
        t=t0
        while t<min(lim,t0+0.25) and not still(t): t+=0.01   # a soft ending is at most ~0.25 s; past that it is breath or room noise
        return t
    def fade_start(t0,lim):   # mirror: where a soft onset rises out of real silence, scanning back from where it went over the pause level
        t=t0
        while t>max(lim,t0-0.25) and not still(t-0.15): t-=0.01
        return t
    KP=E.get("keep_pauses",[])   # [[t1,t2],...] raw-time pauses Claude keeps whole: a smile, smirk or gesture, or a deliberate beat
    DEL=set()
    for a,b in del_ranges(E): DEL.update(range(a,b+1))
    WS=[w["s"] for i,w in enumerate(W) if i not in DEL]   # a quiet run with a word starting inside it is soft speech, not a pause
    segs=[]
    for i,w in enumerate(W):
        if i in DEL: continue
        if segs and segs[-1]["last"]==i-1 and w["s"]-W[i-1]["e"]<0.45: segs[-1].update(e=w["e"],last=i)
        else: segs.append({"s":w["s"],"e":w["e"],"first":i,"last":i})
    for g in segs:   # base breathing room around each phrase
        i0,i1=g["first"],g["last"]
        lo=W[i0-1]["e"]+0.02 if i0>0 else 0; hi=W[i1+1]["s"]-0.04 if i1+1<len(W) else dur
        g["s"]=max(lo,g["s"]-0.12); g["e"]=min(hi,g["e"]+0.15)
    for g in segs:   # extend edges until the voice actually fades (prevents clipped words)
        i0,i1=g["first"],g["last"]; lim=W[i1+1]["s"]-0.03 if i1+1<len(W) else dur
        t=g["e"]
        while t<lim and not quiet(t): t+=0.01
        tl=t+0.12   # a soft ending under the pause level ("fights?" at -47 dB) is followed to real silence, if it is a bump over what follows
        if t+0.3<lim and sm[ix(t+0.03):ix(t+0.25)].max()>=np.median(sm[ix(t):ix(t+0.6)])+5: tl=max(tl,fade_end(t,lim)+0.10)
        g["e"]=min(lim,tl); lo=W[i0-1]["s"]+0.15 if i0>0 else 0; t=g["s"]
        while t>lo and not quiet(t-0.01): t-=0.01
        hd=t-0.08
        if t-0.3>lo and sm[ix(t-0.25):ix(t-0.03)].max()>=np.median(sm[ix(t-0.6):ix(t)])+5: hd=min(hd,fade_start(t,lo)-0.06)
        g["s"]=max(lo,hd)
        if i0>0 and i0-1 in DEL:   # after a cut word: start at the kept word's onset, skipping a breath or noise left between (her 1103-5 fix)
            k0,k1=ix(max(lo,W[i0]["s"]-0.6)),ix(W[i0]["s"]+0.1); q=0; onset=None
            for j in range(k0,k1):
                q=q+1 if sm[j]<th[j] else 0
                if q>=8: onset=j+1   # end of the last quiet run of >=80 ms before the word
            if onset is not None: g["s"]=max(g["s"],onset/100-0.08)
        if i1+1<len(W) and i1+1 in DEL:   # before a cut word: end where the kept word fades (her IMG_0959 fix: a word's end time runs to the next word, so wave noise rode to the cut)
            k0,k1=ix(W[i1]["s"]+0.12),ix(g["e"]); q=0
            for j in range(k0,k1):
                q=q+1 if sm[j]<th[j] else 0
                if q>=15:   # soft tail kept to real silence, but never past the cut word's start
                    cw=W[i1+1]["s"]-0.03; g["e"]=min(g["e"],cw,max((j-14)/100+0.18,fade_end((j-14)/100,cw)+0.10)); break   # 150 ms of quiet; 0.18 s tail keeps a soft t/s ending
    for k in range(1,len(segs)):
        if segs[k]["s"]<segs[k-1]["e"]: segs[k]["s"]=segs[k-1]["e"]
    for a,b in KP:   # a kept pause between two phrases: join them so the whole beat stays
        for k in range(len(segs)-1,0,-1):
            if segs[k-1]["e"]<=b and segs[k]["s"]>=a and segs[k]["s"]-segs[k-1]["e"]<3 and segs[k]["first"]==segs[k-1]["last"]+1: segs[k-1].update(e=segs[k]["e"],last=segs[k]["last"]); del segs[k]
    out=[]
    for g in segs:
        parts=[(g["s"],g["e"])]
        for a,b in E.get("delete_times",[]):
            np_=[]
            for x,y in parts:
                if b<=x or a>=y: np_.append((x,y))
                else:
                    if a>x: np_.append((x,a))
                    if b<y: np_.append((b,y))
            parts=np_
        out+=[{"s":x,"e":y} for x,y in parts if y-x>0.05]
    MP=E.get("max_pause",0.2)   # her CapCut edit: dead air squeezed to a short breath everywhere
    BEAT=0.57   # longest kept beat (keep_pauses); she trimmed a 1.1 s beat to 0.57 s in 1108-9 (2026-11-11)
    if MP:
        o2=[]
        for g in out:
            x,y=g["s"],g["e"]; q=[quiet(t) for t in np.arange(x,y,0.01)]; runs=[]; i=0
            while i<len(q):
                if q[i]:
                    j=i
                    while j<len(q) and q[j]: j+=1
                    runs.append((x+i*0.01,x+j*0.01)); i=j
                else: i+=1
            pieces=[[x,y]]
            for qa_,qb_ in runs:
                # a word starting well inside the run is soft speech: leave it. One in the last 0.3 s is usually an early ASR timestamp
                # (slow, noisy speech in IMG_0959 kept 0.4-0.8 s pauses this way), so squeeze it but start 40 ms before that timestamp
                # (her 1108-9 fix, 2026-11-11: ASR often puts the next word's timestamp inside the silence before it, which kept 0.55-0.7 s
                # of dead air at the start and mid-sentence; it only counts as soft speech when there's sound within 0.3 s after it)
                soft=[w for w in WS if qa_+0.03<w<qb_ and max(sm[ix(w):max(ix(w)+1,ix(min(qb_-0.03,w+0.3)))])>=th[ix(w)]-2]
                if qb_-qa_<MP or any(qa_+0.03<w<qb_-0.3 for w in soft): continue
                if any(qa_<b and qb_>a for a,b in KP):   # a kept beat (smile, smirk, dramatic pause) stays, but at most ~0.57 s:
                    if qb_-qa_<=BEAT+0.05: continue    # 0.4 s after the line (the reaction) + 0.17 s before the next (her 1108-9 trim of a 1.1 s beat)
                    if qa_<=x+0.011 or qb_>=y-0.011: continue
                    pieces[-1][1]=qa_+0.40; pieces.append([qb_-0.17,y]); continue
                # follow a soft ending/onset only when it is a real bump over the pause's own level ("ha-ppy": the "py" is 7 dB, the "s" of "fights?" 6 dB over
                # its pause); a steady breath or room hum is not (1108-1 test: -48..-50 dB hum after "thing" kept 0.4 s of dead air)
                # (the bump is measured against the 0.6 s after/before it, the same as when the phrase edges are set)
                bump=lambda u,v,m: sm[ix(u):max(ix(u)+1,ix(v))].max()>=np.median(sm[ix(m[0]):max(ix(m[0])+1,ix(m[1]))])+5
                lead=min([qb_-0.08]+([fade_start(qb_,qa_)-0.06] if bump(qb_-0.25,qb_-0.03,(qb_-0.6,qb_)) else [])+[w-0.04 for w in soft])
                tail=max(qa_+0.12,fade_end(qa_,y)+0.10 if bump(qa_+0.03,qa_+0.25,(qa_,qa_+0.6)) else 0)
                # 0.12 s of tail after the voice fades, 0.08 s of lead-in: ~0.2 s thinking pause, like her CapCut re-cut
                if qa_<=x+0.011: pieces[-1][0]=max(pieces[-1][0],lead)
                elif qb_>=y-0.011: pieces[-1][1]=min(pieces[-1][1],tail)
                elif lead<=tail: continue   # nothing left to squeeze once the soft tail and onset are kept
                else: pieces[-1][1]=tail; pieces.append([lead,y])
            o2+=[{"s":u,"e":v} for u,v in pieces if v-u>0.05]
        out=o2
    if wav: out=valley_edges(out,W,DEL,sm,wav)
    F=1/fps
    for g in out: g["s"]=round(g["s"]/F)*F; g["e"]=round(g["e"]/F)*F
    return [g for g in out if g["e"]>g["s"]]

def valley_edges(out,W,DEL,sm,wav):
    """A join next to a cut word lands in the quiet gap, not on a sliver of the cut word (her 1108-5 re-cut, 2026-12-04:
    "VERY poorly cut"). ASR word times are often 0.1-0.25 s off, so a piece that ended at the cut word's start ran into the
    start of the "uh" / "And" / "um" being cut, and one that started at the kept word's start kept the tail of the cut word
    before it: short audible slivers. Her fixes all put the edge in the silence between the two sounds (-47..-60 dB).
    So, only at joins with cut words in between: if the edge sits on sound (>= 12 dB over the quietest point within ~0.35 s
    on the kept side, and that point is real quiet, <= -32 dB) and the stretch between that gap and the edge is VOICED (a
    vowel/nasal sliver: spectral centroid < 2.2 kHz, pitch correlation >= 0.5), the edge moves to the gap (end: where the gap
    begins + 0.03 s; start: where it ends - 0.03 s). An unvoiced stretch is a soft s/t/k ending of the kept word: kept (a first
    version without this check turned "efforts" into "effort" and chopped "you're just not" in 1108-3)."""
    import numpy as np, soundfile as sf
    A,sr=sf.read(wav,dtype="float32")
    ix=lambda t: min(len(sm)-1,max(0,int(round(t*100))))
    KW=[w for i,w in enumerate(W) if i not in DEL]; DW=[w for i,w in enumerate(W) if i in DEL]
    nw=lambda w: re.sub(r"[^a-z']","",w["w"].lower())
    def voiced(a,b):
        x=A[int(a*sr):int(b*sr)]
        if len(x)<int(0.03*sr): return False
        x=x-x.mean(); S=np.abs(np.fft.rfft(x*np.hanning(len(x))))+1e-9; f=np.fft.rfftfreq(len(x),1/sr)
        ac=np.correlate(x,x,"full")[len(x)-1:]; ac=ac/(ac[0]+1e-9); lo,hi=sr//400,min(len(ac)-1,sr//80)
        return (S*f).sum()/S.sum()<2200 and hi>lo and ac[lo:hi].max()>=0.5
    def fix(t,lo,hi,end):
        if hi-lo<0.05: return t
        a,b=ix(lo),ix(hi); seg=sm[a:b+1]
        if not len(seg): return t
        k=int(np.argmin(seg)); mn=float(seg[k])
        if mn>-32 or sm[ix(t)]<mn+12: return t   # no real gap here, or the edge is already quiet
        g0=g1=a+k   # the gap around the quietest point
        while g0-1>=a and sm[g0-1]<=mn+10: g0-=1
        while g1+1<=b and sm[g1+1]<=mn+10: g1+=1
        if end: return min(t,g0/100+0.03) if voiced(g1/100,t) else t   # sliver = from the gap's end to the edge
        return max(t,g1/100-0.03) if voiced(t,g0/100) else t           # sliver = from the edge to the gap's start
    for k,g in enumerate(out):
        inn=[w for w in KW if g["s"]<=(w["s"]+w["e"])/2<g["e"]]
        if not inn: continue
        # not at a repeat ("I [I]", "[you] you"): the cut and kept word sound the same, so the sliver may be the kept word
        cutA=[w for w in DW if k+1<len(out) and g["e"]-0.3<(w["s"]+w["e"])/2<out[k+1]["s"]+0.3]
        cutB=[w for w in DW if k>0 and out[k-1]["e"]-0.3<(w["s"]+w["e"])/2<g["s"]+0.3]
        if cutA and nw(cutA[0])!=nw(inn[-1]):   # end edge, a cut word follows
            w=inn[-1]; e=fix(g["e"],max(w["s"]+0.5*(w["e"]-w["s"]),g["e"]-0.35),g["e"],True)
            if e!=g["e"]: print(f"  join at {g['e']:.2f}s was on the start of a cut word: moved to the gap at {e:.2f}s"); g["e"]=e
        if cutB and nw(cutB[-1])!=nw(inn[0]):   # start edge, a cut word precedes
            w=inn[0]; s=fix(g["s"],g["s"],min(g["s"]+0.35,w["s"]+0.05),False)   # not into the kept word (a "p" closure in "people" looked like the gap)
            if s!=g["s"]: print(f"  join at {g['s']:.2f}s was on the end of a cut word: moved to the gap at {s:.2f}s"); g["s"]=s
    return [g for g in out if g["e"]-g["s"]>0.05]

def plan(wd):
    import numpy as np
    M=J(f"{wd}/meta.json"); D=J(f"{wd}/words.json"); E=J(f"{wd}/edits.json"); W=D["words"]; dur=D["dur"]
    if E.get("keep"):   # her cuts from the Cut Editor: rendered exactly as she set them
        segs=merge_keep(E["keep"],dur); print(f"using her cuts from the Cut Editor ({len(segs)} pieces)")
    else:
        E=phantoms(W,E,f"{wd}/a16.wav")
        segs=auto_segs(W,dur,E,db10(f"{wd}/a16.wav"),M["fps"],f"{wd}/a16.wav")
    inside=lambda t: any(g["s"]<=t<g["e"] for g in segs)
    DEL=set(i for i,w in enumerate(W) if not inside((w["s"]+min(w["e"],w["s"]+0.6))/2))
    shh=M["h"]; sw=M["w"]
    def m(t):
        acc=0
        for g in segs:
            if t<g["s"]: return acc
            if t<g["e"]: return acc+t-g["s"]
            acc+=g["e"]-g["s"]
        return acc
    off=[0.0]
    for g in segs: off.append(off[-1]+g["e"]-g["s"])
    # zoom: toggle in/out at a cut at most every ~8-10s
    z=[0]*len(segs); cur=0; last=0.0
    for k in range(len(segs)):
        if k>0 and off[k]-last>=8 and segs[k]["e"]-segs[k]["s"]>=1.5: cur=1-cur; last=off[k]
        z[k]=cur
    if not E.get("zoom",False): z=[0]*len(segs)   # cleanup pass: no zooms unless asked (visuals are a later step)
    events=[]
    for c in E.get("cards",[]): events.append(dict(c,t=m(W[c["word"]]["s"])))
    # chunks of ~35s output so each render fits in one shell call
    chunks=[]; a=0
    for k in range(1,len(segs)+1):
        if k==len(segs) or off[k]-off[a]>=35: chunks.append((a,k)); a=k
    anc=[None]*len(segs); ovy={}
    if any(z) or E.get("hook") or events:   # legacy overlays/zooms only: find the face
        import cv2
        c1=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_frontalface_default.xml")
        c2=cv2.CascadeClassifier(cv2.data.haarcascades+"haarcascade_profileface.xml")
        cap=cv2.VideoCapture(M["src"]); FC=[]; q=540/sw
        for g in segs:
            pts=[]
            for t in np.linspace(g["s"]+0.1,max(g["s"]+0.1,g["e"]-0.1),5):
                cap.set(cv2.CAP_PROP_POS_MSEC,t*1000); ok,f=cap.read()
                if not ok: continue
                if f.shape[1]!=sw: f=cv2.resize(f,(sw,shh))
                gimg=cv2.cvtColor(cv2.resize(f,(540,int(shh*q))),cv2.COLOR_BGR2GRAY)
                fs=list(c1.detectMultiScale(gimg,1.1,5,minSize=(int(90*sw/1080*q*2),)*2)) or list(c2.detectMultiScale(gimg,1.1,5,minSize=(int(90*sw/1080*q*2),)*2))
                if fs:
                    x,y,w,h=max(fs,key=lambda r:r[2]); pts.append(((x+w/2)/q,(y+h/2)/q,h/q))
            FC.append(np.median(np.array(pts),axis=0).tolist() if pts else None)
        good=[f for f in FC if f and f[1]<shh*0.55]
        gx,gy,gh=np.median(np.array(good),axis=0) if good else (sw/2,shh*0.45,shh*0.19)
        k=0
        while k<len(segs):
            j=k
            while j+1<len(segs) and z[j+1]==z[k]: j+=1
            pts=[FC[i] for i in range(k,j+1) if FC[i] and FC[i][1]<shh*0.55] or [[gx,gy,gh]]
            cx,cy,_=np.median(np.array(pts),axis=0)
            for i in range(k,j+1): anc[i]=(float(cx),float(min(shh*0.8,cy+1.1*gh)))
            k=j+1
        sc=sw/1080; Zf=1.22
        def face_band(t0,t1):
            ks=[k for k in range(len(segs)) if off[k+1]>t0 and off[k]<t1]
            pts=[(FC[k],k) for k in ks if FC[k] and FC[k][1]<shh*0.55] or [([gx,gy,gh],ks[0] if ks else 0)]
            tops=[];bots=[]
            for (cx,cy,h),k in pts:
                top,bot=cy-1.0*h,cy+0.55*h
                if z[k]: ay=anc[k][1]; top,bot=ay+(top-ay)*Zf,ay+(bot-ay)*Zf
                tops.append(top); bots.append(bot)
            return min(tops),max(bots)
        def place(t0,t1,oh,default):
            ft,fb=face_band(t0,t1); mg=30*sc; safe=150*sc
            if default+oh+mg<=ft: return int(default)
            if ft-oh-mg>=safe: return int(ft-oh-mg)
            return int(min(shh-0.25*shh-oh,fb+mg))
        if E.get("hook"): ovy["hook"]=place(0.15,2.9,370*sc,230*sc)
        for n_,e in enumerate(events): ovy[f"card{n_}"]=place(e["t"]-0.1,e["t"]+4.2,270*sc,300*sc)
    P={"segs":segs,"off":off,"z":z,"anc":anc,"events":events,"hook":E.get("hook"),"chunks":chunks,"ovy":ovy,"speed":float(E.get("speed",1.0)),"crop":E.get("crop")}
    W_(f"{wd}/plan.json",P)
    if E.get("hook") or events: make_cards(wd,M,P)
    L=off[-1]/P["speed"]; lines=[f"Original {int(dur//60)}:{dur%60:04.1f} -> edited {int(L//60)}:{L%60:04.1f}"+(f" (at {P['speed']}x)" if P["speed"]!=1 else ""),"Removed (timestamps in the original):"]
    i=0
    while i<len(W):   # list every removed run of words (works for both auto and her cuts)
        if i in DEL:
            j=i
            while j+1<len(W) and j+1 in DEL: j+=1
            lines.append(f"{int(W[i]['s']//60)}:{W[i]['s']%60:05.2f}  \"{' '.join(W[x]['w'] for x in range(i,j+1))}\""); i=j+1
        else: i+=1
    open(f"{wd}/cutlist.txt","w").write("\n".join(lines)+"\n")
    print(f"{len(segs)} segments, {off[-1]:.2f}s of {dur:.1f}s (expected frames {round(off[-1]*M['fps'])}); chunks={len(chunks)}")
    print("KEPT TEXT:"," ".join(w["w"] for i,w in enumerate(W) if i not in DEL))
    for c in lint_kept(W,DEL): print("  CHECK:",c)

def pauses(wd):
    """Every pause >=0.4s between two kept words (raw time), with a frame strip (WD/pauses.jpg, 3 frames per pause) so Claude
    can spot a smile, smirk or gesture and keep that beat via edits.json "keep_pauses". Thinking pauses stay squeezed."""
    import numpy as np, cv2
    M=J(f"{wd}/meta.json"); D=J(f"{wd}/words.json"); P=J(f"{wd}/plan.json"); W=D["words"]; db=db10(f"{wd}/a16.wav"); sm,th=pause_level(db)
    inside=lambda t: any(g["s"]<=t<g["e"] for g in P["segs"]); kept=[i for i,w in enumerate(W) if inside((w["s"]+min(w["e"],w["s"]+0.6))/2)]
    out=[]
    for i,j in zip(kept,kept[1:]):
        if j!=i+1: continue
        a,b=W[i]["s"]+0.1,W[j]["s"]; best=(0,0,0); st=None
        for k in range(int(a*100),int(b*100)+1):
            q=k<int(b*100) and sm[min(k,len(sm)-1)]<th[min(k,len(th)-1)]
            if q and st is None: st=k
            if not q and st is not None:
                if k-st>best[0]: best=(k-st,st,k)
                st=None
        if best[0]>=40: out.append((best[1]/100,best[2]/100,W[i]["w"],W[j]["w"]))
    cap=cv2.VideoCapture(M["src"]); tiles=[]
    for n,(a,b,w1,w2) in enumerate(out):
        print(f"#{n:2d} {a:7.2f}-{b:7.2f} ({b-a:.2f}s)  {w1} | {w2}")
        row=[]
        for t in (a+0.05,(a+b)/2,b-0.05):
            cap.set(cv2.CAP_PROP_POS_MSEC,t*1000); ok,f=cap.read()
            f=cv2.resize(f,(120,int(120*f.shape[0]/f.shape[1]))) if ok else np.zeros((213,120,3),np.uint8); row.append(f)
        r=np.hstack(row); cv2.putText(r,f"#{n}",(4,18),cv2.FONT_HERSHEY_SIMPLEX,0.6,(0,255,255),2); tiles.append(r)
    if tiles:
        cols=4; tiles+=[np.zeros_like(tiles[0])]*((-len(tiles))%cols)
        cv2.imwrite(f"{wd}/pauses.jpg",np.vstack([np.hstack(tiles[i:i+cols]) for i in range(0,len(tiles),cols)]))
        print("frame strip:",f"{wd}/pauses.jpg")

def hexrgb(h): h=h.lstrip("#"); return tuple(int(h[i:i+2],16) for i in (0,2,4))
def make_cards(wd,M,P):
    from PIL import Image,ImageDraw,ImageFont,ImageFilter
    s=M["w"]/1080
    def shadowed(W,H,r):
        im=Image.new("RGBA",(W+40,H+40),(0,0,0,0)); shd=Image.new("RGBA",im.size,(0,0,0,0))
        ImageDraw.Draw(shd).rounded_rectangle((24,28,W+24,H+28),r,fill=(0,0,0,90)); im.alpha_composite(shd.filter(ImageFilter.GaussianBlur(12))); return im
    for n,c in enumerate(P["events"]):
        bg=hexrgb(c.get("bg","#111111")); fg=hexrgb(c.get("fg","#FFFFFF")); bg2=hexrgb(c["bg2"]) if c.get("bg2") else None
        nf=ImageFont.truetype(FONT,112 if len(c["name"])<9 else 96); tmp=ImageDraw.Draw(Image.new("RGB",(1,1)))
        W=max(820,int(300+tmp.textlength(c["name"],font=nf)+70)); H=230; im=shadowed(W,H,60)
        body=Image.new("RGBA",(W,H),bg+(255,))
        if bg2:
            g=Image.new("RGBA",(W,1))
            for x in range(W): t=x/(W-1); g.putpixel((x,0),tuple(int(bg[i]*(1-t)+bg2[i]*t) for i in range(3))+(255,))
            body=g.resize((W,H))
        mk=Image.new("L",(W,H),0); ImageDraw.Draw(mk).rounded_rectangle((0,0,W-1,H-1),60,fill=255); im.paste(body,(20,20),mk)
        d=ImageDraw.Draw(im); x0=50
        if c.get("label"):
            d.rounded_rectangle((50,55,220,225),45,fill=fg); d.text((135,140),c["label"],font=ImageFont.truetype(FONT,78),fill=bg,anchor="mm"); x0=260
        d.text((x0,140),c["name"],font=nf,fill=fg,anchor="lm")
        im.resize((int(im.width*s),int(im.height*s))).save(f"{wd}/card{n}.png")
    if P["hook"]:
        l1,l2=(P["hook"]+[""])[:2]; W,H=980,330; im=shadowed(W,H,56); d=ImageDraw.Draw(im)
        d.rounded_rectangle((20,20,W+20,H+20),56,fill=(255,255,255,245))
        d.text((W/2+20,135 if l2 else 185),l1,font=ImageFont.truetype(FONT,96 if len(l1)<18 else 80),fill=(20,20,20),anchor="mm")
        if l2: d.text((W/2+20,250),l2,font=ImageFont.truetype(FONT,84),fill=(232,44,110),anchor="mm")
        im.resize((int(im.width*s),int(im.height*s))).save(f"{wd}/hook.png")


# "studio voice": rumble HPF, noise remover, de-box, presence, air, compression, de-ess (loudness -14 LUFS is set after cutting)
STUDIO="highpass=f=85:poles=2,{nr}equalizer=f=250:t=q:w=1.2:g=-3,equalizer=f=3200:t=q:w=1.0:g=3.5,highshelf=f=6500:g=4,acompressor=threshold=-26dB:ratio=3:attack=8:release=120:makeup=4dB:knee=4,deesser=i=0.4"
# background-noise remover, per video (2026-11-11): "off" for a good mic or audio she already cleaned in CapCut (the rest of
# the studio voice stays), "standard" = the chain used until then, "strong" = her pick for the noisy 1108-9 (sample B)
NOISE={"off":"","standard":"arnndn=m={rnn}:mix=0.85,","strong":"arnndn=m={rnn}:mix=1.0,afftdn=nr=10:nf=-42:tn=1,"}
FADE=0.012   # tiny fade at every cut edge (the Cut Editor preview uses the same)

def heard_floor(wav,span=None):
    """Background as she'd hear it: pause loudness (dB) once the voice is at -14 LUFS. 0.35 s median so only real pauses
    count, 10th percentile inside the speaking span (silence before the first and after the last word doesn't count)."""
    import numpy as np
    from numpy.lib.stride_tricks import sliding_window_view
    t=subprocess.run(["ffmpeg","-hide_banner","-i",wav,"-af","ebur128","-f","null","-"],capture_output=True,text=True).stderr
    g=-14-float(re.findall(r"I:\s+(-?[\d.]+) LUFS",t)[-1])
    a=np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",wav,"-ac","1","-ar","16000","-f","s16le","-"],capture_output=True,check=True).stdout,np.int16).astype(np.float32)/32768
    n=len(a)//800; db=10*np.log10((a[:n*800].reshape(n,800)**2).mean(1)+1e-12)+g
    if span: db=db[int(span[0]*20):int(span[1]*20)] if span[1]-span[0]>2 else db
    return round(float(np.percentile(np.median(sliding_window_view(db,7),axis=1),10)),1)

def noise_pick(fl):
    """Auto pick from what each level achieves on THIS video (calibrated 2026-11-11 on her 16 raws: 1108-9 at standard
    left -32 dB in the pauses and she found it noisy; 1108-4 at -37 was fine)."""
    if fl["standard"]>-35 and fl["standard"]-fl["strong"]>=5: return "strong"   # still audible, and strong really removes more
    if fl["off"]<=-45 or fl["off"]-fl["standard"]<2.5: return "off"   # already quiet, or nothing steady for the remover to take out
    return "standard"

def noise_level(wd):
    """The noise level for this work dir: her choice (edits.json "noise", from the cut project) or the auto pick (saved in meta.json)."""
    E=J(f"{wd}/edits.json") if os.path.exists(f"{wd}/edits.json") else {}
    if E.get("noise")=="asis": return "asis"   # a repost: her posted sound, untouched (see repost)
    if E.get("noise") in NOISE: return E["noise"]
    M=J(f"{wd}/meta.json")
    if "noise" not in M:
        D=J(f"{wd}/words.json") if os.path.exists(f"{wd}/words.json") else {}; Wd=D.get("words") or []
        span=(Wd[0]["s"],Wd[-1]["e"]) if Wd else None
        fl={k:heard_floor(voice(wd,k),span) for k in NOISE}
        M=J(f"{wd}/meta.json"); M["noise"]={"level":noise_pick(fl),"floor":fl,"auto":True}; W_(f"{wd}/meta.json",M)
        print(f"background noise in the pauses (off/standard/strong): {fl['off']}/{fl['standard']}/{fl['strong']} dB -> {M['noise']['level']}")
    return M["noise"]["level"]

def voice(wd,level=None):
    """Studio voice on the WHOLE raw take, before cutting. The Cut Editor plays this same file, so the preview sounds like the render."""
    M=J(f"{wd}/meta.json"); level=level or noise_level(wd); out=f"{wd}/voice_{level}.wav"
    if os.path.exists(out) and os.path.getsize(out)>1000: return out
    if level=="asis":   # repost: the posted sound as it is (music in stereo stays stereo), no filters at all
        sh(["ffmpeg","-v","error","-y","-i",M["src"],"-vn","-ac","2","-ar","48000","-c:a","pcm_s16le",out]); return out
    rnn=RNN if os.path.exists(RNN) else f"{DEFAULT_TOOLS}/sh.rnnn"
    sh(["ffmpeg","-v","error","-y","-i",M["src"],"-vn","-af","aresample=48000,aformat=sample_fmts=fltp:channel_layouts=mono,"+STUDIO.format(nr=NOISE[level].format(rnn=rnn)),"-ar","48000","-c:a","pcm_s16le",out])
    return out

def audio(wd):
    M=J(f"{wd}/meta.json"); P=J(f"{wd}/plan.json"); v=voice(wd); f=[]; asis=noise_level(wd)=="asis"
    for k,g in enumerate(P["segs"]):
        a,b=g["s"],g["e"]; L=b-a; fd=min(FADE,L/3)
        f.append(f"[0:a]atrim=start={a:.5f}:end={b:.5f},asetpts=PTS-STARTPTS,afade=t=in:d={fd:.3f},afade=t=out:st={L-fd:.5f}:d={fd:.3f}[a{k}]")
    f.append("".join(f"[a{k}]" for k in range(len(P["segs"])))+f"concat=n={len(P['segs'])}:v=0:a=1[a]")
    open(f"{wd}/fa.txt","w").write(";".join(f))
    sh(["ffmpeg","-v","error","-y","-i",v,"-/filter_complex",f"{wd}/fa.txt","-map","[a]","-ac","2" if asis else "1","-ar","48000",f"{wd}/cut.wav"])
    S=P.get("speed",1.0); pre=f"{wd}/cut.wav"
    if S!=1:   # only when she asks for a speed-up (pitch preserved)
        sh(["ffmpeg","-v","error","-y","-i",pre,"-af",f"atempo={S}",f"{wd}/pre.wav"]); pre=f"{wd}/pre.wav"
    if asis:   # repost: only her cuts (with the tiny fades at the joins), no loudness change
        sh(["ffmpeg","-v","error","-y","-i",pre,"-ar","48000","-c:a","aac","-b:a","192k",f"{wd}/audio.m4a"]); print("audio ok (as posted)"); return
    t=subprocess.run(["ffmpeg","-hide_banner","-i",pre,"-af","loudnorm=I=-14:TP=-1.5:LRA=7:print_format=json","-f","null","-"],capture_output=True,text=True).stderr
    j=json.loads(t[t.rindex("{"):t.rindex("}")+1])
    LN=f"loudnorm=I=-14:TP=-1.5:LRA=7:measured_I={j['input_i']}:measured_TP={j['input_tp']}:measured_LRA={j['input_lra']}:measured_thresh={j['input_thresh']}:offset={j['target_offset']}:linear=true"
    sh(["ffmpeg","-v","error","-y","-i",pre,"-af",LN,"-ar","48000","-c:a","aac","-b:a","192k",f"{wd}/audio.m4a"]); print("audio ok")

def outframes(P,fps): return [round(o*fps) for o in P["off"]]   # cumulative output frame at each segment start

def chunk(wd,n):
    M=J(f"{wd}/meta.json"); P=J(f"{wd}/plan.json"); i0,i1=P["chunks"][n]
    segs,off,z,anc=P["segs"],P["off"],P["z"],P["anc"]; sub=segs[i0:i1]; O=off[i0]; Dd=off[i1]-O
    VW,VH,fps=M["w"],M["h"],M["fps"]; Z=1.22; s=VW/1080; C=outframes(P,fps)
    t0=max(0,sub[0]["s"]-1); f=[]; labs=[]
    for k,g in enumerate(sub):
        gi=i0+k; nk=C[gi+1]-C[gi]
        if nk<=0: continue
        zz=""
        if z[gi] or (gi>0 and z[gi-1]):
            zp=Z if (gi>0 and z[gi-1]) else 1.0; zn=Z if z[gi] else 1.0
            ax,ay=anc[gi] if z[gi] else anc[max(gi-1,0)]
            if zp==zn: ZE=f"{zn}"
            else: X="min(t/0.7,1)"; ZE=f"({zp}+({zn-zp:.4f})*{X}*{X}*(3-2*{X}))"
            # NB: crop x/y must NOT use iw/ih (ffmpeg keeps the first frame's size); fixed-point zoom on the anchor
            zz=(f",scale=w='trunc({VW}*{ZE}/2)*2':h='trunc({VH}*{ZE}/2)*2':eval=frame:flags=bicubic"
                f",crop={VW}:{VH}:x='{ax:.1f}*({ZE}-1)':y='{ay:.1f}*({ZE}-1)'")
        # frame-exact: the source frames nearest the cut, and exactly nk frames so video never drifts from the audio
        st=(round(g["s"]*fps)-0.5)/fps-t0
        f.append(f"[0:v]trim=start={max(0,st):.5f}:end={st+nk/fps:.5f},setpts=N/({fps}*TB){zz},tpad=stop_mode=clone:stop=3,trim=end_frame={nk},setsar=1[v{k}]"); labs.append(f"[v{k}]")
    f.append("".join(labs)+f"concat=n={len(labs)}:v=1:a=0[b0]")
    if P.get("crop"):   # [x,y,w,h] raw pixels, scaled back to full size: hides a recording-app watermark (BIGVU, 2026-12-07)
        x,y,w,h=P["crop"]; f.append(f"[b0]crop={w}:{h}:{x}:{y},scale={VW}:{VH}:flags=lanczos,setsar=1[b0c]")
    OV=[]; OY=P.get("ovy",{})
    if P["hook"]: OV.append((f"{wd}/hook.png",0.15,2.9,"top",OY.get("hook")))
    for n2,e in enumerate(P["events"]): OV.append((f"{wd}/card{n2}.png",e["t"]-0.1,e["t"]+4.2,"left",OY.get(f"card{n2}")))
    inputs=[]; last="b0c" if P.get("crop") else "b0"; q=0
    for png,a,b,kind,oy in OV:
        if b<O or a>O+Dd: continue
        q+=1; inputs+=["-loop","1","-framerate",str(fps),"-t",f"{Dd+1:.2f}","-i",png]
        T=f"(t+{O:.4f})"; ai=0.4; ao=0.35
        if kind=="left":
            X=int(60*s); Y=oy if oy is not None else int(300*s)
            x=f"if(lt({T},{a+ai:.3f}),-w+({X}+w)*(1-pow(1-({T}-{a:.3f})/{ai},3)),if(gt({T},{b-ao:.3f}),{X}-({X}+w)*pow(({T}-{b-ao:.3f})/{ao},3),{X}))"; y=str(Y)
        else:
            Y=oy if oy is not None else int(230*s); x="(W-w)/2"
            y=f"if(lt({T},{a+ai:.3f}),-h+({Y}+h)*(1-pow(1-({T}-{a:.3f})/{ai},3)),if(gt({T},{b-ao:.3f}),{Y}-({Y}+h)*pow(({T}-{b-ao:.3f})/{ao},3),{Y}))"
        f.append(f"[{last}][{q}:v]overlay=x='{x}':y='{y}':enable='between({T},{a:.3f},{b:.3f})':eval=frame:shortest=1[o{q}]"); last=f"o{q}"
    S=P.get("speed",1.0); nfr=round(C[i1]/S)-round(C[i0]/S)
    if S!=1: f.append(f"[{last}]setpts=PTS/{S}[spd]"); last="spd"
    open(f"{wd}/fv{n}.txt","w").write(";".join(f))
    sh(["ffmpeg","-y","-v","error","-ss",f"{t0:.3f}","-t",f"{sub[-1]['e']-t0+0.5:.3f}","-i",M["src"]]+inputs+["-/filter_complex",f"{wd}/fv{n}.txt","-map",f"[{last}]","-an","-c:v","h264_videotoolbox","-b:v","16M","-allow_sw","0","-pix_fmt","yuv420p","-colorspace","bt709","-color_primaries","bt709","-color_trc","bt709","-r",str(fps),"-frames:v",str(nfr),f"{wd}/part_{n:03d}.mp4"])
    print(f"chunk {n}/{len(P['chunks'])-1} ok")

def assemble(wd,out):
    P=J(f"{wd}/plan.json"); M=J(f"{wd}/meta.json")
    with open(f"{wd}/list.txt","w") as f:
        for n in range(len(P["chunks"])): f.write(f"file 'part_{n:03d}.mp4'\n")
    sh(["ffmpeg","-y","-v","error","-f","concat","-safe","0","-i",f"{wd}/list.txt","-i",f"{wd}/audio.m4a","-map","0:v","-map","1:a","-c","copy","-map_metadata","-1","-movflags","+faststart",out])
    nf=int(subprocess.run(["ffprobe","-v","error","-count_packets","-select_streams","v","-show_entries","stream=nb_read_packets","-of","csv=p=0",out],capture_output=True,text=True).stdout)
    exp=round(outframes(P,M["fps"])[-1]/P.get("speed",1.0))
    print(f"assembled {out}: {nf} frames (expected {exp}) {'OK' if nf==exp else 'MISMATCH'}")
    return nf==exp

def qa(wd,out):
    P=J(f"{wd}/plan.json"); M=J(f"{wd}/meta.json"); fps=M["fps"]
    sh(["ffmpeg","-v","error","-y","-i",out,"-vn","-ac","1","-ar","16000",f"{wd}/qa.wav"])
    words,_,_=verbatim_words(f"{wd}/qa.wav")
    report(wd,words,db10(f"{wd}/qa.wav"),"FINAL TRANSCRIPT")
    off,z=P["off"],P["z"]; ts=[off[k]+1.5 for k in range(1,len(z)) if z[k] and not z[k-1]]
    ts+=[e["t"]+1 for e in P["events"]]+([1.5] if P["hook"] else [])
    ts=sorted(t/P.get("speed",1.0) for t in ts if t<off[-1])[:12]
    if not ts: L=off[-1]/P.get("speed",1.0); ts=[L*(i+0.5)/8 for i in range(8)]   # no overlays: sample evenly
    sel="+".join(f"eq(n\\,{int(t*fps)})" for t in ts)
    sh(["ffmpeg","-v","error","-y","-i",out,"-vf",f"select='{sel}',scale=200:-1,tile={len(ts)}x1","-frames:v","1",os.path.join(os.path.dirname(out),"_qa_frames.jpg")])
    print("contact sheet: _qa_frames.jpg")

# ---------------- checking the cut by ear (added 2026-11-08; were throwaway helpers until then) ----------------
CONNECTIVES={"and","then","now","but","so","because","or"}
def out2src(P,t):
    """Output time (seconds in the cut, after any speed-up) -> raw time, through plan.json."""
    t*=P.get("speed",1.0)
    for g,o in zip(P["segs"],P["off"]):
        if t<o+g["e"]-g["s"]: return round(g["s"]+max(0,t-o),2)
    return round(P["segs"][-1]["e"],2)

def report(wd,words,db,label):
    """What a viewer would trip on in a cut, from a re-transcription of it (words in output time, db = its 10 ms loudness).
    Gaps count real quiet (under the pause level), not word spacing: a stretched word ("reaaally") is sound, not dead air.
    Listed with raw times (src) so a fix goes straight into edits.json (delete_times) or the Cut Editor."""
    P=J(f"{wd}/plan.json"); E=J(f"{wd}/edits.json") if os.path.exists(f"{wd}/edits.json") else {}
    print(f"{label}:"," ".join(w["w"] for w in words))
    ws=[w["w"].lower().strip(",.?!") for w in words]
    print("fillers left:",[(round(w["s"],1),w["w"]) for w,x in zip(words,ws) if x in FILLERS])
    print("doubled words:",[(round(words[i]["s"],1),ws[i]) for i in range(1,len(ws)) if ws[i]==ws[i-1] and words[i-1]["w"][-1:] not in ".?!"])
    # quiet = within 8 dB of the local background (15th percentile over +-5 s), no fixed cap: the cut is loudness-normalized
    # and wave or wind noise never gets "quiet" (with pause_level's -34 dB cap my weak IMG_0959 cut showed 2 gaps instead of ~20)
    import numpy as np
    n=len(db); pts=np.arange(0,n,50); fl=np.array([np.percentile(db[max(0,i-500):min(n,i+500)],15) for i in pts])
    sm=np.median(np.lib.stride_tricks.sliding_window_view(np.pad(db,2,mode="edge"),5),axis=1)
    q=sm<np.interp(np.arange(n),pts,fl)+8; gaps=[]; slow=[]
    for i in range(1,len(words)):
        a,b=words[i-1]["s"],words[i]["s"]; quiet=q[int(a*100)+10:int(b*100)].sum()/100
        end=words[i-1]["w"][-1:] in ".?!"
        if quiet>(0.7 if end else 0.35):
            s0,s1=out2src(P,a),out2src(P,b)
            beat=any(k0<s1 and k1>s0 for k0,k1 in E.get("keep_pauses",[]))
            gaps.append(f"{a:.1f} {words[i-1]['w']} | {words[i]['w']}  quiet {quiet:.2f}s  src {s0}-{s1}"+(" (kept beat)" if beat else ""))
        elif b-a>0.9 and ws[i-1] in CONNECTIVES: slow.append(f"{a:.1f} {words[i-1]['w']}… ({b-a:.1f}s)")
    print("long gaps:"+("".join("\n  "+g for g in gaps) if gaps else " none"))
    if slow: print("drawn-out connectives (cut if the sentence works without):",", ".join(slow))

def hear(wd):
    """Re-transcribe the cut audio (WD/audio.m4a, right after `audio`, before the video render) and report it. Cheap: fix here, then render."""
    sh(["ffmpeg","-v","error","-y","-i",f"{wd}/audio.m4a","-ac","1","-ar","16000",f"{wd}/hear.wav"])
    report(wd,verbatim_words(f"{wd}/hear.wav")[0],db10(f"{wd}/hear.wav"),"HEARD")

def words(video,out):
    """Caption word timings of a CLEAN video for step 2: OUT = [{w,s,e}] in the clean video's time, printed as idx:word@start."""
    wav=out[:-5]+"_16k.wav"; sh(["ffmpeg","-v","error","-y","-i",video,"-vn","-ac","1","-ar","16000",wav])
    W=[{"w":x["w"],"s":round(x["s"],3),"e":round(x["e"],3)} for x in verbatim_words(wav)[0]]; W_(out,W); os.remove(wav)
    print(" ".join(f"{i}:{x['w']}@{x['s']:.2f}" for i,x in enumerate(W)))

def prof(wd,a,b,step=0.02):
    """Loudness of the RAW take around a spot (a..b raw seconds): words, kept pieces, dB every 20 ms, and the quietest points.
    Use it to put a delete_times edge at the quiet point right before a kept word (no slivers)."""
    import numpy as np
    db=db10(f"{wd}/a16.wav"); W=J(f"{wd}/words.json")["words"]
    if os.path.exists(f"{wd}/plan.json"):
        print("kept:",[(round(g["s"],2),round(g["e"],2)) for g in J(f"{wd}/plan.json")["segs"] if g["e"]>a and g["s"]<b])
    print("words:"," ".join(f"{i}:{w['w']}@{w['s']:.2f}" for i,w in enumerate(W) if w["e"]>a and w["s"]<b))
    n=max(1,round(step*100)); v=[(t/100,db[t:t+n].max()) for t in range(int(a*100),int(b*100),n)]
    for k in range(0,len(v),10): print("  "+" ".join(f"{t:.2f}:{x:.0f}" for t,x in v[k:k+10]))
    print("quietest:",", ".join(f"{t:.2f} ({x:.0f} dB)" for t,x in sorted(v,key=lambda p:p[1])[:3]))

# ---------------- Cut Editor round trip ----------------
VIDDIR=os.path.dirname(DEFAULT_TOOLS)   # her "AI agent video edit" folder
def code(name): return name.split(" ")[0]   # "1108-4 stop chasing" -> "1108-4": the prefix of the meta files (projects, cutlist, lists, thumbnails); videos and the transcript use the full name (her rule, 2026-11-13)

def vroot(name):   # main videos live in Videos/, trial reels in Trials/ (2026-12-28): a folder that exists in Trials/ is a trial
    return "Trials" if os.path.isdir(f"{VIDDIR}/Trials/{name}") else "Videos"
def edfiles(name):   # one folder per video: Videos|Trials/<name>/ (deliverables) and .../<name>/editor files/ (projects, proxy, voice)
    d=f"{VIDDIR}/{vroot(name)}/{name}/editor files"; os.makedirs(d,exist_ok=True); return d
def lint_kept(W,DEL):
    """Things her 1108-5 re-cut fixed by hand (2026-12-04) that a word-level cut plan can leave in: a doubled word ("the the",
    "my my"), a restart where the first try is a cut-off start of the next word ("what whatever"), "just" / "honestly" left in front
    of a restart ("we just we stay"), a sentence-opening And/So/But (her 1103-5 rule), and the last word of a cut sentence left
    stranded ("this way." cut, "way." kept). Printed after KEPT TEXT; decide each one by reading the sentence."""
    K=[i for i in range(len(W)) if i not in DEL]; n=lambda i: re.sub(r"[^a-z']","",W[i]["w"].lower()); out=[]
    for a,b in zip(K,K[1:]):
        x,y=n(a),n(b); at=f'{W[a]["s"]:.1f}s'
        if x and x==y and x not in ("that","had","very","so","bye","no","yes","yeah"): out.append(f'{at} doubled word "{W[a]["w"]} {W[b]["w"]}"')
        elif len(x)>=3 and y.startswith(x) and y!=x: out.append(f'{at} restart "{W[a]["w"]} {W[b]["w"]}" (first try cut off)')
    for j,(a,b) in enumerate(zip(K,K[1:])):
        if j+2<len(K) and n(b) in ("just","honestly","like") and n(a)==n(K[j+2]): out.append(f'{W[a]["s"]:.1f}s restart "{W[a]["w"]} {W[b]["w"]} {W[K[j+2]]["w"]}"')
    for j,i in enumerate(K):
        prev=K[j-1] if j else None; sent=prev is None or re.search(r"[.?!]$",W[prev]["w"])
        if i-1 in DEL and j+1<len(K) and n(i-1) and n(i-1)==n(K[j+1]) and n(i)!=n(i-1):   # "We [cut] just we": the restart's filler kept
            out.append(f'{W[i]["s"]:.1f}s "{W[i]["w"]}" left between a cut "{W[i-1]["w"]}" and its restart "{W[K[j+1]]["w"]}": part of the false start?')
        if sent and n(i) in ("and","so","but"): out.append(f'{W[i]["s"]:.1f}s sentence starts with "{W[i]["w"]}" (cut it unless it carries meaning)')
        if i-1 in DEL and re.search(r"[.?!]$",W[i]["w"]) and (prev is None or re.search(r"[.?!,]$",W[prev]["w"])):
            out.append(f'{W[i]["s"]:.1f}s "{W[i]["w"]}" kept alone after a cut: the end of a sentence that was cut?')
    return out

FILLERS={"um","uh","umm","uhm","hmm","mm","er","ah","erm"}
FILLER_PHRASES={"you know","i mean","like","basically","kind of","sort of","you see","right","okay so","so yeah"}
def _norm(w): return re.sub(r"[^a-z']","",w.lower())

def cut_reason(W,a,b):
    """Label for the Cut Editor (Claude should pass its own reason in edits.json; this is the fallback)."""
    t=[_norm(W[i]["w"]) for i in range(a,b+1)]; txt=" ".join(t)
    nxt=[_norm(W[i]["w"]) for i in range(b+1,min(len(W),b+1+max(3,len(t))))]
    soft={"you","know","like","kind","of","just","i","mean","so","basically","uh","um","and","yeah","right","sort"}
    strong={"um","uh","umm","uhm","hmm","mm","er","ah","know","like","basically","mean"}
    if all(x in FILLERS for x in t) or txt in FILLER_PHRASES or (len(t)<=4 and all(x in soft for x in t) and any(x in strong for x in t)): return "filler"
    if t==nxt[:len(t)]: return "repeat"
    if len(t)>=6: return "ramble"
    if t[0] in nxt[:3] or (len(t)>1 and t[1] in nxt[:3]): return "restart"
    if any(len(x)<=2 and x not in ("a","i","is","it","to","so","or","of","in","we","he","me","my","no","on","at","as","be","do","if","an","up","us") for x in t): return "stumble"
    return "trim"

def proxy(wd,name):
    """Small, quick-to-seek copy of the raw video for the Cut Editor (keyframe every 0.2s, no audio)."""
    M=J(f"{wd}/meta.json"); cd=edfiles(name); out=f"{cd}/proxy.mp4"
    sh(["ffmpeg","-v","error","-y","-i",M["src"],"-an","-vf","scale=540:-2","-c:v","libx264","-preset","veryfast","-tune","fastdecode","-crf","27","-g","6","-keyint_min","6","-sc_threshold","0","-pix_fmt","yuv420p","-movflags","+faststart",out])
    print("proxy ok",out)

def cutproject(wd,name,clean=None):
    """Write Videos/<name>/editor files/<code>_cut_project.json for the Cut Editor (raw-time words, loudness, Claude's cuts with reasons, the kept pieces)."""
    import shutil
    M=J(f"{wd}/meta.json"); D=J(f"{wd}/words.json"); P=J(f"{wd}/plan.json")
    E=J(f"{wd}/edits.json") if os.path.exists(f"{wd}/edits.json") else {}
    W=D["words"]; cd=edfiles(name)
    pj=f"{cd}/{code(name)}_cut_project.json"; old=J(pj) if os.path.exists(pj) else {}
    noise=voices(wd,cd,old)
    if not os.path.exists(f"{cd}/proxy.mp4"): proxy(wd,name)
    db=db10(f"{wd}/a16.wav") if os.path.exists(f"{wd}/a16.wav") else old["db"]; keep=[[round(g["s"],4),round(g["e"],4)] for g in P["segs"]]
    cuts=[]
    for d in E.get("delete_words",[]):
        a,b=d[0],d[1]; cuts.append({"a":a,"b":b,"why":d[2] if len(d)>2 else cut_reason(W,a,b)})
    if E.get("keep"): cuts=old.get("cuts",[])   # re-render of her cuts: keep Claude's original reasons
    proj={"version":1,"kind":"cut","name":name,"src":os.path.relpath(M["src"],VIDDIR),"proxy":f"{vroot(name)}/{name}/editor files/proxy.mp4","voice":f"{vroot(name)}/{name}/editor files/voice_{noise['level']}.wav",
          "voices":{k:f"{vroot(name)}/{name}/editor files/voice_{k}.wav" for k in (["asis"] if noise["level"]=="asis" else NOISE)},"noise":noise,"renderedNoise":noise["level"],
          "clean":clean or old.get("clean") or f"{vroot(name)}/{name}/{name}_clean.mp4","w":M["w"],"h":M["h"],"fps":M["fps"],"dur":D["dur"],
          "words":[{"w":w["w"],"s":round(w["s"],3),"e":round(w["e"],3)} for w in W],"db":[int(round(max(-90,x))) for x in db] if not isinstance(db,list) else db,
          "cuts":cuts,"keep":keep,"autoKeep":old.get("autoKeep") or keep,"renderedKeep":keep,"ignored":old.get("ignored",[]),
          "status":"rendered","savedAt":None}
    if E.get("crop") or old.get("crop"): proj["crop"]=E.get("crop") or old.get("crop")   # fromcut carries it into her re-renders
    W_(pj,proj); print("cut project:",pj,f"({len(keep)} pieces, {len(cuts)} cuts)")

def fromcut(projpath,wd):
    """Set up a work dir that renders her saved cuts exactly (then: plan, audio, chunk..., assemble, qa)."""
    import shutil
    P=J(projpath); src=os.path.join(VIDDIR,P["src"]); os.makedirs(wd,exist_ok=True); w,h,fps,dur=probe(src)
    W_(f"{wd}/meta.json",{"src":src,"w":w,"h":h,"fps":fps,"dur":dur})
    W_(f"{wd}/words.json",{"words":P["words"],"silences":[],"dur":P["dur"]})
    lv=(P.get("noise") or {}).get("level","standard")   # projects from before 2026-11-11 were all rendered with "standard"
    vp=os.path.join(VIDDIR,(P.get("voices") or {}).get(lv,P.get("voice","")))
    if os.path.isfile(vp): shutil.copy(vp,f"{wd}/voice_{lv}.wav")
    W_(f"{wd}/edits.json",{"keep":P["keep"],"noise":lv,**({"crop":P["crop"]} if P.get("crop") else {})})
    old,new=P.get("renderedKeep") or [],P["keep"]
    sg=lambda L:set((round(a,2),round(b,2)) for a,b in L)
    print(f"her cuts: {len(new)} pieces, {sum(b-a for a,b in new):.2f}s (last render {sum(b-a for a,b in old):.2f}s); pieces changed since the last render: {len(sg(new)-sg(old))}")
    if lv!=P.get("renderedNoise","standard"): print(f"background noise: {P.get('renderedNoise','standard')} -> {lv}")

def voices(wd,cd,old={}):
    """All three noise levels of the studio voice into the editor files, so the Video Editor can switch between them instantly
    (about 2 s per minute of raw video). Returns the cut project's noise setting: kept if she or Claude already chose one."""
    import shutil
    if noise_level(wd)=="asis": shutil.copy(voice(wd,"asis"),f"{cd}/voice_asis.wav"); return {"level":"asis","auto":False}
    for k in NOISE: shutil.copy(voice(wd,k),f"{cd}/voice_{k}.wav")
    lv=noise_level(wd); M=J(f"{wd}/meta.json"); n=dict(old.get("noise") or M.get("noise") or {"auto":False})
    n["level"]=lv
    return n

def noiseproject(projpath,level=None):
    """Give a cut project made before 2026-11-11 the three noise levels (voice_off/standard/strong.wav) and the auto pick
    (or LEVEL). Its last render used "standard", so a different pick re-renders the clean video at the next render_edits."""
    P=J(projpath); src=os.path.join(VIDDIR,P["src"]); cd=os.path.dirname(projpath); wd=f"{HOME}/vp/_noise_{P['name']}"
    os.makedirs(wd,exist_ok=True); w,h,fps,dur=probe(src); W_(f"{wd}/meta.json",{"src":src,"w":w,"h":h,"fps":fps,"dur":dur})
    W_(f"{wd}/words.json",{"words":P["words"],"dur":P["dur"]})
    if level: W_(f"{wd}/edits.json",{"noise":level})
    old=f"{cd}/voice.wav"
    if os.path.isfile(old) and not os.path.exists(f"{cd}/voice_standard.wav"): os.rename(old,f"{cd}/voice_standard.wav")   # same chain
    for k in NOISE:   # reuse the voices made by an earlier run
        if os.path.isfile(f"{cd}/voice_{k}.wav"): os.replace(f"{cd}/voice_{k}.wav",f"{wd}/voice_{k}.wav")
    n=voices(wd,cd); n["auto"]=not level
    P.update(voice=f"{vroot(P['name'])}/{P['name']}/editor files/voice_{n['level']}.wav",voices={k:f"{vroot(P['name'])}/{P['name']}/editor files/voice_{k}.wav" for k in NOISE},
             noise=n,renderedNoise=P.get("renderedNoise","standard"))
    W_(projpath,P); import shutil; shutil.rmtree(wd)
    fl=n.get("floor") or {}; print(f"{P['name']}: pauses off/standard/strong {fl.get('off')}/{fl.get('standard')}/{fl.get('strong')} dB -> {n['level']}{' (auto)' if n['auto'] else ''}; rendered with {P['renderedNoise']}")

def _offs(L):
    o=[0.0]
    for a,b in L: o.append(o[-1]+b-a)
    return o
def _c2r(t,L,o):
    for k,(a,b) in enumerate(L):
        if t<o[k+1] or k==len(L)-1: return a+min(max(t-o[k],0),b-a)
def _r2c(x,L,o):
    for k,(a,b) in enumerate(L):
        if x<a: return o[k],False
        if x<b: return o[k]+x-a,True
    return o[-1],False

def remap(projpath,brollpath):
    """After a re-cut: move the visuals (captions words, B-roll, cards, zooms, hook text, accent words) from the old clean timeline to the new one."""
    import shutil, time
    P=J(projpath); B=J(brollpath); old,new=B.get("cutKeep") or P["renderedKeep"],P["keep"]; oo,on=_offs(old),_offs(new)
    if len(old)==len(new) and all(abs(x-y)<5e-4 for o,n in zip(old,new) for x,y in zip(o,n)):   # the Video Editor already laid the visuals out on this cut
        P["renderedKeep"]=new; W_(projpath,P); print("visuals already match this cut (edited in the Video Editor); nothing to move"); return
    shutil.copy(brollpath,f"{DEFAULT_TOOLS}/tmp/{os.path.basename(brollpath)[:-5]}_before_recut_{int(time.time())}.json")
    def mp(t): return _r2c(_c2r(t,old,oo),new,on)
    inold=lambda x: any(a<=x<b for a,b in old); innew=lambda x: any(a<=x<b for a,b in new)
    words=[]; lost=[]
    for w in B["words"]:
        # kept if >=0.12 s (or 40% of a short word) of it is still in the new cut; the midpoint test dropped words whose ASR end
        # time ran into a silence that was then cut (1108-9, 2026-11-11: "give." and "But" vanished from the captions)
        n=max(1,int((w["e"]-w["s"])*100)); kept=sum(1 for k in range(n) if innew(_c2r(w["s"]+(k+0.5)/100,old,oo)))/100
        if kept<min(0.12,0.4*n/100): lost.append(w["w"]+(f" ({w['emph']})" if w.get("emph") else "")); continue
        s,_=mp(w["s"]); e,_=mp(w["e"]); words.append(dict(w,s=round(s,3),e=round(max(e,s+0.05),3)))
    added=[]
    for w in P["words"]:
        mid=(w["s"]+min(w["e"],w["s"]+0.6))/2
        if innew(mid) and not inold(mid):
            s,_=_r2c(max(w["s"],mid-0.3),new,on); e,_=_r2c(min(w["e"],mid+0.3),new,on)
            if len(_norm(w["w"]))<=2 and any(x["s"]<=(s+e)/2<x["e"] for x in words): continue   # an ASR fragment of the caption word already there (1124-4 "Because"+"y")
            words.append({"w":w["w"],"s":round(s,3),"e":round(max(e,s+0.05),3)}); added.append(w["w"])
    B["words"]=sorted(words,key=lambda w:w["s"]); flags=[]
    for key in ("slots","tiles","zooms","stickers","images"):
        keepi=[]
        for it in B.get(key,[]):
            a,oka=mp(it["a"]); b,okb=mp(it["b"])
            if b-a<0.15: flags.append(f"{key[:-1]} at {it['a']:.1f}s was on cut material and was removed"); continue
            if not (oka and okb) and key!="zooms": flags.append(f"{key[:-1]} '{it.get('clip') or it.get('text') or ''}' now {a:.1f}-{b:.1f}s (edge was on a cut, check it)")
            keepi.append(dict(it,a=round(a,3),b=round(b,3)))
        B[key]=keepi
    if B.get("hook"): B["hook"]["a"]=round(mp(B["hook"]["a"])[0],3); B["hook"]["b"]=round(mp(B["hook"]["b"])[0],3)
    for k in ("hookText","endText"):
        if B.get(k): B[k]["a"]=round(mp(B[k]["a"])[0],3); B[k]["b"]=round(mp(B[k]["b"])[0],3)
    acc=[]
    for x in B.get("accents",[]):   # accent words (2026-11-10)
        a_,_=mp(x["a"]); b_,_=mp(x["b"])
        if b_-a_<0.15: flags.append(f"accent '{x['text']}' was on cut material and was removed"); continue
        acc.append(dict(x,a=round(a_,3),b=round(b_,3)))
    if "accents" in B: B["accents"]=acc
    if B.get("whipAt"): B["whipAt"]=[round(mp(t)[0],3) for t in B["whipAt"]]
    if (B.get("sfx") or {}).get("cues"):   # sound effects (2026-11-11): a cue on cut material is dropped
        B["sfx"]["cues"]=[dict(c,t=round(mp(c["t"])[0],3)) for c in B["sfx"]["cues"] if innew(_c2r(c["t"],old,oo))]
    B["duration"]=round(on[-1],3); B["status"]="edited"; B["cutKeep"]=new
    W_(brollpath,B); P["renderedKeep"]=new; W_(projpath,P)
    print(f"visuals moved to the new cut ({oo[-1]:.2f}s -> {on[-1]:.2f}s). caption words removed: {lost or 'none'}; added: {added or 'none'}")
    for x in flags: print(" !",x)

# ---------------- one-command render and delivery (added 2026-11-08) ----------------
def render(wd):
    """plan, audio, every chunk, assemble WD/final.mp4, qa. Stops on a frame-count mismatch."""
    plan(wd); audio(wd)
    for n in range(len(J(f"{wd}/plan.json")["chunks"])): chunk(wd,n)
    if not assemble(wd,f"{wd}/final.mp4"): sys.exit("frame count mismatch: don't deliver")
    qa(wd,f"{wd}/final.mp4")

def deliver(wd,name):
    """WD/final.mp4 -> Videos/NAME/NAME_clean.mp4 (or the next _vN; never overwrites), cut list next to it, then the cut project.
    An older clean video moves to _agent/tmp/superseded/ (only the newest superseded copy is kept, her rule of 2026-11-04)."""
    import shutil, glob
    D=f"{VIDDIR}/{vroot(name)}/{name}"; os.makedirs(D,exist_ok=True)
    vs=sorted(glob.glob(f"{D}/{name}_clean.mp4")+glob.glob(f"{D}/{name}_clean_v*.mp4"),key=lambda f:int((re.findall(r"_v(\d+)\.mp4$",f) or [1])[0]))
    v=int((re.findall(r"_v(\d+)\.mp4$",vs[-1]) or [1])[0])+1 if vs else 1; sfx=f"_v{v}" if v>1 else ""
    out=f"{D}/{name}_clean{sfx}.mp4"; shutil.copy(f"{wd}/final.mp4",out); shutil.copy(f"{wd}/cutlist.txt",f"{D}/{code(name)}_cutlist{sfx}.txt")
    print("delivered",os.path.relpath(out,VIDDIR))
    if vs:
        T=f"{DEFAULT_TOOLS}/tmp/superseded"; os.makedirs(T,exist_ok=True)
        for f in glob.glob(f"{T}/*_clean*.mp4"):   # by code: also finds copies named before the topic rename
            if re.match(re.escape(code(name))+r"[_ ]",os.path.basename(f)): os.remove(f)
        shutil.move(vs[-1],T); print("moved the older version to",os.path.relpath(f"{T}/{os.path.basename(vs[-1])}",VIDDIR))
    cutproject(wd,name,os.path.relpath(out,VIDDIR))

def capsync(brollpath,clean,oldkeep):
    """After a re-cut is rendered: listen to the new clean video and fix caption words right at the changed joins (+-0.8 s).
    A caption word not heard there is dropped, a heard word missing from the captions is added. Elsewhere nothing is touched,
    so her own caption edits (digits like "$9.5 million", spelling) stay. Timing alone can't tell whether a word whose ASR
    times straddle a cut survived it (1108-9, 2026-11-11: "give." and "But" dropped, "do" of a cut "learned to do" kept)."""
    import difflib, tempfile
    B=J(brollpath); new=B.get("cutKeep") or []; old=J(oldkeep) if isinstance(oldkeep,str) else oldkeep; on=_offs(new)
    hit=lambda x,ends: any(abs(x-y)<0.005 for y in ends)
    ch=[on[k+1] for k in range(len(new)-1) if not (hit(new[k][1],[o[1] for o in old]) and hit(new[k+1][0],[o[0] for o in old]))]
    if not ch: print("captions: no changed joins"); return
    with tempfile.TemporaryDirectory() as td:
        sh(["ffmpeg","-v","error","-y","-i",clean,"-vn","-ac","1","-ar","16000",f"{td}/a.wav"]); H=verbatim_words(f"{td}/a.wav")[0]
    nz=lambda w: re.sub(r"[^a-z0-9]","",w.lower()); near=lambda a,b: any(a-0.8<=t<=b+0.8 for t in ch)
    C=[w for w in B["words"]]; sm=difflib.SequenceMatcher(None,[nz(w["w"]) for w in C],[nz(h["w"]) for h in H],autojunk=False)
    drop=set(); add=[]
    for op,i1,i2,j1,j2 in sm.get_opcodes():
        if op=="delete":
            for i in range(i1,i2):
                if near(C[i]["s"],C[i]["e"]) and not C[i].get("hide"): drop.add(i)
        elif op=="insert":
            for j in range(j1,j2):
                if near(H[j]["s"],H[j]["e"]): add.append({"w":H[j]["w"],"s":round(H[j]["s"],3),"e":round(H[j]["e"],3)})
    # double-check each change with a short transcription of just that spot: the whole-file pass can skip a stretch (1108-5,
    # 2026-12-04: it heard nothing from 0:16 to 0:20, so "I not just take, but ... a relationship, my attention" was dropped)
    import soundfile as sf
    with tempfile.TemporaryDirectory() as td:
        sh(["ffmpeg","-v","error","-y","-i",clean,"-vn","-ac","1","-ar","16000",f"{td}/a.wav"]); AU,sr=sf.read(f"{td}/a.wav",dtype="float32")
        def local(a,b):
            a=max(0,a-1.5); sf.write(f"{td}/w.wav",AU[int(a*sr):int((b+1.5)*sr)],sr); return {nz(x["w"]) for x in asr_words(f"{td}/w.wav")[0]}
        kept=[C[i]["w"] for i in drop if nz(C[i]["w"]) in local(C[i]["s"],C[i]["e"])]
        drop={i for i in drop if nz(C[i]["w"]) not in local(C[i]["s"],C[i]["e"])}
        add=[w for w in add if nz(w["w"]) in local(w["s"],w["e"])]
    if kept: print("captions kept after a second listen (the whole-file transcript had missed them):",kept)
    if not drop and not add: print(f"captions match what she says at the {len(ch)} changed joins"); return
    B["words"]=sorted([w for i,w in enumerate(C) if i not in drop]+add,key=lambda w:w["s"]); W_(brollpath,B)
    print("captions fixed at changed joins: removed",[C[i]["w"] for i in sorted(drop)] or "none","added",[w["w"] for w in add] or "none")

def repost(src,name,root="Videos"):
    """Repurpose workflow (her request, 2026-12-21): an already-posted video from Repurpose/ made editable in the Video Editor,
    nothing else. Clean video = a stream copy (metadata/GPS stripped); words for the Cut tab; cut project with her posted sound as
    the only voice ("asis": her re-cuts keep it untouched, no studio chain, no loudnorm); visuals project with captions OFF (posted
    versions have theirs burned in), no hook, B-roll, sound effects or thumbnail. She cuts and adds stickers, then render_edits.py."""
    import shutil
    src=os.path.abspath(src); wd=f"{HOME}/vp/{name}"   # full name: trials of one video share its code
    if not os.path.exists(f"{wd}/words.json"): transcribe(src,wd)
    M=J(f"{wd}/meta.json"); D=J(f"{wd}/words.json"); dur=round(D["dur"],4)
    W_(f"{wd}/edits.json",{"keep":[[0,dur]],"noise":"asis"}); plan(wd)
    V=f"{VIDDIR}/{root}/{name}"; os.makedirs(V,exist_ok=True); clean=f"{V}/{name}_clean.mp4"
    if not os.path.exists(clean):
        sh(["ffmpeg","-v","error","-y","-i",src,"-map","0:v:0","-map","0:a:0?","-c","copy","-map_metadata","-1","-movflags","+faststart",clean])
    open(f"{V}/{name}_transcript.txt","w").write(" ".join(w["w"] for w in D["words"])+"\n")
    open(f"{V}/{code(name)}_cutlist.txt","w").write(f"Repost of {os.path.basename(src)} (Repurpose/): not cut, sound as posted.\n")
    cutproject(wd,name,os.path.relpath(clean,VIDDIR))
    bp=f"{edfiles(name)}/{code(name)}_broll_project.json"
    if os.path.exists(bp): print("visuals project already there, kept:",bp); return
    CS=J(f"{DEFAULT_TOOLS}/caption-style.json") if os.path.exists(f"{DEFAULT_TOOLS}/caption-style.json") else {}
    B={"version":1,"video":os.path.relpath(clean,VIDDIR),"duration":round(dur,3),"fps":M["fps"],"rendered":None,"status":"edited","savedAt":None,
       "words":[{"w":w["w"],"s":round(w["s"],3),"e":round(w["e"],3)} for w in D["words"]],"slots":[],"tiles":[],"zooms":[],"zoomAnchor":[0.515,0.5],
       "whipAt":[],"accents":[],"captions":dict(CS,enabled=False,start=0),"sfx":{"enabled":False,"volume":1.0,"cues":[]},"stickers":[],
       "repost":True,"cutKeep":[[0,dur]]}
    W_(bp,B); print("visuals project:",bp,"(captions off, no visuals: ready for her cuts and stickers)")

if __name__=="__main__":
    a=sys.argv[1:]; cmd=a[0]
    if cmd=="setup": setup(a[1] if len(a)>1 else None)
    elif cmd=="transcribe": transcribe(a[1],a[2])
    elif cmd=="plan": plan(a[1])
    elif cmd=="pauses": pauses(a[1])
    elif cmd=="voice": print(voice(a[1]))
    elif cmd=="audio": audio(a[1])
    elif cmd=="chunk": chunk(a[1],int(a[2]))
    elif cmd=="assemble": assemble(a[1],a[2])
    elif cmd=="qa": qa(a[1],a[2])
    elif cmd=="proxy": proxy(a[1],a[2])
    elif cmd=="cutproject": cutproject(a[1],a[2],a[3] if len(a)>3 else None)
    elif cmd=="fromcut": fromcut(a[1],a[2])
    elif cmd=="noiseproject": noiseproject(a[1],a[2] if len(a)>2 else None)
    elif cmd=="remap": remap(a[1],a[2])
    elif cmd=="capsync": capsync(a[1],a[2],a[3])
    elif cmd=="hear": hear(a[1])
    elif cmd=="words": words(a[1],a[2])
    elif cmd=="prof": prof(a[1],float(a[2]),float(a[3]))
    elif cmd=="render": render(a[1])
    elif cmd=="deliver": deliver(a[1],a[2])
    elif cmd=="repost": repost(a[1],a[2],a[3] if len(a)>3 else "Videos")
