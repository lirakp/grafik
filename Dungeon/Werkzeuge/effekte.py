"""
Velmora – Dungeon-Effekte als Flipbooks (8 x 8 Bilder, 256 px, RGBA) für Unreal.

Schleifen laufen nahtlos (letztes Bild geht ins erste über). Einmal-Effekte
(Kern zerspringt, Eingang schließt sich) laufen einmal von vorne nach hinten.
Aufruf: python3 effekte.py AUSGABE
"""
import os
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

C, G = 256, 8
FR = G * G
NZ = 256


def hexcol(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def ramp(t, cols):
    cols = np.stack([hexcol(c) for c in cols])
    t = np.clip(t, 0, 1) * (len(cols) - 1)
    i = np.minimum(t.astype(int), len(cols) - 2)
    f = (t - i)[..., None]
    return cols[i] * (1 - f) + cols[i + 1] * f


def torus(seed, freq, okt=5):
    r = np.random.default_rng(seed)
    out = np.zeros((NZ, NZ), np.float32); amp = 1.0; tot = 0.0
    fy = np.fft.fftfreq(NZ)[:, None] * NZ; fx = np.fft.fftfreq(NZ)[None, :] * NZ
    for o in range(okt):
        F = np.fft.fft2(r.standard_normal((NZ, NZ)))
        f = freq * 2 ** o
        F *= np.exp(-(fx ** 2 + fy ** 2) / (2 * f * f))
        n = np.real(np.fft.ifft2(F)); n = (n - n.mean()) / (n.std() + 1e-8)
        out += amp * n; tot += amp; amp *= 0.5
    out /= tot
    return (out - out.min()) / (out.max() - out.min())


def probe(tex, u, v):
    u, v = np.broadcast_arrays(np.asarray(u, np.float32), np.asarray(v, np.float32))
    return ndimage.map_coordinates(tex, [(v % 1) * NZ, (u % 1) * NZ], order=1, mode="grid-wrap")


def xy():
    y, x = np.mgrid[0:C, 0:C].astype(np.float32)
    return (x + 0.5) / C, (y + 0.5) / C


def sm(a, b, x):
    t = np.clip((x - a) / (b - a + 1e-8), 0, 1)
    return t * t * (3 - 2 * t)


def blob(x, y, px, py, r):
    return np.exp(-((x - px) ** 2 + (y - py) ** 2) / (r * r))


# ----------------------------------------------------------------- Effekte
def fackelfeuer(t, n1, n2):
    x, y = xy()
    yy = 1 - y                                    # 0 unten, 1 oben
    # verzerrtes Rauschen, das nach oben strömt (ganze Perioden pro Schleife -> nahtlos)
    wx = (probe(n2, x * 1.5, y * 1.5 + t * 2) - 0.5) * 0.25 * yy
    a = probe(n1, (x + wx) * 2.0, y * 1.6 + t * 3)
    b = probe(n2, (x + wx) * 4.0 + 0.3, y * 3.2 + t * 6)
    rausch = 0.65 * a + 0.35 * b
    breite = 0.26 * np.clip(1 - yy, 0, 1) ** 0.55 + 0.015
    form = np.clip(1 - np.abs(x - 0.5 - wx * 0.5) / breite, 0, 1) * sm(0.0, 0.1, yy)
    wert = form * 1.25 - yy * 0.85 + (rausch - 0.5) * 1.1
    flamme = sm(0.02, 0.4, wert)
    heiss = np.clip(wert * 1.3, 0, 1)
    col = ramp(heiss, ["#3a0700", "#b0300a", "#f2701a", "#ffc855", "#fff6d8"]) * (0.55 + 0.9 * heiss[..., None])
    return np.clip(col, 0, 1), np.clip(flamme * 1.2, 0, 1)


def bodennebel(t, n1, n2):
    x, y = xy()
    a = probe(n1, x * 0.8 + t, y * 0.8)
    b = probe(n2, x * 1.5 - t * 2, y * 1.5 + 0.4)
    rand = sm(0.5, 0.18, np.abs(x - 0.5)) * sm(0.5, 0.15, np.abs(y - 0.5))
    dichte = np.clip((a * 0.65 + b * 0.35 - 0.3) * 1.8, 0, 1) * rand
    return ramp(dichte, ["#3a3d42", "#6b7078", "#9aa0a8"]), dichte * 0.55


def partikel(t, seed, anzahl, farbe, gr, steigen, kreis, glow, hell=1.0):
    """Schwebende Teilchen auf geschlossenen Bahnen -> nahtlose Schleife."""
    x, y = xy()
    r = np.random.default_rng(seed)
    col = np.zeros((C, C, 3), np.float32); al = np.zeros((C, C), np.float32)
    for _ in range(anzahl):
        x0, y0, ph = r.random(), r.random(), r.random()
        k = r.integers(1, 3)
        px = (x0 + kreis * np.sin(2 * np.pi * (k * t + ph))) % 1.0
        py = (y0 - steigen * ((t + ph) % 1.0)) % 1.0
        hell_t = 0.5 + 0.5 * np.sin(2 * np.pi * (t * 2 + ph))
        sz = gr * (0.6 + 0.8 * r.random())
        b = blob(x, y, px, py, sz)
        g = blob(x, y, px, py, sz * glow) * 0.35
        w = np.clip(b + g, 0, 1) * (0.4 + 0.6 * hell_t) * hell
        col += farbe * w[..., None]; al = np.maximum(al, w)
    rand = sm(0.5, 0.35, np.abs(x - 0.5)) * sm(0.5, 0.35, np.abs(y - 0.5))
    return np.clip(col, 0, 1), np.clip(al * rand, 0, 1)


def staub(t, n1, n2):
    return partikel(t, 11, 70, hexcol("#d9c7a3"), 0.006, 0.15, 0.03, 3, 0.8)


def sporen(t, n1, n2):
    return partikel(t, 12, 45, hexcol("#b8f05a"), 0.008, 0.6, 0.05, 4, 1.0)


def erinnerungsfetzen(t, n1, n2):
    c, a = partikel(t, 13, 35, hexcol("#f3e2bf"), 0.012, 1.0, 0.08, 3, 1.0)
    return c, a


def giftgas(t, n1, n2):
    x, y = xy()
    a = probe(n1, x * 1.2 + 0.1 * np.sin(2 * np.pi * t), y * 1.2 + t * 2)
    b = probe(n2, x * 2.5, y * 2.5 + t * 3)
    kugel = sm(0.5, 0.05, np.sqrt((x - 0.5) ** 2 + (y - 0.55) ** 2))
    dichte = np.clip((0.6 * a + 0.4 * b) * 1.4 * kugel - 0.15, 0, 1)
    return ramp(dichte, ["#0e2208", "#2d5a12", "#76b82a", "#c8f07a"]), dichte * 0.75


def fliegen(t, n1, n2):
    x, y = xy()
    r = np.random.default_rng(21)
    col = np.zeros((C, C, 3), np.float32); al = np.zeros((C, C), np.float32)
    for _ in range(9):
        cx, cy = 0.5 + r.normal(0, 0.08), 0.5 + r.normal(0, 0.08)
        a, b = r.uniform(0.08, 0.25), r.uniform(0.06, 0.2)
        kx, ky, ph = r.integers(1, 4), r.integers(2, 6), r.random() * 6.28
        px = cx + a * np.sin(2 * np.pi * kx * t + ph)
        py = cy + b * np.sin(2 * np.pi * ky * t + ph * 1.7)
        w = blob(x, y, px, py, 0.009) + blob(x, y, px, py, 0.02) * 0.25 * (0.5 + 0.5 * np.sin(t * 200 + ph))
        al = np.maximum(al, np.clip(w, 0, 1))
    return col + hexcol("#080706"), al


def tropfen(t, n1, n2):
    x, y = xy()
    col = np.zeros((C, C, 3), np.float32); al = np.zeros((C, C), np.float32)
    # Tropfen fällt in der ersten Hälfte, dann Ring auf der Pfütze
    if t < 0.5:
        k = t / 0.5
        py = 0.05 + 0.75 * k * k
        w = blob(x / 0.6, y, 0.5 / 0.6, py, 0.012) + blob(x / 0.6, y, 0.5 / 0.6, py - 0.03, 0.008) * 0.6
        al = np.clip(w, 0, 1) * 0.9; col += hexcol("#9fb6c4") * al[..., None]
    else:
        k = (t - 0.5) / 0.5
        rr = np.sqrt(((x - 0.5) / 1.0) ** 2 + ((y - 0.82) / 0.3) ** 2)
        for i in range(2):
            kk = max(0.0, k - i * 0.2)
            ring = np.exp(-((rr - kk * 0.4) ** 2) / 0.0004) * (1 - kk) * (kk > 0)
            al = np.maximum(al, ring * 0.8)
        spritz = blob(x, y, 0.5, 0.8 - 0.12 * np.sin(np.pi * min(1, k * 2)), 0.01) * (k < 0.5)
        al = np.maximum(al, spritz)
        col += hexcol("#a9c0cc") * al[..., None]
    return col, al


def kern_zerspringt(t, n1, n2):
    """Einmal-Effekt: Kern blitzt auf, zerspringt in Splitter, Licht verglimmt."""
    x, y = xy()
    r = np.random.default_rng(31)
    col = np.zeros((C, C, 3), np.float32); al = np.zeros((C, C), np.float32)
    blitz = np.exp(-((t - 0.12) ** 2) / 0.003)
    kern = blob(x, y, 0.5, 0.5, 0.08 * (1 - sm(0.1, 0.18, t)) + 0.001)
    glow = blob(x, y, 0.5, 0.5, 0.25 + 0.3 * blitz) * (0.3 + 1.2 * blitz) * (1 - sm(0.2, 0.9, t))
    al = np.maximum(al, np.clip(kern + glow, 0, 1))
    col += hexcol("#e8f7ff") * kern[..., None] + hexcol("#7fd8ff") * glow[..., None]
    if t > 0.12:
        k = (t - 0.12) / 0.88
        for _ in range(26):
            ang = r.random() * 6.28; v = r.uniform(0.25, 0.55)
            px = 0.5 + np.cos(ang) * v * k; py = 0.5 + np.sin(ang) * v * k + 0.25 * k * k
            # längliche Splitter in Flugrichtung
            dx, dy = x - px, y - py
            along = dx * np.cos(ang) + dy * np.sin(ang); quer = -dx * np.sin(ang) + dy * np.cos(ang)
            s = np.exp(-(along ** 2) / 0.0004 - (quer ** 2) / 0.00003) * (1 - k) ** 0.7
            al = np.maximum(al, s); col += hexcol("#bfeaff") * s[..., None]
    return np.clip(col, 0, 1), np.clip(al, 0, 1)


def eingang_schliesst(t, n1, n2, wand=None):
    """Einmal-Effekt: Steinwand wächst vom Rand nach innen über die Öffnung."""
    x, y = xy()
    rr = np.sqrt(((x - 0.5) / 0.5) ** 2 + ((y - 0.5) / 0.5) ** 2)
    rauschen = probe(n1, x * 2, y * 2)
    front = 1.15 - t * 1.25                            # Radius, bis zu dem noch offen ist
    zu = sm(front - 0.02, front + 0.02, rr + (rauschen - 0.5) * 0.35)
    kante = np.exp(-((rr + (rauschen - 0.5) * 0.35 - front) ** 2) / 0.0015) * (t < 0.98)
    stein = wand if wand is not None else np.full((C, C, 3), 0.1, np.float32)
    col = stein * zu[..., None] + hexcol("#5ec8ff") * kante[..., None] * 1.2
    return np.clip(col, 0, 1), np.clip(zu + kante, 0, 1)


EFFEKTE = {
    "Fackelfeuer": (fackelfeuer, True, (41, 3), (42, 6)),
    "Bodennebel": (bodennebel, True, (43, 3), (44, 5)),
    "Staub": (staub, True, (45, 3), (46, 3)),
    "Giftgas": (giftgas, True, (47, 3), (48, 6)),
    "Sporen": (sporen, True, (49, 3), (50, 3)),
    "Erinnerungsfetzen": (erinnerungsfetzen, True, (51, 3), (52, 3)),
    "Fliegen": (fliegen, True, (53, 3), (54, 3)),
    "Wassertropfen": (tropfen, True, (55, 3), (56, 3)),
    "Kern_zerspringt": (kern_zerspringt, False, (57, 3), (58, 3)),
    "Eingang_schliesst": (eingang_schliesst, False, (59, 5), (60, 3)),
}


def main():
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    wand = None
    wp = "/home/claude/dungeon/Dungeonwand/Variante_03/Physisch/T_Dungeonwand_V03_Physisch_BaseColor.png"
    if os.path.exists(wp):
        wand = np.asarray(Image.open(wp).convert("RGB").resize((C, C)), np.float32) / 255 * 2.2
    for name, (fn, schleife, s1, s2) in [(k, v) for k, v in EFFEKTE.items() if len(sys.argv) < 3 or k in sys.argv[2].split(",")]:
        n1, n2 = torus(*s1), torus(*s2)
        sheet = np.zeros((C * G, C * G, 4), np.float32)
        gif = []
        for f in range(FR):
            t = f / FR if schleife else f / (FR - 1)
            if name == "Eingang_schliesst":
                c, a = fn(t, n1, n2, wand)
            else:
                c, a = fn(t, n1, n2)
            gy, gx = divmod(f, G)
            sheet[gy * C:(gy + 1) * C, gx * C:(gx + 1) * C] = np.dstack([c, a])
            bg = hexcol("#16141a")
            comp = c * a[..., None] + bg * (1 - a[..., None]) if name not in ("Fackelfeuer", "Sporen", "Erinnerungsfetzen", "Kern_zerspringt") else np.clip(bg + c * a[..., None] * 1.2, 0, 1)
            gif.append(Image.fromarray((comp * 255).astype(np.uint8)))
        Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGBA").save(f"{out}/T_FX_{name}_Flipbook.png", optimize=True)
        gif[0].save(f"{out}/Vorschau_FX_{name}.gif", save_all=True, append_images=gif[1:], duration=40, loop=0)
        print("ok", name, flush=True)


if __name__ == "__main__":
    main()
