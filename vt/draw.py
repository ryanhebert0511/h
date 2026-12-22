"""Draws made-up chat screens with the iPhone's own fonts (they are on every Mac)."""
import json, os, random, re, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import importlib; Q = importlib.import_module(sys.argv[2] if len(sys.argv) > 2 else 'lines')
SF = "/System/Library/Fonts/SFNS.ttf"; EM = "/System/Library/Fonts/Apple Color Emoji.ttc"
def font(size, wt):
    f = ImageFont.truetype(SF, size)
    v = []
    for a in f.get_variation_axes():
        n = a["name"]; n = n.decode() if isinstance(n, bytes) else n
        v.append(wt if "eight" in n else min(a["maximum"], max(a["minimum"], size / 3.0)) if "ptical" in n else a["default"])
    f.set_variation_by_axes(v); return f
f, fd, fb, fn, fp, fpb, ft = font(51, 400), font(39, 500), font(51, 600), font(51, 600), font(45, 400), font(45, 600), font(51, 700)
big = ImageFont.truetype(EM, 160)
EMO = re.compile("([\U0001F000-\U0001FAFF\u2600-\u27BF]\uFE0F?)")
def width(t, fo): return sum(fo.size * 1.2 if EMO.fullmatch(p) else fo.getlength(p) for p in EMO.split(t) if p)
def put(im, x, y, t, fo, fill):
    d = ImageDraw.Draw(im)
    for p in EMO.split(t):
        if not p: continue
        if EMO.fullmatch(p):
            g = Image.new("RGBA", (200, 200), (0, 0, 0, 0)); ImageDraw.Draw(g).text((10, 10), p, font=big, embedded_color=True)
            b = g.getbbox()
            if b:
                s = int(fo.size * 1.12); g = g.crop(b).resize((s, s), Image.LANCZOS); im.paste(g, (int(x), int(y + fo.size * .06)), g)
            x += fo.size * 1.2
        else: d.text((x, y), p, font=fo, fill=fill); x += fo.getlength(p)
SK = {"dating": ((255,255,255),(0,0,0),(243,244,248),(144,100,247),(101,103,107)), "dating_dark": ((0,0,0),(255,255,255),(48,48,50),(144,100,247),(150,152,156)),
      "imessage": ((255,255,255),(0,0,0),(233,233,235),(0,122,255),(138,138,142)), "sms_dark": ((0,0,0),(255,255,255),(38,38,41),(48,209,88),(142,142,147)),
      "messenger": ((255,255,255),(5,5,5),(240,240,240),(0,132,255),(101,104,108)), "messenger_dark": ((0,0,0),(228,230,235),(48,48,48),(0,132,255),(176,179,184))}
def chat(name, items, path, skin):
    bg, ink, her, mine, soft = SK[skin]; im = Image.new("RGB", (1206, 2622), bg); d = ImageDraw.Draw(im)
    d.text((150, 75), "8:13", font=fb, fill=ink); d.ellipse((222, 207, 306, 291), fill=(120, 90, 70)); put(im, 344, 215, name, ft, ink); y = 420
    for k, t in items:
        if k == "D": w = width(t, fd); put(im, 603 - w / 2, y + 20, t, fd, soft); y += 110; continue
        ls = []; cur = ""
        for wd in t.split(" "):
            if width((cur + " " + wd).strip(), f) > 690: ls.append(cur); cur = wd
            else: cur = (cur + " " + wd).strip()
        ls.append(cur); w = max(width(l, f) for l in ls) + 76; h = 48 + 66 * len(ls); x = 156 if k == "H" else 1158 - w
        if k == "H": d.ellipse((24, y + h - 84, 108, y + h), fill=(150, 110, 90))
        d.rounded_rectangle((x, y, x + w, y + h), 54, fill=her if k == "H" else mine)
        for i, l in enumerate(ls): put(im, x + 38, y + 24 + 66 * i, l, f, ink if k == "H" else (255, 255, 255))
        y += h + 22
    d.rounded_rectangle((280, 2370, 1060, 2490), 60, fill=(58, 59, 60) if bg == (0, 0, 0) else (240, 242, 246)); d.text((340, 2400), "Write a message...", font=f, fill=soft)
    im.save(path)
def inbox(rows, path):
    im = Image.new("RGB", (1206, 2622), (255, 255, 255)); d = ImageDraw.Draw(im); d.text((150, 75), "7:58", font=fb, fill=(0, 0, 0)); w = width("Matches", ft); put(im, 603 - w / 2, 236, "Matches", ft, (0, 0, 0))
    y = 420
    for nm, pv, wh, tag in rows:
        d.ellipse((48, y + 8, 228, y + 188), fill=(150, 110, 90)); put(im, 267, y + 40, nm, fn, (0, 0, 0)); pf = fpb if tag == "u" else fp; ink = (0, 0, 0) if tag == "u" else (101, 103, 107)
        room = 1080 - 267 - width(" · " + wh, fp) - (200 if tag == "t" else 40); s = pv
        while width(s + ("..." if s != pv else ""), pf) > room: s = s[:-1].rstrip()
        s = s if s == pv else s + "..."; put(im, 267, y + 114, s, pf, ink); put(im, 267 + width(s, pf), y + 114, " · " + wh, fp, (101, 103, 107))
        if tag == "t": d.rounded_rectangle((975, y + 77, 1160, y + 130), 26, fill=(130, 90, 245)); put(im, 995, y + 84, "Your Turn", font(33, 700), (255, 255, 255))
        if tag == "u": d.ellipse((1122, y + 104, 1158, y + 140), fill=(130, 90, 245))
        y += 228
    im.save(path)
if __name__ == "__main__":
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); r = random.Random(9); allx = Q.L + Q.N + Q.H + Q.E1 if hasattr(Q, 'E1') else list(Q.L); r.shuffle(allx); key = {}; sk = list(SK)
    for i in range(0, len(allx), 9):
        m = [("H" if r.random() < .72 else "R", t) for t in allx[i:i + 9]]
        if r.random() < .5: m.insert(r.randrange(len(m)), ("D", r.choice(Q.D)))
        n = Q.NAMES[(i // 9) % len(Q.NAMES)]; s = sk[(i // 9) % len(sk)] if i // 9 % 2 else "dating"; p = "c%02d.png" % (i // 9); chat(n, m, out + "/" + p, s); key[p] = {"name": n, "skin": s, "items": m}
    for j in range(12 if hasattr(Q, 'E1') else 36):
        rows = [(r.choice(Q.NAMES), r.choice(Q.P), r.choice(Q.W), r.choice(["", "", "u", "t"])) for _ in range(9)]; rows = [(a, b, c, "" if b.startswith("You") else t) for a, b, c, t in rows]
        inbox(rows, out + "/l%02d.png" % j); key["l%02d.png" % j] = {"rows": rows}
    json.dump(key, open(out + "/key.json", "w"), ensure_ascii=False, indent=1); print("drew", len(key))
