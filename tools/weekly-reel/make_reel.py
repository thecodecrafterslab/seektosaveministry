#!/usr/bin/env python3
"""Seek to Save weekly giving update Reel (about 35 seconds, 1080x1920, no audio).

Music is added afterwards in Facebook's own Reel editor (licensed music library),
so the video file itself is silent.

Usage:
  python3 make_reel.py spec.json out.mp4

spec.json example:
{
  "week_label": "30 Nov – 6 Dec 2026",
  "week_total": 75, "week_count": 1,
  "daily_week": 75, "daily_week_count": 1,
  "building_week": 0, "building_week_count": 0,
  "month_label": "December",
  "daily_month": 75, "daily_goal": null,
  "building_total": 100, "building_goal": 500000,
  "verse": "He who is faithful in a very little is faithful also in much.",
  "reference": "Luke 16:10",
  "reflection": "Every gift you trust us with is counted and used with care."
}
Optional: "period_title" (default "THIS WEEK") and "title" (two lines, default ["Weekly giving", "update"]).
Amounts are FJD. Run from anywhere; images are read from ../../images and fonts from ./fonts.
"""
import glob, json, math, os, random, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
IMG = os.path.join(HERE, "..", "..", "images")
FONTS = os.path.join(HERE, "fonts")
W, H, FPS = 1080, 1920, 30
GREEN, GREEN2 = (31, 61, 47), (44, 87, 64)
CREAM, GOLD, INK = (247, 243, 232), (212, 171, 74), (43, 43, 38)
TOP, BOTTOM = 250, 1520  # keep text clear of the Reels interface

def font(name, size):
    return ImageFont.truetype(os.path.join(FONTS, name), size)

SERIF = lambda s: font("YoungSerif.ttf", s)
SANS = lambda s: font("Figtree-Regular.ttf", s)
BOLD = lambda s: font("Figtree-Bold.ttf", s)

def fjd(n):
    return "FJD " + f"{round(n):,}"

def pct(v, goal):
    p = 100.0 * v / goal if goal else 0
    if p == 0: return "0%"
    if p < 0.1: return f"{p:.2f}%"
    if p < 10: return f"{p:.1f}%"
    return f"{round(p)}%"

def ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3

def wrap(draw, text, f, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        test = (cur + " " + w).strip()
        if draw.textlength(test, font=f) <= width or not cur:
            cur = test
        else:
            lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def cover(path, zoom, pan=(0.5, 0.5)):
    im = Image.open(path).convert("RGB")
    s = max(W / im.width, H / im.height) * zoom
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.LANCZOS)
    x = int((im.width - W) * pan[0]); y = int((im.height - H) * pan[1])
    return im.crop((x, y, x + W, y + H))

class Slide:
    def __init__(self, dur): self.dur = dur
    def frame(self, t): raise NotImplementedError

def text_layer():
    return Image.new("RGBA", (W, H), (0, 0, 0, 0))

def put(layer, xy, text, f, fill, t, delay, anchor="la", rise=40):
    """Draw text that fades and rises in starting at `delay` seconds."""
    a = ease((t - delay) / 0.7)
    if a <= 0: return
    d = ImageDraw.Draw(layer)
    x, y = xy
    d.text((x, y + (1 - a) * rise), text, font=f, fill=fill + (int(255 * a),), anchor=anchor)

def gradient(alpha_top, alpha_bottom, color=GREEN):
    g = Image.new("L", (1, H))
    for y in range(H):
        g.putpixel((0, y), int(alpha_top + (alpha_bottom - alpha_top) * (y / H) ** 1.4))
    g = g.resize((W, H))
    ov = Image.new("RGBA", (W, H), color + (0,)); ov.putalpha(g)
    return ov

