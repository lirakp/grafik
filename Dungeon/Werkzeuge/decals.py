"""
Velmora – Dungeon-Decals, Bildschirm-Overlays und Farbstimmungen (LUTs) für Unreal.

Decals: RGBA (Alpha = Deckkraft), eingeritzte Decals zusätzlich mit Normal Map.
Aufruf: python3 decals.py AUSGABE
"""
import os
import sys
sys.path.insert(0, "/home/claude/texgen")
import numpy as np
import velmora_textures as vt
from PIL import Image
from scipy import ndimage

N = 1024
vt.N = N


def hx(h):
    return vt.hexcol(h)


def speichern(out, name, col, al, hoehe=None):
    os.makedirs(out, exist_ok=True)
    Image.fromarray(vt.to8(np.dstack([np.clip(col, 0, 1), np.clip(al, 0, 1)])), "RGBA").save(f"{out}/{name}_BaseColor.png", optimize=True)
    if hoehe is not None:
        Image.fromarray(vt.to8(vt.normal_dx(np.clip(hoehe, 0, 1), 5.0))).save(f"{out}/{name}_Normal.png", optimize=True)


def koord():
    y, x = np.mgrid[0:N, 0:N].astype(np.float32)
    return x / N, y / N


def fleckform(seed, radius, zipfel=0.35):
    x, y = koord()
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2)
    n = vt.fbm(seed, 3, 6)
    n2 = vt.fbm(seed + 50, 12, 4)
    return vt.smooth(radius + 0.006, radius - 0.006, r + (n - 0.5) * zipfel + (n2 - 0.5) * 0.04)


def blutlache(i):
    s = 1100 + i
    form = fleckform(s, 0.24 + 0.04 * i, 0.5)
    # Nebenflecke
    x, y = koord()
    r = np.random.default_rng(s)
    for _ in range(5):
        px, py, rr = 0.5 + r.normal(0, 0.22), 0.5 + r.normal(0, 0.22), r.uniform(0.02, 0.06)
        form = np.maximum(form, vt.smooth(rr + 0.003, rr - 0.003, np.sqrt((x - px) ** 2 + (y - py) ** 2) + (vt.fbm(s + 9, 12, 3) - 0.5) * 0.03))
    tiefe = ndimage.gaussian_filter(form, 25) ** 2
    col = vt.palette(tiefe, ["#3a0406", "#22020a", "#120104"])
    rand = np.clip(form - ndimage.gaussian_filter(form, 3) * 0.9, 0, 1)
    col = col + hx("#5a0a0c") * rand[..., None] * 0.6
    return col, form * 0.95, None


def blutspritzer(i):
    s = 1200 + i
    x, y = koord()
    cx, cy = 0.5, 0.5
    al = fleckform(s, 0.07, 0.12)
    r = np.random.default_rng(s)
    for _ in range(60):
        ang = r.random() * 6.28; d = r.uniform(0.1, 0.45); rr = r.uniform(0.004, 0.02) * (1 - d)
        px, py = cx + np.cos(ang) * d, cy + np.sin(ang) * d
        # Tropfen mit Schweif zur Mitte
        dx, dy = x - px, y - py
        along = dx * np.cos(ang) + dy * np.sin(ang); quer = -dx * np.sin(ang) + dy * np.cos(ang)
        tr = np.exp(-(quer ** 2) / (rr * rr * 0.5) - np.clip(-along, 0, None) ** 2 / (rr * rr * 30) - np.clip(along, 0, None) ** 2 / (rr * rr))
        al = np.maximum(al, np.clip(tr * 1.5, 0, 1))
    col = vt.palette(vt.fbm(s + 3, 20, 3), ["#4a0507", "#2e0306"])
    return col, al, None


