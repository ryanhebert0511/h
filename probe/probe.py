"""How Apple's recognition reads a lone character in a chat bubble. Temporary."""
import os, subprocess, sys
sys.argv = ["x", "0"]
os.environ["ICTRL_SITE"] = os.path.abspath("ictrl")
exec(compile(open("ictrl/checks/ocr_checks.py", encoding="utf-8").read().split("failed = [r for r in results")[0], "oc", "exec"))
os.environ["ICTRL_SITE"] = os.path.abspath("ictrl")
tool = runpy.run_path("ictrl/ictrl_ocr.py", run_name="x")
def ocr(p, *a):
    r = subprocess.run([APPLE, *a, "--", p], capture_output=True, text=True); return " / ".join(r.stdout.split("\n")[:-1])
with Phone() as phone:
    os.environ["PATH"] = phone.tools + ":" + os.environ["PATH"]; os.environ["SEEN"] = phone.home
    work = tempfile.mkdtemp()
    for look in ("light", "dark"):
        for who in ("me", "them"):
            for ch in "0123456789KA?":
                chat(phone, "b.png", [(who, ch)], look)
                path = phone.path("b.png")
                found, light = tool["bubbles"](path, (1206, 2622), work)
                for w, (x0, y0, x1, y1), lighter, kind in found:
                    if kind not in ("bubble", "round"): continue
                    args = ["-crop", "%dx%d+%d+%d" % (x1 - x0, y1 - y0, x0, y0), "+repage", "-colorspace", "Gray"]
                    args += (["-channel", "RGB", "-negate", "+channel"] if lighter else []) + tool["STRETCH"]
                    if lighter and light: args += ["-bordercolor", "black", "-border", "1", "-fill", "white", "-fuzz", "35%", "-floodfill", "+0+0", "black"]
                    piece = tool["magick"](path, args + ["-bordercolor", "white", "-border", "20"], work)
                    out = [ocr(piece)]
                    for more in (["-duplicate", "2", "+append"], ["-duplicate", "4", "+append"], ["-resize", "60%", "-duplicate", "2", "+append"], ["-resize", "160%", "-duplicate", "2", "+append"],
                                 ["-trim", "+repage", "-bordercolor", "white", "-border", "14x20", "-duplicate", "2", "+append", "-bordercolor", "white", "-border", "30"],
                                 ["-trim", "+repage", "-bordercolor", "white", "-border", "7x20", "-duplicate", "2", "+append", "-bordercolor", "white", "-border", "30"]):
                        made = tool["magick"](piece, more, work)
                        out += [ocr(made, "--fast"), ocr(made)]
                    print(look, who, ch, kind, Image.open(piece).size, out, flush=True)
