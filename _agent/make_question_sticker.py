#!/usr/bin/env python3
"""Make an "Ask me a question!" sticker in the exact style of her library (Stickers/questions/*-v4.png).

Usage: make_question_sticker.py "Question text?" [--out PATH]
Default output: Stickers/questions/question-sticker-NN-v4.png (next free number, never overwrites).

Layout measured from question-sticker-04/06-v4 (2026-12-31): 1080 wide, dark header 130 px (#262626) with
"Ask me a question!" in white, body #FAFAFA, Inter Bold 54 dark text centred, 72 px line pitch.
Written for trials without a good viewer comment (her order, 2026-12-31: real comment > library question >
a new question like this > text pill + GIF).
"""
import argparse
import glob
import os
import re

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONTS = os.path.join(ROOT, "_agent", "fonts")
W, HEAD, PITCH, MAXW = 1080, 130, 72, 780
DARK, LIGHT, INK = (38, 38, 38, 255), (250, 250, 250, 255), (17, 17, 17, 255)


def wrap(text, font):
    lines, cur = [], ""
    for word in text.split():
        t = (cur + " " + word).strip()
        if font.getlength(t) <= MAXW or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    # balance two lines a bit so the last one is not a lone word
    if len(lines) == 2 and len(lines[1].split()) == 1 and len(lines[0].split()) > 2:
        w0 = lines[0].split()
        lines = [" ".join(w0[:-1]), w0[-1] + " " + lines[1]]
    return lines


def next_path():
    nums = [int(m.group(1)) for f in glob.glob(os.path.join(ROOT, "Stickers", "questions", "question-sticker-*-v4.png"))
            for m in [re.search(r"question-sticker-(\d+)-v4", f)] if m]
    return os.path.join(ROOT, "Stickers", "questions", "question-sticker-%02d-v4.png" % (max(nums or [0]) + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text")
    ap.add_argument("--out")
    a = ap.parse_args()
    body = ImageFont.truetype(os.path.join(FONTS, "Inter-Bold.ttf"), 54)
    head = ImageFont.truetype(os.path.join(FONTS, "Inter-SemiBold.ttf"), 43)
    lines = wrap(a.text.strip(), body)
    H = 302 + PITCH * (len(lines) - 1)
    im = Image.new("RGBA", (W, H), LIGHT)
    d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, HEAD], fill=DARK)
    d.text((W / 2, HEAD / 2), "Ask me a question!", font=head, fill=(255, 255, 255, 255), anchor="mm")
    for i, ln in enumerate(lines):
        d.text((W / 2, 236 + PITCH * i), ln, font=body, fill=INK, anchor="ms")
    out = a.out or next_path()
    if os.path.exists(out):
        raise SystemExit("exists, not overwriting: %s" % out)
    im.save(out)
    print(out)


if __name__ == "__main__":
    main()