def kratzspuren(i):
    s = 1300 + i
    x, y = koord()
    r = np.random.default_rng(s)
    rille = np.zeros((N, N), np.float32)
    ang = r.uniform(-0.5, 0.5); kr = r.uniform(-0.6, 0.6)
    for k in range(4 if i != 1 else 3):
        off = (k - 1.5) * 0.07
        # gebogene Linie
        u = (x - 0.5) * np.cos(ang) + (y - 0.5) * np.sin(ang)
        v = -(x - 0.5) * np.sin(ang) + (y - 0.5) * np.cos(ang) - off - kr * u * u
        laenge = vt.smooth(0.38, 0.25, np.abs(u + r.uniform(-0.04, 0.04)))
        breite = 0.012 * laenge + 0.001
        rille = np.maximum(rille, np.clip(1 - np.abs(v) / breite, 0, 1) * laenge)
    rille *= 0.7 + 0.3 * vt.fbm(s + 2, 30, 3)
    hoehe = 0.6 - 0.6 * rille + 0.15 * np.clip(ndimage.gaussian_filter(rille, 3) - rille, 0, 1) * 3
    col = vt.palette(rille, ["#3a3734", "#1a1816", "#0b0a09"])
    al = np.clip(ndimage.gaussian_filter(rille, 2) * 2.2, 0, 1)
    return col, al, hoehe


def spinnweben(i):
    s = 1400 + i
    x, y = koord()
    r = np.random.default_rng(s)
    # Netz in der Ecke oben links, Speichen + durchhängende Querfäden
    ang = np.arctan2(y, x); dist = np.sqrt(x * x + y * y)
    speichen = 9 + i * 2
    al = np.zeros((N, N), np.float32)
    winkel = np.sort(r.uniform(0.02, np.pi / 2 - 0.02, speichen))
    for w in winkel:
        d = np.abs(np.sin(ang - w)) * dist
        al = np.maximum(al, np.clip(1 - d * N / 1.4, 0, 1) * (dist < r.uniform(0.6, 0.95)))
    for k in range(1, 16):
        rad = k * 0.055 + r.uniform(-0.01, 0.01)
        # Durchhang zwischen den Speichen
        idx = np.clip(np.searchsorted(winkel, ang), 1, len(winkel) - 1)
        a0, a1 = winkel[idx - 1], winkel[idx]
        tt = np.clip((ang - a0) / (a1 - a0 + 1e-6), 0, 1)
        durch = rad - 0.02 * np.sin(np.pi * tt) * (rad * 2)
        d = np.abs(dist - durch)
        al = np.maximum(al, np.clip(1 - d * N / 1.2, 0, 1) * (ang > winkel[0]) * (ang < winkel[-1]))
    # Löcher und Staub
    loch = vt.smooth(0.62, 0.66, vt.fbm(s + 5, 4, 4))
    al = al * (1 - loch) * (0.55 + 0.45 * vt.fbm(s + 6, 40, 2))
    staub = vt.smooth(0.7, 0.85, vt.fbm(s + 7, 6, 4)) * vt.smooth(0.9, 0.2, dist) * 0.25
    al = np.clip(np.maximum(al, staub), 0, 1)
    col = np.ones((N, N, 3), np.float32) * hx("#8d8a84")
    return col, al, None


def rune_glyph(r, gr):
    """Zufällige Rune aus Strichen auf einem 3x3-Raster."""
    pts = [(gx, gy) for gx in range(3) for gy in range(3)]
    striche = []
    for _ in range(r.integers(3, 6)):
        a, b = r.choice(len(pts), 2, replace=False)
        striche.append((pts[a], pts[b]))
    y, x = np.mgrid[0:gr, 0:gr].astype(np.float32) / gr
    img = np.zeros((gr, gr), np.float32)
    for (x0, y0), (x1, y1) in striche:
        p0 = np.array([0.15 + 0.35 * x0, 0.12 + 0.38 * y0]); p1 = np.array([0.15 + 0.35 * x1, 0.12 + 0.38 * y1])
        d = p1 - p0; L = (d ** 2).sum()
        t = np.clip(((x - p0[0]) * d[0] + (y - p0[1]) * d[1]) / L, 0, 1)
        dist = np.sqrt((x - p0[0] - t * d[0]) ** 2 + (y - p0[1] - t * d[1]) ** 2)
        img = np.maximum(img, np.clip(1 - dist / 0.035, 0, 1))
    return img


