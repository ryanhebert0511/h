"""Runs inside a-Shell: what ffmpeg, ImageMagick and Pillow can do there with a picture and with a clip. Made-up files only."""
import glob, os, shutil, subprocess, sys, tempfile, time
DOCS = os.path.expanduser("~/Documents"); D = os.path.join(DOCS, "diag"); os.makedirs(D, exist_ok=True)
print("python", sys.version.split()[0], sys.platform, "| tmp", tempfile.gettempdir(), "| cwd", os.getcwd(), "| which", {k: shutil.which(k) for k in ("ffmpeg", "magick", "convert", "ocr", "photos")}, flush=True)
def go(tag, args, made=None, **kw):
    t = time.time()
    try: r = subprocess.run(args, capture_output=True, timeout=120, **kw); rc, out, err = r.returncode, r.stdout, r.stderr
    except Exception as e: rc, out, err = type(e).__name__, b"", str(e).encode()
    size = os.path.getsize(made) if made and os.path.exists(made) else None; head = open(made, "rb").read(20) if size else b""
    print("== %s: status %s, %.1fs, made %s %r\n   out %r\n   err %r" % (tag, rc, time.time() - t, size, head, out[:160], err[-420:]), flush=True)
    return size
jpg, png = DOCS + "/bill.jpg", DOCS + "/ocrplus/shots/chat.png"; heic = (glob.glob(DOCS + "/Photos/*/*.HEIC") + [""])[0]
go("ffmpeg version", ["ffmpeg", "-hide_banner", "-version"])
for n in (1, 2):
    p = D + "/a%d.ppm" % n; go("ffmpeg jpg to ppm, time %d" % n, ["ffmpeg", "-loglevel", "error", "-y", "-i", jpg, "-frames:v", "1", "-pix_fmt", "rgb24", p], p)
with tempfile.TemporaryDirectory(prefix="ocrplus-") as tmp:
    p = tmp + "/p.ppm"; go("the same into a temporary folder", ["ffmpeg", "-loglevel", "error", "-y", "-i", jpg, "-frames:v", "1", "-pix_fmt", "rgb24", p], p); print("   in it:", os.listdir(tmp))
p = D + "/b.ppm"; go("ffmpeg png to ppm", ["ffmpeg", "-loglevel", "info", "-y", "-i", png, "-frames:v", "1", "-pix_fmt", "rgb24", p], p)
p = D + "/c.raw"; go("ffmpeg jpg to raw", ["ffmpeg", "-loglevel", "info", "-nostdin", "-y", "-i", jpg, "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", p], p)
p = D + "/d.ppm"; go("ffmpeg image2pipe", ["ffmpeg", "-loglevel", "info", "-nostdin", "-y", "-i", jpg, "-frames:v", "1", "-pix_fmt", "rgb24", "-c:v", "ppm", "-f", "image2pipe", p], p)
p = D + "/e.ppm"; go("magick jpg to ppm", ["magick", jpg, "-auto-orient", "-depth", "8", p], p)
p = D + "/f.ppm"; go("convert jpg to ppm", ["convert", jpg, "-auto-orient", "-depth", "8", "ppm:" + p], p)
if heic: p = D + "/g.ppm"; go("magick heic to ppm", ["magick", heic, "-auto-orient", "-depth", "8", p], p); p = D + "/h.ppm"; go("ffmpeg heic to ppm", ["ffmpeg", "-loglevel", "info", "-nostdin", "-y", "-i", heic, "-frames:v", "1", "-pix_fmt", "rgb24", p], p)
go("magick formats", ["magick", "-list", "format"])
try:
    from PIL import Image, features
    print("Pillow", Image.__version__, {k: features.check(k) for k in ("jpg", "jpg_2000", "webp", "zlib", "libtiff", "avif")})
    for f in (jpg, heic):
        if f:
            try: im = Image.open(f); im.load(); print("   Pillow opens", f[-12:], im.size)
            except Exception as e: print("   Pillow cannot open", f[-12:], type(e).__name__, str(e)[:120])