class PhotoSlide(Slide):
    def __init__(self, dur, photo, draw_fn, pan=(0.5, 0.5), dark=(110, 235)):
        super().__init__(dur); self.photo, self.draw_fn, self.pan = photo, draw_fn, pan
        self.over = gradient(*dark)
        self.cache = {}
    def frame(self, t):
        z = 1.0 + 0.08 * (t / self.dur)
        key = round(z, 3)
        bg = self.cache.get(key)
        if bg is None:
            bg = cover(os.path.join(IMG, self.photo), z, self.pan); self.cache = {key: bg}
        im = bg.convert("RGBA"); im.alpha_composite(self.over)
        layer = text_layer(); self.draw_fn(layer, t); im.alpha_composite(layer)
        return im.convert("RGB")

class FlatSlide(Slide):
    def __init__(self, dur, color, draw_fn, texture=None):
        super().__init__(dur); self.draw_fn = draw_fn
        self.bg = Image.new("RGBA", (W, H), color + (255,))
        if texture:
            tex = cover(os.path.join(IMG, texture), 1.05).filter(ImageFilter.GaussianBlur(18)).convert("RGBA")
            tex.putalpha(38); self.bg.alpha_composite(tex)
    def frame(self, t):
        im = self.bg.copy(); layer = text_layer(); self.draw_fn(layer, t); im.alpha_composite(layer)
        return im.convert("RGB")

def tile(path, size):
    im = Image.open(path).convert("RGB")
    s = max(size / im.width, size / im.height)
    im = im.resize((max(size, int(im.width * s) + 1), max(size, int(im.height * s) + 1)), Image.LANCZOS)
    x, y = (im.width - size) // 2, (im.height - size) // 2
    return im.crop((x, y, x + size, y + size))

class CollageSlide(Slide):
    """A grid of small photos from the website that pop in one by one."""
    def __init__(self, dur, seed):
        super().__init__(dur)
        pool = []
        for pat in ("work-*.jpg", "home-*.jpg", "farm-*.jpg", "outreach-*.jpg"):
            pool += sorted(glob.glob(os.path.join(IMG, pat)))
        rng = random.Random(seed)
        rng.shuffle(pool)
        pick, seen = [], set()
        for f in pool:  # skip the same photo saved under two names
            h = tuple(Image.open(f).convert("L").resize((8, 8)).tobytes())
            h = tuple(v > sum(h) / 64 for v in h)
            if any(sum(a != b for a, b in zip(h, o)) < 6 for o in seen): continue
            seen.add(h); pick.append(f)
            if len(pick) == 12: break
        self.cols, self.rows, self.gap = 3, 4, 14
        self.size = (W - 2 * 60 - (self.cols - 1) * self.gap) // self.cols
        self.tiles = [tile(f, self.size) for f in pick]
        self.bg = Image.new("RGBA", (W, H), GREEN + (255,))
        self.order = list(range(len(self.tiles))); rng.shuffle(self.order)
    def frame(self, t):
        im = self.bg.copy()
        top = TOP + 230
        for k, i in enumerate(self.order):
            a = ease((t - 0.3 - k * 0.12) / 0.5)
            if a <= 0: continue
            r, c = divmod(i, self.cols)
            x = 60 + c * (self.size + self.gap); y = top + r * (self.size + self.gap)
            sz = int(self.size * (0.85 + 0.15 * a))
            tl = self.tiles[i].resize((sz, sz)).convert("RGBA"); tl.putalpha(int(255 * a))
            off = (self.size - sz) // 2
            m = Image.new("L", (sz, sz), 0); ImageDraw.Draw(m).rounded_rectangle((0, 0, sz - 1, sz - 1), radius=18, fill=int(255 * a))
            im.paste(tl, (x + off, y + off), m)
        L = text_layer()
        put(L, (60, TOP + 40), "YOUR GIVING AT WORK", BOLD(40), GOLD, t, 0.1)
        put(L, (60, TOP + 100), "Faith, farming, family", SERIF(76), CREAM, t, 0.25)
        im.alpha_composite(L)
        return im.convert("RGB")

