"""What Apple's recognition does with single characters, and what helps. Temporary."""
import os, subprocess, sys, tempfile
from PIL import Image, ImageDraw, ImageFont
OCR, FONT = os.environ["ICTRL_APPLE_OCR"], os.environ["ICTRL_FONT"]
work = tempfile.mkdtemp()
def ocr(im, *a):
    p = os.path.join(work, "x.png"); im.save(p)
    r = subprocess.run([OCR, *a, "--", p], capture_output=True, text=True)
    return " / ".join(r.stdout.split("\n")[:-1]) + (" ERR " + r.stderr.strip() if r.returncode else "")
def cell(text, size=38, border=20):
    f = ImageFont.truetype(FONT, size); w = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=f))
    im = Image.new("L", (w + 2 * border, int(size * 1.3) + 2 * border), 255)
    ImageDraw.Draw(im).text((border, border), text, font=f, fill=0); return im
def row(im, n):
    out = Image.new("L", (im.width * n, im.height), 255)
    for i in range(n): out.paste(im, (im.width * i, 0))
    return out
def pad(im, k):
    out = Image.new("L", (im.width + 2 * k, im.height + 2 * k), 255); out.paste(im, (k, k)); return out
for t in ("2", "7", "1", "0", "8", "K", "A", "?", "x", "$", "12", "Ok", "No", "5%", "$5", "Me", "\u2713", "I"):
    c = cell(t)
    print("%-4s plain=%-10r x3=%-14r x4=%-16r big3=%-10r pad100=%-10r fast=%-10r fastx3=%r" % (t, ocr(c), ocr(row(c, 3)), ocr(row(c, 4)), ocr(c.resize((c.width * 3, c.height * 3))),
          ocr(pad(c, 100)), ocr(c, "--fast"), ocr(row(c, 3), "--fast")))
bad = os.path.join(work, "bad.png"); open(bad, "wb").write(b"this is no picture")
for p in (bad, os.path.join(work, "gone.png")):
    print(subprocess.run([OCR, "--", p], capture_output=True, text=True).stderr)
print(subprocess.run([OCR, "-l", "xx", "--", bad], capture_output=True, text=True).stderr)
f = ImageFont.truetype(FONT, 44)
im = Image.new("L", (1206, 190), 255); ImageDraw.Draw(im).text((60, 60), "First page words here", font=f, fill=0); im.save(work + "/p.pdf", resolution=150)
print(subprocess.run([OCR, "--", work + "/p.pdf"], capture_output=True, text=True).stdout)
im.save(work + "/p72.pdf", resolution=72); print(subprocess.run([OCR, "--", work + "/p72.pdf"], capture_output=True, text=True).stdout)