except ImportError as e: print("no Pillow:", e)
clip = DOCS + "/rec_chat.mov"
p = D + "/small.ppm"; go("clip, small frames", ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", clip, "-vf", "fps=6,scale=160:-2", "-pix_fmt", "rgb24", "-c:v", "ppm", "-f", "image2pipe", p], p)
go("clip, chosen frames", ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", clip, "-vf", "fps=6,select='eq(n\\,0)+eq(n\\,5)'", "-fps_mode", "vfr", "-pix_fmt", "rgb24", D + "/k%04d.ppm"], D + "/k0002.ppm")
go("clip, length", ["ffmpeg", "-hide_banner", "-i", clip])
sys.path.insert(0, DOCS + "/ocrplus"); sys.path.insert(0, DOCS + "/bin")
src = (glob.glob(DOCS + "/ocrplus/ocr_plus.py") + glob.glob(DOCS + "/bin/ocr_plus.py") + glob.glob(DOCS + "/ocr_plus.py") + [""])[0]; print("OCR Plus is at", src[len(DOCS):])
if src:
    import importlib.util
    s = importlib.util.spec_from_file_location("ocr_plus", src); m = importlib.util.module_from_spec(s); s.loader.exec_module(m)
    print("   the counts of ffmpeg can be reached:", m.fresh_ffmpeg(), "| APPDIR", os.environ.get("APPDIR"), "| few photos:", m.few_photos(), "|", m.in_files(DOCS + "/ocrplus"))
    for f in (jpg, png, heic, DOCS + "/side90.jpg"):
        if not f or not os.path.exists(f): print("   not here:", f); continue
        first = None
        for name, way in m.picture_ways():
            t = time.time()
            try: im = way(f); d = im.data; first = first or im; far = max(abs(a - b) for a, b in zip(first.data[::997], d[::997])); print("   %-12s %-26s %s %.2fs, farthest from the first way: %s" % (f[-12:], name, im.size, time.time() - t, far if first.size == im.size else "another size"), flush=True)
            except Exception as e: print("   %-12s %-26s %s %s" % (f[-12:], name, type(e).__name__, str(e)[:90]), flush=True)
    import json
    want = json.load(open(DOCS + "/odd/expect.json", encoding="utf-8")); own = dict(m.picture_ways()).get("the iPhone's own reader")
    for name, way in m.picture_ways():       # every unusual picture, every way: what comes out against what it must show
        wrong, t = {}, time.time()
        for f, w in want.items():
            try: im = way(os.path.join(DOCS, "odd", f)); far = max(max(abs(a - b) for a, b in zip(im.getpixel((x, y)), c)) for x, y, *c in w["at"]) if list(im.size) == w["size"] else im.size; wrong.update({f: far} if far != 0 and (isinstance(far, tuple) or far > w["tol"]) else {})
            except Exception as e: wrong[f] = type(e).__name__ + " " + str(e)[:40]
        print("   odd pictures, %-24s %d of %d right, %.1fs %s" % (name + ":", len(want) - len(wrong), len(want), time.time() - t, json.dumps(wrong, ensure_ascii=False)[:1500]), flush=True)
    gone = {f: 1 for f in want if m.open_image(os.path.join(DOCS, "odd", f)) is None}; print("   odd pictures, as OCR Plus opens them: %d of %d, not opened: %s" % (len(want) - len(gone), len(want), list(gone)), flush=True)
    t, first, n = time.time(), {}, 0
    for turn in range(40):                  # again and again in one run: the same dots every time
        for f in (jpg, png, heic, DOCS + "/odd/turned6.heic", DOCS + "/odd/light_on_nothing.png", DOCS + "/odd/gray.png"):
            if f and (turn < 6 or "/odd/" in f): d = own(f).data; first.setdefault(f, d); n += 1; assert d == first[f], "other dots in turn %d of %s" % (turn, f)
    print("   the iPhone's own reader, %d pictures in a row, the same dots every time, %.1fs" % (n, time.time() - t), flush=True)
    for f in ("a name [2] 50% (it's).png", "Screenshot 2026-12-20 at 9.41.12\u202fAM.png"): shutil.copy(png, os.path.join(D, f)); r = subprocess.run(["ocr", "--", os.path.join(D, f)], capture_output=True, text=True); print("   ocr reads a file called %r: %d words, status %s %s" % (f, len(r.stdout.split()), r.returncode, r.stderr[:80]), flush=True)
    for i in range(3): t = time.time(); print("   the tiny clip, time %d:" % (i + 1), m.try_video() or "fine", "%.1fs" % (time.time() - t), flush=True)
    print("   the tiny picture:", m.try_picture())
print("DONE", flush=True)