def bar(layer, x, y, w, h, frac, t, delay, fill=GOLD, track=(255, 255, 255, 60)):
    a = ease((t - delay) / 0.5)
    if a <= 0: return
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle((x, y, x + w, y + h), radius=h // 2, fill=track[:3] + (int(track[3] * a),))
    grow = ease((t - delay - 0.2) / 1.6)
    fw = 0 if frac <= 0 else max(h, int(w * min(1.0, frac) * grow))  # a visible sliver even for tiny amounts
    if fw > 0:
        d.rounded_rectangle((x, y, x + fw, y + h), radius=h // 2, fill=fill + (int(255 * a),))

def counted(v, t, delay, span=1.4):
    return v * ease((t - delay) / span)

def build(spec):
    M = 90  # side margin

    def s1(L, t):
        title = spec.get("title", ["Weekly giving", "update"])
        put(L, (M, 1060), "SEEK TO SAVE MINISTRY", BOLD(38), GOLD, t, -1)
        put(L, (M, 1120), title[0], SERIF(112), CREAM, t, -1)
        put(L, (M, 1250), title[1], SERIF(112), CREAM, t, -1)
        put(L, (M, 1405), spec["week_label"], SANS(46), CREAM, t, -1)

    def s2(L, t):
        put(L, (M, TOP + 60), spec.get("period_title", "THIS WEEK"), BOLD(40), GOLD, t, 0.1)
        n = counted(spec["week_total"], t, 0.3)
        put(L, (M, TOP + 120), fjd(n), SERIF(150), CREAM, t, 0.3, rise=20)
        cnt = spec["week_count"]
        put(L, (M, TOP + 320), (("No new gifts this week" if spec.get("period_title", "THIS WEEK") == "THIS WEEK" else "No gifts yet") if cnt == 0 else f"from {cnt} gift{'s' if cnt != 1 else ''}"), SANS(52), CREAM, t, 0.6)
        mx = max(spec["daily_week"], spec["building_week"], 1)
        rows = [("Daily Care Fund", spec["daily_week"], spec["daily_week_count"]),
                ("Build a Home Fund", spec["building_week"], spec["building_week_count"])]
        y = TOP + 560
        for i, (name, v, c) in enumerate(rows):
            dl = 1.2 + i * 0.5
            put(L, (M, y), name, BOLD(50), CREAM, t, dl)
            put(L, (W - M, y), fjd(v), BOLD(50), GOLD, t, dl, anchor="ra")
            put(L, (M, y + 66), f"{c} gift{'s' if c != 1 else ''}", SANS(40), (215, 225, 215), t, dl)
            bar(L, M, y + 135, W - 2 * M, 26, v / mx if v else 0, t, dl + 0.2)
            y += 300
        put(L, (M, BOTTOM - 40), "Every gift is recorded and shown on our website.", SANS(38), (215, 225, 215), t, 2.4)

    def s3(L, t):
        put(L, (M, TOP + 60), "WHERE WE STAND", BOLD(40), GOLD, t, 0.1)
        bt, bg = spec["building_total"], spec["building_goal"]
        put(L, (M, TOP + 140), "Build a Home Fund", SERIF(70), CREAM, t, 0.3)
        put(L, (M, TOP + 250), fjd(counted(bt, t, 0.5)), SERIF(120), GOLD, t, 0.5, rise=20)
        put(L, (M, TOP + 400), f"raised of {fjd(bg)} goal  ·  {pct(bt, bg)}", SANS(44), CREAM, t, 0.8)
        bar(L, M, TOP + 490, W - 2 * M, 34, bt / bg if bg else 0, t, 0.9)
        dm, dg = spec["daily_month"], spec.get("daily_goal")
        put(L, (M, TOP + 700), f"Daily Care Fund, {spec['month_label']}", SERIF(70), CREAM, t, 1.6)
        put(L, (M, TOP + 810), fjd(counted(dm, t, 1.8)), SERIF(120), GOLD, t, 1.8, rise=20)
        if dg:
            put(L, (M, TOP + 960), f"of {fjd(dg)} monthly goal  ·  {pct(dm, dg)}", SANS(44), CREAM, t, 2.1)
            bar(L, M, TOP + 1050, W - 2 * M, 34, dm / dg, t, 2.2)
        else:
            put(L, (M, TOP + 960), "for food, shelter and daily care", SANS(44), CREAM, t, 2.1)

    def s4(L, t):
        d = ImageDraw.Draw(L)
        f = SERIF(76)
        lines = wrap(d, "“" + spec["verse"] + "”", f, W - 2 * M)
        lh = 98
        y = 1500 - lh * len(lines) - 260
        for i, ln in enumerate(lines):
            put(L, (M, y + i * lh), ln, f, CREAM, t, 0.3 + i * 0.25, rise=24)
        y += lh * len(lines) + 30
        put(L, (M, y), spec["reference"], BOLD(46), GOLD, t, 0.4 + len(lines) * 0.25)
        rf = SANS(40)
        for i, ln in enumerate(wrap(d, spec.get("reflection", ""), rf, W - 2 * M)):
            put(L, (M, y + 90 + i * 54), ln, rf, (225, 230, 220), t, 1.0 + len(lines) * 0.25)

    logo = Image.open(os.path.join(IMG, "share-logo.jpg")).convert("RGBA").crop((176, 173, 462, 459)).resize((300, 300), Image.LANCZOS)
    mask = Image.new("L", (300, 300), 0); ImageDraw.Draw(mask).ellipse((0, 0, 299, 299), fill=255)

    def s5(L, t):
        a = ease((t - 0.1) / 0.8)
        if a > 0:
            m = mask.point(lambda v: int(v * a))
            L.paste(logo, ((W - 300) // 2, TOP - 20), m)
        put(L, (W // 2, TOP + 380), "Vinaka vakalevu", SERIF(104), GREEN, t, 0.2, anchor="ma")
        put(L, (W // 2, TOP + 515), "Thank you for giving", SANS(54), GREEN2, t, 0.5, anchor="ma")
        put(L, (W // 2, TOP + 700), "Give, or see every gift:", SANS(46), INK, t, 0.9, anchor="ma")
        put(L, (W // 2, TOP + 770), "seektosaveministry.com/#donate", BOLD(54), GREEN, t, 1.0, anchor="ma")
        put(L, (W // 2, TOP + 1000), "Reaching the Lost. Restoring Lives. Sharing Christ.", SANS(36), GREEN2, t, 1.4, anchor="ma")

    return [
        PhotoSlide(5.5, "giving-banner.jpg", s1, pan=(0.5, 0.45)),
        CollageSlide(5.0, spec.get("week_label", "")),
        FlatSlide(7.5, GREEN, s2, texture="farm-2.jpg"),
        FlatSlide(7.5, GREEN, s3, texture="home-1.jpg"),
        PhotoSlide(10.0, "mission-bible.jpg", s4, pan=(0.5, 0.5), dark=(150, 245)),
        FlatSlide(6.0, CREAM, s5),
    ]

def render(spec, out):
    slides = build(spec)
    xf = 0.6
    starts, t0 = [], 0.0
    for s in slides:
        starts.append(t0); t0 += s.dur - xf
    total = t0 + xf
    n = int(total * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "27", "-maxrate", "850k", "-bufsize", "1700k",
           "-pix_fmt", "yuv420p", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        t = i / FPS
        frame = None
        for s, st in zip(slides, starts):
            lt = t - st
            if 0 <= lt < s.dur:
                f = s.frame(lt)
                if frame is None:
                    frame = f
                else:
                    a = min(1.0, lt / xf)
                    frame = Image.blend(frame, f, a)
        if frame is None: frame = slides[-1].frame(slides[-1].dur - 0.01)
        # fade to black only at the very end
        edge = min((total - t) / 0.6, 1.0)  # no fade-in: the first frame is the cover Facebook shows
        if edge < 1: frame = Image.blend(Image.new("RGB", (W, H)), frame, max(0, edge))
        p.stdin.write(frame.tobytes())
    p.stdin.close(); p.wait()
    print(f"{out}: {total:.1f}s, {os.path.getsize(out)/1e6:.2f} MB")

if __name__ == "__main__":
    spec = json.load(open(sys.argv[1]))
    render(spec, sys.argv[2])
