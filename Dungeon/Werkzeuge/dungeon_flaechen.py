"""
Velmora – Dungeon-Flächen mit kombinierbaren Varianten.

Jede Fläche hat mehrere Varianten. Alle Varianten einer Fläche teilen sich den
Randstreifen und lassen sich deshalb beliebig nebeneinander/übereinander legen.

Aufruf:  python3 dungeon_flaechen.py AUSGABE FLAECHE [VARIANTEN] [GROESSE]
"""
import os
import sys
sys.path.insert(0, "/home/claude/texgen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
import velmora_textures as vt
from PIL import Image, ImageDraw
from scipy import ndimage
import dungeonwand_varianten as dv

RAND = dv.RAND


def S(px):
    """Pixelmaße auf die Auflösung umrechnen (Werte sind für 1024 gedacht)."""
    return px * vt.N / 1024


def kontext(variante):
    m = dv.innen_maske()
    F = lambda fn, seed, *a, **k: dv.mix(fn, seed, variante, m, *a, **k)
    return m, F


def geteilte_punkte(seed, variante, anzahl):
    """Voronoi-Punkte: nahe dem Rand für alle Varianten gleich, innen je Variante neu."""
    a = np.random.default_rng(seed).random((anzahl, 2)).astype(np.float32)
    d = np.minimum(np.minimum(a[:, 0], 1 - a[:, 0]), np.minimum(a[:, 1], 1 - a[:, 1]))
    rand = a[d < RAND * 0.75]
    b = np.random.default_rng(seed + 1000 * variante).random((anzahl, 2)).astype(np.float32)
    d2 = np.minimum(np.minimum(b[:, 0], 1 - b[:, 0]), np.minimum(b[:, 1], 1 - b[:, 1]))
    innen = (a if variante == 0 else b)[(d if variante == 0 else d2) >= RAND * 0.75]
    return np.concatenate([rand, innen])


def linie(f, breite):
    """Dünne, verschlungene Linie aus einem Rauschfeld (für Ranken, Adern, Wurzeln)."""
    return 1 - vt.smooth(0.0, breite, np.abs(f - 0.5))


from scipy.spatial import cKDTree


def ranken(seed, variante, m, anzahl=5, breite=18, dornen_abstand=38, dorn_laenge=22):
    """Echte Ranken als Kurven. Rand-Ranken für alle Varianten gleich, innere je Variante.
    Liefert: Maske, runde Höhe, Dornen-Höhe."""
    N = vt.N
    br, dl, da = S(breite), S(dorn_laenge), S(dornen_abstand)
    kurven = []
    for quelle, anz in ((seed, anzahl), (seed + 1000 * (variante + 1), anzahl)):
        r = np.random.default_rng(quelle)
        for _ in range(anz):
            t = np.linspace(0, 1, 3000)
            k1, k2 = r.integers(1, 3), r.integers(2, 5)
            p1, p2, y0 = r.random() * 6.28, r.random() * 6.28, r.random()
            a1, a2 = r.uniform(0.05, 0.16), r.uniform(0.01, 0.05)
            schraeg = r.integers(-1, 2)          # ganzzahlige Neigung -> nahtlos
            x = t
            y = y0 + schraeg * t + a1 * np.sin(2 * np.pi * k1 * t + p1) + a2 * np.sin(2 * np.pi * k2 * t + p2)
            if r.random() < 0.5:
                x, y = y, x                       # auch senkrechte Ranken
            kurven.append((np.stack([x % 1, y % 1], 1) * N, quelle == seed))
    yy, xx = np.mgrid[0:N, 0:N]
    gitter = np.stack([xx.ravel(), yy.ravel()], 1).astype(np.float32)
    maske = np.zeros(N * N, np.float32); hoehe = np.zeros(N * N, np.float32); dorn = np.zeros(N * N, np.float32)
    for pts, geteilt in kurven:
        baum = cKDTree(pts, boxsize=N + 1e-3)
        d, i = baum.query(gitter, distance_upper_bound=br + dl + 2)
        d = np.where(np.isfinite(d), d, 1e9)
        w = br * (0.75 + 0.25 * np.sin(i / 3000 * 37.0))      # Ranke wird dicker und dünner
        mk = np.clip((w - d) / 2.0, 0, 1)
        hk = np.sqrt(np.clip(1 - (d / w) ** 2, 0, 1))
        if not geteilt:
            mfl = m.ravel()
            mk, hk = mk * mfl, hk * mfl
        maske = np.maximum(maske, mk); hoehe = np.maximum(hoehe, hk)
        # Dornen: alle paar Pixel entlang der Kurve, abwechselnd links/rechts
        schritt = max(1, int(3000 * da / (N * 1.3)))
        idx = np.arange(0, len(pts) - 1, schritt)
        tang = pts[np.minimum(idx + 1, len(pts) - 1)] - pts[idx]
        tang /= np.linalg.norm(tang, axis=1, keepdims=True) + 1e-6
        norm = np.stack([-tang[:, 1], tang[:, 0]], 1) * np.where(np.arange(len(idx)) % 2, 1, -1)[:, None]
        basis = pts[idx] + norm * w.mean() * 0.8
        spitze = basis + (norm * 0.8 + tang * 0.4) * dl
        for s_ in np.linspace(0, 1, 8):
            pt = (basis * (1 - s_) + spitze * s_) % N
            bd = cKDTree(pt, boxsize=N + 1e-3)
            dd, _ = bd.query(gitter, distance_upper_bound=6 * N / 1024)
            dd = np.where(np.isfinite(dd), dd, 1e9)
            rad = (1 - s_) * 5.5 * N / 1024 + 0.6
            dk = np.clip(1 - dd / rad, 0, 1) * (1 - s_ * 0.3)
            if not geteilt:
                dk = dk * m.ravel()
            dorn = np.maximum(dorn, dk)
    return maske.reshape(N, N), hoehe.reshape(N, N), dorn.reshape(N, N)


# ------------------------------------------------------------------ Flächen
def hoehlenwand(v):
    m, F = kontext(v)
    schicht = F(vt.fbm, 301, 3, 5, aniso=(4.0, 1.0))           # schräge Gesteinsschichten
    grat = 1 - np.abs(F(vt.fbm, 302, 6, 6) * 2 - 1)               # scharfe Grate
    knollen = F(vt.fbm, 303, 3, 4)
    feine = F(vt.fbm, 304, 40, 4)
    spalt = linie(F(vt.fbm, 305, 3, 5), 0.02) * vt.smooth(0.45, 0.6, F(vt.fbm, 306, 2, 3))
    brocken = F(vt.fbm, 313, 2, 3)
    h = 0.35 * knollen + 0.35 * grat ** 1.2 + 0.2 * schicht + 0.15 * feine + 0.25 * brocken - 0.5 * spalt
    h = vt.smooth(0.15, 0.95, h)
    t = 0.4 * schicht + 0.3 * knollen + 0.3 * feine
    alb = vt.palette(t, ["#0b0b0c", "#151517", "#211f1d", "#2c2a26", "#1a1b1c"])
    alb = alb * (0.55 + 0.7 * h)[..., None]
    mineral = vt.smooth(0.78, 0.9, F(vt.fbm, 307, 12, 4)) * grat
    alb = alb + vt.hexcol("#2a2c2c") * 0.4 * mineral[..., None]
    lauf = vt.smooth(0.6, 0.8, F(vt.fbm, 308, 30, 4, aniso=(1.0, 16.0)))
    alb = alb * (1 - 0.4 * lauf[..., None])
    alb = alb * (1 - 0.6 * spalt[..., None])
    moos = vt.smooth(0.74, 0.86, F(vt.fbm, 309, 5, 5) + 0.2 * (1 - h)) * (0.6 if v % 3 else 1.0)
    alb = alb * (1 - 0.6 * moos[..., None]) + vt.palette(vt.fnoise(310, 120), ["#0e140b", "#16200f"]) * 0.6 * moos[..., None]
    rau = np.clip(0.88 + 0.08 * feine - 0.5 * lauf, 0.25, 1)
    senke = np.clip(spalt + (1 - h) * 0.5, 0, 1)
    ader = linie(F(vt.fbm, 311, 3, 6), 0.010) * vt.smooth([0.66, 0.6, 0.8, 0.62, 0.7, 0.9][v % 6], 0.8 + 0.1 * (v % 2), F(vt.fbm, 312, 2, 3)) * m
    return dict(alb=alb, hoehe=h, rau=rau, senke=senke, lauf=lauf, ader=ader)


def bodenplatten(v):
    m, F = kontext(v)
    pts = geteilte_punkte(401, v, 16)
    f1, f2, cid = vt.voronoi(0, 0, points=pts)
    kante = (f2 - f1) * vt.N
    chip = F(vt.fbm, 402, 14, 5)
    fuge = S(3) + S(16) * vt.smooth(0.5, 0.9, chip)
    platte = vt.smooth(0, 1, (kante - fuge) / S(4))
    look = np.random.default_rng(403).random((len(pts), 4)).astype(np.float32)[cid]
    sprung = linie(F(vt.fbm, 404, 4, 6), 0.012) * vt.smooth(0.45, 0.6, F(vt.fbm, 405, 3, 3))
    grob = F(vt.fbm, 406, 10, 6)
    abgetreten = vt.smooth(0.3, 0.8, F(vt.fbm, 407, 2, 3))       # glatt gelaufene Wege
    h = platte * (0.6 + 0.25 * look[..., 0] + 0.15 * grob * (1 - 0.6 * abgetreten)) - 0.3 * sprung * platte
    h = np.clip(h, 0, 1)
    alb = vt.palette(0.5 * look[..., 1] + 0.3 * grob + 0.2 * F(vt.fnoise, 408, 250), ["#121212", "#1a1918", "#23211e", "#1c1d1e"])
    alb = alb * (0.7 + 0.5 * look[..., 2])[..., None]
    erde = vt.palette(F(vt.fbm, 409, 50, 3), ["#0a0806", "#120e0a", "#19140e"])
    alb = alb * platte[..., None] + erde * (1 - platte[..., None])
    # Knochensplitter in den Ritzen
    k1, k2, kid = vt.voronoi(410 + v, 400)
    knochen = vt.smooth(0.5, 0.7, 1 - k1 * 60) * (vt.cell_rand(kid, 411, 400) > 0.86) * (1 - platte)
    alb = alb * (1 - knochen[..., None]) + vt.hexcol("#2e2a22") * knochen[..., None]
    h = np.clip(h + 0.15 * knochen, 0, 1)
    dreck = np.clip((1 - h) * 0.7 + sprung, 0, 1) * F(vt.fbm, 412, 6, 4)
    alb = alb * (1 - 0.5 * dreck[..., None])
    # Pfützen: nur in manchen Varianten, nie am Rand
    pf = vt.smooth(0.62, 0.66, F(vt.fbm, 413, 3, 4) + 0.15 * (1 - h)) * m * (v % 3 != 2)
    alb = alb * (1 - 0.45 * pf[..., None])
    h = h * (1 - pf) + 0.25 * pf
    rau = np.clip(0.85 + 0.1 * grob - 0.35 * abgetreten * platte, 0.2, 1) * (1 - pf) + 0.2 * pf
    return dict(alb=alb, hoehe=h, rau=rau, senke=np.clip(1 - platte + sprung, 0, 1), lauf=pf, ader=np.zeros_like(h))


def erdboden(v):
    m, F = kontext(v)
    erde = F(vt.fbm, 501, 6, 6)
    f1, f2, cid = vt.voronoi(502 + v, 900)
    stein = vt.smooth(0, 1, np.clip(1 - f1 * 70, 0, 1)) * (vt.cell_rand(cid, 503, 900) > 0.55)
    gr = vt.cell_rand(cid, 504, 900)
    f1b, _, cidb = vt.voronoi(505 + v, 140)
    brocken = vt.smooth(0, 1, np.clip(1 - f1b * 22, 0, 1)) * (vt.cell_rand(cidb, 506, 140) > 0.75)
    wurzel = linie(F(vt.fbm, 507, 2, 5), 0.014) * vt.smooth(0.5, 0.62, F(vt.fbm, 508, 2, 3))
    h = 0.35 * erde + 0.35 * stein * (0.5 + 0.5 * gr) + 0.55 * brocken + 0.2 * ndimage.gaussian_filter(wurzel, S(2), mode="wrap")
    h = np.clip(h, 0, 1)
    alb = vt.palette(erde, ["#0b0907", "#14100b", "#1d1710", "#120f0c"])
    alb = alb * (1 - stein[..., None]) + vt.palette(gr, ["#1a1a1a", "#262422", "#302d29"]) * stein[..., None]
    alb = alb * (1 - brocken[..., None]) + vt.palette(vt.cell_rand(cidb, 509, 140), ["#151515", "#1f1e1d"]) * brocken[..., None]
    alb = alb * (1 - wurzel[..., None]) + vt.hexcol("#1a120b") * wurzel[..., None]
    pf = vt.smooth(0.68, 0.71, F(vt.fbm, 510, 4, 4) + 0.1 * (1 - h)) * m * (v % 2 == 0)
    alb = alb * (1 - 0.7 * pf[..., None])
    h = h * (1 - pf) + 0.2 * pf
    rau = np.clip(0.92 - 0.1 * stein, 0.2, 1) * (1 - pf) + 0.2 * pf
    return dict(alb=alb, hoehe=h, rau=rau, senke=1 - h, lauf=pf, ader=np.zeros_like(h))


def decke(v):
    m, F = kontext(v)
    d = hoehlenwand(v)
    # Tropfsteinansätze: kleine Kegel
    f1, _, cid = vt.voronoi(601 + v, 120)
    kegel = np.clip(1 - f1 * 35, 0, 1) ** 2 * (vt.cell_rand(cid, 602, 120) > 0.6)
    # Wurzeln, die durch die Decke brechen, und Kalkkrusten
    wurzel = np.clip(linie(F(vt.fbm, 603, 2, 5), 0.02) + 0.6 * linie(F(vt.fbm, 604, 5, 5), 0.008), 0, 1)
    wurzel *= vt.smooth(0.4, 0.55, F(vt.fbm, 605, 2, 3))
    kruste = vt.smooth(0.65, 0.8, F(vt.fbm, 606, 6, 5))
    h = np.clip(d["hoehe"] * 0.8 + 0.5 * kegel + 0.25 * ndimage.gaussian_filter(wurzel, S(2.5), mode="wrap"), 0, 1)
    alb = d["alb"] * (1 - wurzel[..., None]) + vt.palette(F(vt.fbm, 607, 40, 3, aniso=(1, 5)), ["#120d09", "#1d1610"]) * wurzel[..., None]
    alb = alb + vt.hexcol("#2c2d2a") * 0.3 * (kruste + kegel * 0.6)[..., None]
    netz = (1 - vt.smooth(0.0, 0.004, np.abs(F(vt.fnoise, 608, 90) - 0.5))) * vt.smooth(0.6, 0.8, F(vt.fbm, 609, 3, 3)) * 0.45
    alb = alb + vt.hexcol("#3a3a3c") * netz[..., None]
    nass = vt.smooth(0.6, 0.75, F(vt.fbm, 610, 8, 4))
    rau = np.clip(d["rau"] - 0.45 * nass - 0.3 * kegel, 0.15, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=d["senke"], lauf=nass, ader=d["ader"] * 0.7)


def dorn(v):
    m, F = kontext(v)
    d = hoehlenwand(v)
    d["alb"] = d["alb"] * 0.6
    ranke, rund, dornen = ranken(700, v, m, anzahl=2, breite=30, dornen_abstand=50, dorn_laenge=32)
    dornen = dornen * (1 - ranke)
    h = np.clip(d["hoehe"] * 0.55 * (1 - ranke) + ranke * (0.45 + 0.55 * rund) + 0.5 * dornen, 0, 1)
    rinde = vt.palette(F(vt.fbm, 712, 30, 4, aniso=(1, 4)), ["#0a0907", "#16130e", "#221d15", "#100e0b"]) * (0.5 + 0.7 * rund)[..., None]
    alb = d["alb"] * (1 - ranke[..., None]) + rinde * ranke[..., None]
    dk = np.clip(dornen * 2, 0, 1)
    alb = alb * (1 - dk[..., None]) + vt.hexcol("#2a251c") * dk[..., None]
    # Giftsaft in Spalten und an den Ranken, grün glimmend
    saft = np.clip(d["senke"] * vt.smooth(0.55, 0.7, F(vt.fbm, 713, 4, 4)) + linie(F(vt.fbm, 714, 4, 5), 0.01) * ranke * 0.8, 0, 1) * m
    alb = alb * (1 - 0.5 * saft[..., None]) + vt.hexcol("#1f3a0c") * 0.5 * saft[..., None]
    rau = np.clip(d["rau"] * (1 - 0.6 * saft) - 0.1 * ranke, 0.1, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=d["senke"], lauf=d["lauf"], ader=saft, aderfarbe="#5fd12a")


def fleisch(v):
    m, F = kontext(v)
    wx = F(vt.fbm, 801, 3, 4) - 0.5
    wy = F(vt.fbm, 802, 3, 4) - 0.5
    x, y = vt.grid()
    falten = F(vt.fbm, 803, 3, 5)
    falten = ndimage.map_coordinates(falten, [((y + wy * 0.15) % 1) * vt.N, ((x + wx * 0.15) % 1) * vt.N], order=1, mode="grid-wrap")
    wulst = 1 - np.abs(falten * 2 - 1) ** 0.7
    poren = vt.smooth(0.6, 0.8, F(vt.fbm, 804, 60, 3))
    adern = np.clip(linie(F(vt.fbm, 805, 3, 6), 0.02) + 0.7 * linie(F(vt.fbm, 806, 7, 5), 0.009), 0, 1)
    adern *= vt.smooth(0.35, 0.5, F(vt.fbm, 807, 2, 3))
    h = np.clip(0.6 * wulst + 0.2 * F(vt.fbm, 808, 12, 4) + 0.25 * ndimage.gaussian_filter(adern, S(2), mode="wrap") - 0.08 * poren, 0, 1)
    alb = vt.palette(0.6 * wulst + 0.4 * F(vt.fbm, 809, 20, 4), ["#0a0102", "#160304", "#240608", "#300a0b", "#1a0406"])
    alb = alb * (0.35 + 0.8 * wulst)[..., None]
    alb = alb * (1 - 0.7 * adern[..., None]) + vt.hexcol("#1a0306") * 0.7 * adern[..., None]
    schleim = vt.smooth(0.55, 0.75, F(vt.fbm, 810, 6, 4))
    alb = alb * (1 - 0.3 * (1 - wulst)[..., None])
    knochen = vt.smooth(0.82, 0.9, F(vt.fbm, 811, 5, 5)) * (v % 2 == 0)
    alb = alb * (1 - knochen[..., None]) + vt.palette(F(vt.fnoise, 812, 80), ["#3c3529", "#514a3c"]) * knochen[..., None]
    rau = np.clip(0.6 - 0.35 * schleim + 0.3 * knochen, 0.12, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=1 - wulst, lauf=schleim, ader=adern * m * 0.9, aderfarbe="#ff2a16")


def epoche_holz(v):
    m, F = kontext(v)
    x, y = vt.grid()
    panele = 2
    px = (x * panele) % 1.0
    rahmen = vt.smooth(0.0, 0.06, np.minimum(px, 1 - px)) * vt.smooth(0.0, 0.05, np.minimum(y % 0.5, 0.5 - y % 0.5) * 2)
    faser = F(vt.fbm, 901, 30, 4, aniso=(1.0, 20.0))
    h = np.clip(0.4 + 0.4 * rahmen + 0.15 * faser, 0, 1)
    alb = vt.palette(0.6 * faser + 0.4 * F(vt.fbm, 902, 3, 3), ["#140d07", "#1d140b", "#271a0e", "#180f08"])
    fleck = vt.smooth(0.6, 0.8, F(vt.fbm, 904, 4, 4))
    alb = alb * (1 - 0.5 * fleck[..., None])
    kratzer = linie(F(vt.fbm, 903, 8, 4), 0.006) * 0.6
    alb = alb * (1 - 0.4 * kratzer[..., None])
    rau = np.clip(0.55 + 0.2 * faser, 0, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=1 - rahmen, lauf=np.zeros_like(h), ader=np.zeros_like(h))


def epoche_marmor(v):
    m, F = kontext(v)
    x, y = vt.grid()
    fx, fy = (x * 2) % 1.0, (y * 2) % 1.0
    fuge = vt.smooth(0.0, 0.012, np.minimum(np.minimum(fx, 1 - fx), np.minimum(fy, 1 - fy)))
    ader = linie(F(vt.fbm, 951, 3, 6), 0.03) * 0.7 + linie(F(vt.fbm, 952, 6, 5), 0.01) * 0.5
    base = vt.palette(F(vt.fbm, 953, 4, 4), ["#2c2925", "#35312c", "#272420"])
    alb = base * (1 - 0.5 * np.clip(ader, 0, 1)[..., None]) + vt.hexcol("#4a463e") * 0.5 * np.clip(ader, 0, 1)[..., None]
    alb = alb * fuge[..., None] + vt.hexcol("#2a2620") * (1 - fuge[..., None])
    sprung = linie(F(vt.fbm, 954, 4, 5), 0.008) * vt.smooth(0.5, 0.65, F(vt.fbm, 955, 3, 3))
    alb = alb * (1 - 0.6 * sprung[..., None])
    h = np.clip(0.8 * fuge - 0.2 * sprung, 0, 1)
    rau = np.clip(0.18 + 0.5 * (1 - fuge) + 0.3 * sprung, 0, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=1 - fuge, lauf=np.zeros_like(h), ader=np.zeros_like(h))


def voellerei(v):
    m, F = kontext(v)
    x, y = vt.grid()
    # Schlund: senkrechte, nach innen gezogene Wülste wie Rachenfalten, mit zahnartigen Graten
    w = F(vt.fbm, 1001, 3, 4) - 0.5
    w2 = F(vt.fbm, 1007, 8, 3) - 0.5
    rillen = 0.5 + 0.5 * np.sin((x * 7 + w * 3.0 + w2 * 0.6) * 2 * np.pi)
    rillen = rillen ** 2
    zaehne = vt.smooth(0.7, 0.95, rillen) * vt.smooth(0.55, 0.75, F(vt.fbm, 1002, 14, 4, aniso=(1.0, 0.25)))
    h = np.clip(0.55 * rillen + 0.35 * zaehne + 0.15 * F(vt.fbm, 1003, 20, 4), 0, 1)
    alb = vt.palette(0.7 * rillen + 0.3 * F(vt.fbm, 1004, 10, 4), ["#050505", "#0b0a0a", "#141211", "#1d1a18"])
    alb = alb * (1 - zaehne[..., None]) + vt.palette(F(vt.fnoise, 1005, 60), ["#26231d", "#332f27"]) * zaehne[..., None]
    sog = vt.smooth(0.6, 0.85, F(vt.fbm, 1006, 3, 3))       # Stellen, die Licht schlucken
    alb = alb * (1 - 0.6 * sog[..., None])
    rau = np.clip(0.5 - 0.3 * (1 - rillen), 0.1, 1)
    return dict(alb=alb, hoehe=h, rau=rau, senke=1 - rillen, lauf=sog, ader=np.zeros_like(h))


FLAECHEN = {
    # Name: (Funktion, Zustände)
    "Hoehlenwand": (hoehlenwand, ("Physisch", "Blut")),
    "Bodenplatten": (bodenplatten, ("Physisch", "Blut")),
    "Erdboden": (erdboden, ("Physisch", "Blut")),
    "Decke": (decke, ("Physisch", "Blut")),
    "Dornwand": (dorn, ("Dorn",)),
    "Fleischwand": (fleisch, ("Blut",)),
    "Erinnerung_Holz": (epoche_holz, ("Erinnerung",)),
    "Erinnerung_Marmor": (epoche_marmor, ("Erinnerung",)),
    "Voellerei_Schlund": (voellerei, ("Voellerei",)),
}


def zustand(b, z):
    alb, rau = b["alb"].copy(), b["rau"].copy()
    emis = np.zeros_like(alb)
    if z == "Physisch":
        emis = b["ader"][..., None] * vt.hexcol("#29b6e6") * 0.5
        alb = alb * (1 - 0.4 * b["ader"][..., None])
    elif z == "Blut":
        if "aderfarbe" in b:          # Fleisch: eigene Adern
            emis = b["ader"][..., None] * vt.hexcol(b["aderfarbe"]) * 0.3
        else:
            alb = alb * 0.7
            f = np.clip(b["senke"] * 0.9, 0, 1)
            alb = alb * (1 - 0.75 * f[..., None]) + vt.hexcol("#1e0204") * 0.75 * f[..., None]
            alb = alb * (1 - 0.5 * b["lauf"][..., None]) + vt.hexcol("#2a0306") * 0.5 * b["lauf"][..., None]
            emis = b["ader"][..., None] * vt.hexcol("#c4140c") * 0.5
            rau = rau * 0.5 + 0.05
    elif z == "Dorn":
        emis = b["ader"][..., None] * vt.hexcol(b["aderfarbe"]) * 0.35
    elif z == "Erinnerung":
        # verblichen, sepia, wie eine alte Erinnerung
        lum = alb.mean(-1, keepdims=True)
        alb = alb * 0.45 + lum * vt.hexcol("#c9b08a") * 0.5
        rau = np.clip(rau + 0.1, 0, 1)
    elif z == "Voellerei":
        lum = alb.mean(-1, keepdims=True)
        alb = alb * 0.5 + lum * 0.5          # Farbe wird abgesaugt
    return dict(albedo=np.clip(alb, 0, 1), height=b["hoehe"], rough=np.clip(rau, 0, 1), metal=0.0, emissive=np.clip(emis, 0, 1))


def render_wand(Z, n):
    h = Z["height"]
    gx = np.gradient(h, axis=1) * 28 * n / 1024; gy = np.gradient(h, axis=0) * 28 * n / 1024
    nz = 1 / np.sqrt(gx ** 2 + gy ** 2 + 1); nx = -gx * nz; ny = gy * nz
    H, W = h.shape; yy, xx = np.mgrid[0:H, 0:W]
    img = Z["albedo"] * 0.07
    for fx, fy in ((0.22, 0.45), (0.74, 0.4)):
        lx = fx * W - xx; ly = fy * H - yy; lz = np.full_like(h, 0.35 * H)
        L = np.sqrt(lx ** 2 + ly ** 2 + lz ** 2)
        lam = np.clip((nx * lx - ny * ly + nz * lz) / L, 0, 1)
        # Glanzlicht für nasse Stellen
        hx, hy, hz = lx / L, -ly / L, lz / L + 1
        hl = np.sqrt(hx ** 2 + hy ** 2 + hz ** 2)
        spec = np.clip((nx * hx + ny * hy + nz * hz) / hl, 0, 1) ** 30 * (1 - Z["rough"]) ** 2
        fall = 1 / (1 + (L / (0.45 * H)) ** 2)
        img = img + (Z["albedo"] * lam[..., None] + spec[..., None] * 0.3) * (fall * 4.2)[..., None] * vt.hexcol("#ffb46a")
    img = img + Z["emissive"] * 1.2
    return Image.fromarray(vt.to8(np.clip(img, 0, 1)))


def vergleich(name, B, zustaende, n, pfad):
    import random
    random.seed(7)
    anz = len(B)
    lay = [[random.randrange(anz) for _ in range(5)] for _ in range(2)]
    gleich = [[0] * 5 for _ in range(2)]

    def wand(layout, z):
        rows = []
        for r in layout:
            Zs = [zustand(B[v], z) for v in r]
            rows.append({k: np.concatenate([zz[k] if np.ndim(zz[k]) else np.full((n, n), zz[k]) for zz in Zs], 1)
                         for k in ("albedo", "height", "rough", "emissive")})
        return {k: np.concatenate([r[k] for r in rows], 0) for k in rows[0]}

    bilder = [(render_wand(wand(lay, zustaende[0]), n), f"{name}: gemischt aus {anz} Varianten ({zustaende[0]})"),
              (render_wand(wand(gleich, zustaende[0]), n), "Zum Vergleich: immer dieselbe Kachel")]
    for z in zustaende[1:]:
        bilder.append((render_wand(wand(lay, z), n), f"Gemischt ({z})"))
    W = 1100
    hh = int(bilder[0][0].height * W / bilder[0][0].width)
    out = Image.new("RGB", (W + 40, len(bilder) * (hh + 34) + 20), (14, 12, 16)); dr = ImageDraw.Draw(out)
    for i, (im, t) in enumerate(bilder):
        y = 34 + i * (hh + 34)
        out.paste(im.resize((W, hh), Image.LANCZOS), (20, y)); dr.text((24, y - 22), t, fill=(225, 215, 200))
    out.save(pfad)


if __name__ == "__main__":
    out, name = sys.argv[1], sys.argv[2]
    anz = int(sys.argv[3]) if len(sys.argv) > 3 else 6
    dv.setup(int(sys.argv[4]) if len(sys.argv) > 4 else 1024)
    fn, zustaende = FLAECHEN[name]
    B = []
    for v in range(anz):
        b = fn(v)
        B.append(b)
        for z in zustaende:
            dv.speichern(zustand(b, z), f"{out}/{name}/Variante_{v + 1:02d}/{z}", f"T_{name}_V{v + 1:02d}_{z}")
        print("ok", name, v + 1, flush=True)
    # Vergleichsbild in halber Auflösung (schneller, reicht zum Ansehen)
    klein = [{k: (val[::2, ::2] if isinstance(val, np.ndarray) and val.ndim >= 2 else val) for k, val in b.items()} for b in B]
    vergleich(name, klein, zustaende, vt.N // 2, f"{out}/_Vergleich_{name}.png")
    print("Vergleich fertig", name, flush=True)