def raetsel_symbole(i):
    r = np.random.default_rng(1500 + i)
    gr = N // 4
    rille = np.zeros((N, N), np.float32)
    for gy in range(4):
        for gx in range(4):
            g = rune_glyph(r, gr)
            # eingeritzter Rahmen um jedes Symbol
            yy, xx = np.mgrid[0:gr, 0:gr] / gr
            rahmen = np.clip(1 - np.abs(np.maximum(np.abs(xx - 0.5), np.abs(yy - 0.5)) - 0.44) / 0.012, 0, 1)
            rille[gy * gr:(gy + 1) * gr, gx * gr:(gx + 1) * gr] = np.maximum(g, rahmen * 0.7)
    rille *= 0.75 + 0.25 * vt.fbm(1501 + i, 20, 3)
    hoehe = 0.6 - 0.55 * rille
    col = vt.palette(rille, ["#2e2c29", "#141311", "#080807"])
    return col, np.clip(ndimage.gaussian_filter(rille, 1.5) * 2, 0, 1), hoehe


def inschrift(i):
    r = np.random.default_rng(1600 + i)
    gr = N // 12
    rille = np.zeros((N, N), np.float32)
    for zeile in range(6):
        for sp in range(12):
            if r.random() < 0.12:
                continue
            g = rune_glyph(r, gr)
            y0 = 120 + zeile * int(gr * 1.4)
            if y0 + gr > N:
                break
            rille[y0:y0 + gr, sp * gr:(sp + 1) * gr] = g
    rille *= 0.6 + 0.4 * vt.fbm(1601 + i, 15, 3)        # stellenweise verwittert
    rille *= vt.smooth(0.25, 0.45, vt.fbm(1602 + i, 3, 3))
    hoehe = 0.6 - 0.55 * rille
    col = vt.palette(rille, ["#2a2825", "#121110", "#080706"])
    return col, np.clip(ndimage.gaussian_filter(rille, 1.2) * 2, 0, 1), hoehe


