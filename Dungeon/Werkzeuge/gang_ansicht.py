"""Blick durch einen texturierten Dungeon-Gang (einfacher Raytracer zur Vorschau)."""
import sys
import numpy as np
from PIL import Image

T = "/home/claude/Dungeon_Texturen"
HW, WH, RISE = 1.5, 2.6, 0.8
R_V = (HW ** 2 + RISE ** 2) / (2 * RISE); ZC = WH + RISE - R_V
W, H = 1280, 720
RES = 512


def lade(flaeche, var, zustand):
    p = f"{T}/{flaeche}/Variante_{var:02d}/{zustand}/T_{flaeche}_V{var:02d}_{zustand}"
    l = lambda s: np.asarray(Image.open(f"{p}_{s}.png").convert("RGB").resize((RES, RES)), np.float32) / 255
    return l("BaseColor"), l("Normal") * 2 - 1, l("Emissive")


def sample(img, u, v):
    x = ((u % 1) * RES).astype(int) % RES; y = ((1 - v % 1) * RES).astype(int) % RES
    return img[y, x]


def render(wand, boden, decke, zustand, nvar, seed, licht_col, nebel_col, laenge=40.0):
    zw, zb, zd = zustand if isinstance(zustand, tuple) else (zustand,) * 3
    r = np.random.default_rng(seed)
    wv = [lade(wand, v, zw) for v in range(1, nvar + 1)]
    bv = [lade(boden, v, zb) for v in range(1, nvar + 1)]
    dv = [lade(decke, v, zd) for v in range(1, nvar + 1)]
    folge_l = r.integers(0, nvar, 64); folge_r = r.integers(0, nvar, 64); folge_b = r.integers(0, nvar, (64, 2)); folge_d = r.integers(0, nvar, 64)
    cam = np.array([0.0, 0.35, 1.6])
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    f = 0.9 * W
    d = np.stack([np.full_like(xx, f), -(xx - W / 2), -(yy - H / 2)], -1)
    d /= np.linalg.norm(d, axis=-1, keepdims=True)
    big = 1e9
    t_b = np.where(d[..., 2] < 0, -cam[2] / np.minimum(d[..., 2], -1e-6), big)
    t_wl = np.where(d[..., 1] > 0, (HW - cam[1]) / np.maximum(d[..., 1], 1e-6), big)
    t_wr = np.where(d[..., 1] < 0, (-HW - cam[1]) / np.minimum(d[..., 1], -1e-6), big)
    # Gewölbe: (y)^2 + (z-ZC)^2 = R^2
    a = d[..., 1] ** 2 + d[..., 2] ** 2
    b = 2 * (cam[1] * d[..., 1] + (cam[2] - ZC) * d[..., 2])
    c = cam[1] ** 2 + (cam[2] - ZC) ** 2 - R_V ** 2
    t_v = (-b + np.sqrt(np.maximum(b * b - 4 * a * c, 0))) / (2 * a + 1e-9)
    for tw in (t_wl, t_wr):
        z = cam[2] + tw * d[..., 2]
        tw[z > WH] = big
    zv = cam[2] + t_v * d[..., 2]
    t_v = np.where(zv >= WH, t_v, big)
    ts = np.stack([t_b, t_wl, t_wr, t_v], -1)
    welche = ts.argmin(-1); t = ts.min(-1)
    P = cam + d * t[..., None]
    alb = np.zeros((H, W, 3), np.float32); n = np.zeros((H, W, 3), np.float32); emi = np.zeros((H, W, 3), np.float32)
    seg = np.clip((P[..., 0] // 2).astype(int), 0, 63)
    for k in range(4):
        m = welche == k
        if not m.any():
            continue
        x, y, z = P[m, 0], P[m, 1], P[m, 2]
        s = seg[m]
        if k == 0:
            u, v = x / 2, y / 2 + 0.5
            sets = bv; idx = folge_b[s, (y > 0).astype(int)]; basisn = np.array([0, 0, 1.0]); T1, T2 = np.array([1, 0, 0.]), np.array([0, 1, 0.])
        elif k in (1, 2):
            u, v = (x / 2) * (1 if k == 2 else -1), z / 2
            sets = wv; idx = (folge_l if k == 1 else folge_r)[s]
            basisn = np.array([0, -1.0, 0]) if k == 1 else np.array([0, 1.0, 0])
            T1 = np.array([1, 0, 0.]) * (1 if k == 2 else -1); T2 = np.array([0, 0, 1.])
        else:
            ang = np.arctan2(y, z - ZC)
            u, v = x / 2, ang * R_V / 2 + 0.5
            sets = dv; idx = folge_d[s]; basisn = None; T1 = np.array([1, 0, 0.])
        A = np.zeros((len(x), 3)); N_ = np.zeros((len(x), 3)); E = np.zeros((len(x), 3))
        for vi in range(nvar):
            mm = idx == vi
            if mm.any():
                A[mm] = sample(sets[vi][0], u[mm], v[mm]); N_[mm] = sample(sets[vi][1], u[mm], v[mm]); E[mm] = sample(sets[vi][2], u[mm], v[mm])
        if k == 3:
            nb = np.stack([np.zeros_like(y), -y, -(z - ZC)], 1) / R_V
            T2v = np.cross(nb, T1)
            nn = N_[:, :1] * T1 + (-N_[:, 1:2]) * T2v + N_[:, 2:3] * nb
        else:
            nn = N_[:, :1] * T1 + (-N_[:, 1:2]) * T2 + N_[:, 2:3] * basisn
        nn /= np.linalg.norm(nn, axis=1, keepdims=True) + 1e-6
        alb[m] = A; n[m] = nn; emi[m] = E
    # Licht: Fackeln abwechselnd links/rechts alle 6 m, plus etwas Umgebungslicht
    farbe = np.zeros((H, W, 3), np.float32) + alb * 0.03
    for i in range(7):
        lx = 3.0 + i * 6.0; ly = (HW - 0.25) * (1 if i % 2 else -1)
        L = np.array([lx, ly, 2.0]) - P
        dist = np.linalg.norm(L, axis=-1)
        Ln = L / dist[..., None]
        lam = np.clip((n * Ln).sum(-1), 0, 1)
        fall = 1 / (1 + (dist / 2.2) ** 2)
        farbe += alb * (lam * fall * 3.2)[..., None] * licht_col
        # Flammen-Glühen um die Fackel
        proj = cam + d * ((lx - cam[0]) / np.maximum(d[..., 0], 1e-6))[..., None]
        g = np.exp(-((proj[..., 1] - ly) ** 2 + (proj[..., 2] - 2.0) ** 2) / 0.01) * (t > (lx - cam[0]) / np.maximum(d[..., 0], 1e-6))
        farbe += g[..., None] * licht_col * 1.4
    farbe += emi * 1.1
    nebel = 1 - np.exp(-np.clip(t, 0, 60) / 22)
    farbe = farbe * (1 - nebel[..., None]) + nebel_col * nebel[..., None]
    farbe = farbe / (1 + farbe * 0.6)
    return Image.fromarray((np.clip(farbe, 0, 1) ** (1 / 1.1) * 255).astype(np.uint8))


if __name__ == "__main__":
    orange = np.array([1.0, 0.62, 0.32])
    gruen = np.array([0.75, 0.85, 0.5])
    bilder = [
        render("Dungeonwand", "Bodenplatten", "Decke", "Physisch", 6, 1, orange, np.array([0.01, 0.015, 0.02])),
        render("Dungeonwand", "Bodenplatten", "Decke", "Blut", 6, 1, orange, np.array([0.03, 0.0, 0.0])),
        render("Dornwand", "Erdboden", "Decke", ("Dorn", "Physisch", "Physisch"), 6, 2, orange, np.array([0.01, 0.025, 0.0])),
        render("Fleischwand", "Erdboden", "Fleischwand", ("Blut", "Blut", "Blut"), 6, 3, orange, np.array([0.04, 0.0, 0.0])),
        render("Erinnerung_Holz", "Erinnerung_Marmor", "Erinnerung_Holz", "Erinnerung", 6, 4, np.array([1.0, 0.85, 0.65]), np.array([0.12, 0.1, 0.08])),
        render("Voellerei_Schlund", "Erdboden", "Voellerei_Schlund", ("Voellerei", "Physisch", "Voellerei"), 6, 5, np.array([0.7, 0.62, 0.55]), np.array([0.0, 0.0, 0.0])),
    ]
    for i, im in enumerate(bilder):
        if im is not None:
            im.save(f"{sys.argv[1]}_{i}.png")