def strichliste(i):
    """Strichliste eines Fristhalters: Fünfergruppen, zum Ende hin krakeliger."""
    r = np.random.default_rng(1700 + i)
    x, y = koord()
    rille = np.zeros((N, N), np.float32)
    gruppen = [37, 64, 12][i % 3]
    for gidx in range(gruppen):
        gx = 0.06 + (gidx % 10) * 0.092; gy = 0.08 + (gidx // 10) * 0.13
        if gy > 0.9:
            break
        zitter = 0.002 + 0.006 * gidx / gruppen
        n_str = 5 if gidx < gruppen - 1 else r.integers(1, 5)
        for k in range(min(4, n_str)):
            px = gx + k * 0.014 + r.normal(0, zitter)
            u = (y - gy) / 0.08
            d = np.abs(x - px - (u - 0.5) * r.normal(0, 0.01))
            rille = np.maximum(rille, np.clip(1 - d / 0.0025, 0, 1) * (u > 0) * (u < 1))
        if n_str == 5:
            # Querstrich
            u = (x - gx + 0.006) / 0.06
            d = np.abs((y - gy - 0.065) + (x - gx) * 0.9)
            rille = np.maximum(rille, np.clip(1 - d / 0.0025, 0, 1) * (u > 0) * (u < 1))
    hoehe = 0.6 - 0.5 * rille
    col = np.ones((N, N, 3), np.float32) * hx("#6d6a64")
    return col, rille * 0.9, hoehe


def schutzrune(i):
    x, y = koord()
    r = np.sqrt((x - 0.5) ** 2 + (y - 0.5) ** 2); a = np.arctan2(y - 0.5, x - 0.5)
    ringe = np.clip(1 - np.abs(r - 0.42) / 0.006, 0, 1) + np.clip(1 - np.abs(r - 0.36) / 0.004, 0, 1)
    rr = np.random.default_rng(1800)
    zeichen = np.zeros((N, N), np.float32)
    gr = 90
    for k in range(12):
        g = rune_glyph(rr, gr)
        w = k / 12 * 2 * np.pi
        cx, cy = int((0.5 + 0.39 * np.cos(w)) * N - gr / 2), int((0.5 + 0.39 * np.sin(w)) * N - gr / 2)
        zeichen[cy:cy + gr, cx:cx + gr] = np.maximum(zeichen[cy:cy + gr, cx:cx + gr], g)
    stern = np.zeros((N, N), np.float32)
    for k in range(6):
        w = k / 6 * np.pi
        d = np.abs(np.sin(a - w)) * r
        stern = np.maximum(stern, np.clip(1 - d / 0.004, 0, 1) * (r < 0.33))
    mitte = np.clip(1 - np.abs(r - 0.1) / 0.006, 0, 1)
    al = np.clip(ringe + zeichen + stern * 0.8 + mitte, 0, 1)
    glow = ndimage.gaussian_filter(al, 8) * 1.5
    col = hx("#ffcf7a") * al[..., None] + hx("#ff9a2a") * glow[..., None] * 0.5
    return np.clip(col, 0, 1), np.clip(al + glow * 0.4, 0, 1), None


def dornmarkierung(i):
    """Kaum sichtbare Ranke am Boden, warnt Aufmerksame vor der nächsten Falle."""
    x, y = koord()
    r = np.random.default_rng(1900 + i)
    al = np.zeros((N, N), np.float32)
    t = np.linspace(0, 1, 2000)
    px = 0.2 + 0.6 * t; py = 0.5 + 0.15 * np.sin(t * 7 + i) + 0.05 * np.sin(t * 23)
    from scipy.spatial import cKDTree
    d, _ = cKDTree(np.stack([px, py], 1) * N).query(np.stack([x.ravel(), y.ravel()], 1) * N)
    d = d.reshape(N, N)
    breite = 5
    al = np.clip(1 - d / breite, 0, 1)
    for k in range(0, 2000, 120):
        sx, sy = px[k] * N, py[k] * N
        dd = np.sqrt((x * N - sx - 10) ** 2 + (y * N - sy - 12 * (1 if (k // 120) % 2 else -1)) ** 2)
        al = np.maximum(al, np.clip(1 - dd / 6, 0, 1))
    col = np.ones((N, N, 3), np.float32) * hx("#14140f")
    return col, al * 0.8, 0.6 - 0.3 * al


DECALS = {
    "Blutlache": (blutlache, 3), "Blutspritzer": (blutspritzer, 3), "Kratzspuren": (kratzspuren, 3),
    "Spinnweben": (spinnweben, 3), "Raetselsymbole": (raetsel_symbole, 2), "Inschrift": (inschrift, 2),
    "Strichliste_Fristhalter": (strichliste, 3), "Schutzrune": (schutzrune, 1), "Dorn_Warnmarkierung": (dornmarkierung, 2),
}


# ------------------------------------------------------------- Bildschirm-Overlays (1920x1080)
def overlays(out):
    W, H = 1920, 1080
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = (x - W / 2) / (H / 2), (y - H / 2) / (H / 2)
    r = np.sqrt(u * u + v * v)
    n = np.asarray(Image.fromarray((vt.fbm(2001, 6, 5) * 255).astype(np.uint8)).resize((W, H)), np.float32) / 255
    n2 = np.asarray(Image.fromarray((vt.fbm(2002, 20, 4) * 255).astype(np.uint8)).resize((W, H)), np.float32) / 255
    os.makedirs(out, exist_ok=True)
    # Erschöpfung: kalter Frost vom Rand
    a = vt.smooth(0.9, 1.6, r + (n - 0.5) * 0.5) * 0.85
    col = vt.palette(n2, ["#0a2a3a", "#2a6a8a", "#a8dcef"])
    Image.fromarray(vt.to8(np.dstack([col, a])), "RGBA").save(f"{out}/T_Overlay_Erschoepfung.png", optimize=True)
    # Störenfried-Bruch / Lähmung: rote Risse und Dunkelheit vom Rand
    risse = 1 - vt.smooth(0.0, 0.012, np.abs(n2 - 0.5))
    a = np.clip(vt.smooth(0.7, 1.5, r) * 0.9 + risse * vt.smooth(0.5, 1.2, r) * 0.8, 0, 1)
    col = hx("#3a0204") * (1 - risse[..., None]) + hx("#ff2a1a") * risse[..., None]
    Image.fromarray(vt.to8(np.dstack([col, a])), "RGBA").save(f"{out}/T_Overlay_Stoerenfried_Bruch.png", optimize=True)
    # Erinnerungsschleier: milchiger, sepiafarbener Rand
    a = vt.smooth(0.6, 1.5, r + (n - 0.5) * 0.3) * 0.75
    col = vt.palette(n, ["#c9b08a", "#e8d8bc", "#f6eedf"])
    Image.fromarray(vt.to8(np.dstack([col, a])), "RGBA").save(f"{out}/T_Overlay_Erinnerungsschleier.png", optimize=True)


# ------------------------------------------------------------- Farbstimmungen (Unreal-LUT 256x16)
def luts(out):
    os.makedirs(out, exist_ok=True)
    rr = np.tile(np.linspace(0, 1, 16), 16)
    lut = np.zeros((16, 256, 3), np.float32)
    for b in range(16):
        for g in range(16):
            for r_ in range(16):
                lut[g, b * 16 + r_] = (r_ / 15, g / 15, b / 15)

    def stil(name, fn):
        c = fn(lut.copy())
        Image.fromarray(vt.to8(np.clip(c, 0, 1))).save(f"{out}/T_LUT_{name}.png")

    def grade(c, satt, tint, kontrast, schatten, licht, hell=1.0):
        lum = c.mean(-1, keepdims=True)
        c = lum + (c - lum) * satt
        c = (c - 0.5) * kontrast + 0.5
        c = c * hell
        lum = np.clip(c.mean(-1, keepdims=True), 0, 1)
        c = c + hx(schatten) * (1 - lum) * 0.15 + hx(licht) * lum * 0.1
        return c * tint

    stil("Neutral", lambda c: c)
    stil("Physisch_Kalt", lambda c: grade(c, 0.7, hx("#d8e6f0"), 1.08, "#0a1f2e", "#cfe8f5", 0.95))
    stil("Dorn_Giftgruen", lambda c: grade(c, 0.75, hx("#dcebcc"), 1.12, "#0c1e06", "#d6f0a8", 0.92))
    stil("Blut_Rot", lambda c: grade(c, 0.85, hx("#f2d2cc"), 1.15, "#2a0204", "#ffb8a0", 0.9))
    stil("Erinnerung_Sepia", lambda c: grade(c, 0.35, hx("#f0e0c4"), 0.92, "#2a1e10", "#fff0d8", 1.02))
    stil("Voellerei_Farblos", lambda c: grade(c, 0.15, hx("#e6e3df"), 1.2, "#080808", "#bbbbbb", 0.85))


if __name__ == "__main__":
    out = sys.argv[1]
    for name, (fn, anz) in DECALS.items():
        for i in range(anz):
            col, al, h = fn(i)
            speichern(f"{out}/Decals", f"T_Decal_{name}_{i + 1:02d}", col, al, h)
        print("ok", name, flush=True)
    overlays(f"{out}/Bildschirm")
    print("ok Overlays", flush=True)
    luts(f"{out}/Farbstimmung")
    print("ok LUTs", flush=True)
