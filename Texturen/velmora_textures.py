"""
Velmora – prozedurale, nahtlose PBR-Texturen für Unreal Engine.

Jedes Material entsteht als Höhenkarte + Grundfarbe + Rauheit und wird dann in
vier Zuständen ausgegeben: intakt, verfallen, blutmond, erstarrt.

Ausgabe je Material/Zustand (Unreal-Konventionen):
  *_BaseColor.png   sRGB
  *_Normal.png      DirectX (Unreal), linear
  *_ORM.png         R=Ambient Occlusion, G=Roughness, B=Metallic, linear
  *_Height.png      16 bit, für Displacement / Nanite-Tessellation
  *_Emissive.png    nur Blutmond (glühende Adern)

Aufruf:  python3 velmora_textures.py OUTDIR [GROESSE]
"""
import os
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

N = 1024
RNG_BASE = 7


# ---------------------------------------------------------------- Grundlagen
def rng(seed):
    return np.random.default_rng(RNG_BASE * 1000 + seed)


def grid():
    y, x = np.mgrid[0:N, 0:N].astype(np.float32) / N
    return x, y


def fnoise(seed, freq, aniso=(1.0, 1.0)):
    """Periodische (nahtlose) Rauschkarte über FFT-Filter. freq = Strukturen pro Kachel."""
    r = rng(seed)
    w = r.standard_normal((N, N)).astype(np.float32)
    F = np.fft.fft2(w)
    fy = np.fft.fftfreq(N)[:, None] * N
    fx = np.fft.fftfreq(N)[None, :] * N
    d2 = (fx * aniso[0]) ** 2 + (fy * aniso[1]) ** 2
    F *= np.exp(-d2 / (2.0 * freq ** 2))
    out = np.real(np.fft.ifft2(F)).astype(np.float32)
    out -= out.min()
    out /= out.max() + 1e-8
    return out


def fbm(seed, base, octaves=5, gain=0.5, aniso=(1.0, 1.0)):
    out = np.zeros((N, N), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        out += amp * fnoise(seed + o * 17, base * 2 ** o, aniso)
        tot += amp
        amp *= gain
    return out / tot


def norm(a):
    a = a - a.min()
    return a / (a.max() + 1e-8)


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0, 1)
    return t * t * (3 - 2 * t)


def voronoi(seed, count, jitter=1.0, points=None):
    """Nahtloses Voronoi auf dem Torus. Liefert F1, F2, Zell-ID."""
    x, y = grid()
    r = rng(seed)
    if points is None:
        points = r.random((count, 2)).astype(np.float32)
    f1 = np.full((N, N), 9.0, np.float32)
    f2 = np.full((N, N), 9.0, np.float32)
    cid = np.zeros((N, N), np.int32)
    for i, (px, py) in enumerate(points):
        dx = np.abs(x - px)
        dx = np.minimum(dx, 1 - dx)
        dy = np.abs(y - py)
        dy = np.minimum(dy, 1 - dy)
        d = np.sqrt(dx * dx + dy * dy)
        closer = d < f1
        f2 = np.where(closer, f1, np.minimum(f2, d))
        cid = np.where(closer, i, cid)
        f1 = np.where(closer, d, f1)
    return f1, f2, cid


def cell_rand(cid, seed, n):
    return rng(seed).random(n).astype(np.float32)[cid]


def hexcol(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def palette(t, cols):
    """Mischt eine Liste Farben entlang t (0..1)."""
    cols = [hexcol(c) for c in cols]
    t = np.clip(t, 0, 1) * (len(cols) - 1)
    i = np.minimum(t.astype(int), len(cols) - 2)
    f = (t - i)[..., None]
    a = np.stack(cols)[i]
    b = np.stack(cols)[i + 1]
    return a * (1 - f) + b * f


def bricks(rows, cols, mortar, offset=0.5, jitter_seed=None):
    """Mauerwerk-Raster. Liefert Kantenabstand (0 = Fuge), Ziegel-ID, lokale UV."""
    x, y = grid()
    row = np.floor(y * rows).astype(int)
    xs = x * cols + (row % 2) * offset
    col = np.floor(xs).astype(int) % cols
    u = xs - np.floor(xs)
    v = y * rows - row
    # Abstand zur Kante in Pixeln
    du = np.minimum(u, 1 - u) * (N / cols)
    dv = np.minimum(v, 1 - v) * (N / rows)
    edge = np.minimum(du, dv)
    bid = row * cols + col
    return edge, bid, u, v


# ---------------------------------------------------------------- Materialien
# Jede Funktion liefert dict(albedo, height, rough, metal, cavity, mat_seed)

def m_putz(s):
    h = 0.55 * fbm(s, 3, 6) + 0.35 * fbm(s + 5, 40, 3) + 0.1 * fnoise(s + 9, 200)
    t = 0.6 * fbm(s + 2, 2, 4) + 0.4 * h
    alb = palette(t, ["#bdb29c", "#d2c8b2", "#e0d7c2", "#cbbfa5"])
    return dict(albedo=alb, height=norm(h), rough=0.85 + 0.1 * h, metal=0.0,
                cavity=1 - norm(h))


def m_holzbretter(s, cols_=("#3a2818", "#4f3621", "#5e4128", "#2f2013"), planks=6):
    x, y = grid()
    xi = np.floor(x * planks).astype(int)
    u = x * planks - xi
    grain = fbm(s, 30, 4, aniso=(1.0, 20.0))
    rings = 0.5 + 0.5 * np.sin((u * 3 + grain * 4 + rng(s).random(planks)[xi] * 9) * np.pi)
    # Querfugen pro Brett versetzt
    off = rng(s + 1).random(planks)[xi]
    yy = (y * 2 + off) % 1.0
    joint = smooth(0, 3, np.minimum(yy, 1 - yy) * N / 2)
    gap = smooth(0, 4, np.minimum(u, 1 - u) * N / planks) * joint
    tint = rng(s + 2).random(planks)[xi] * 0.35
    t = np.clip(0.25 + 0.45 * rings * (0.5 + grain) + tint, 0, 1)
    alb = palette(t, list(cols_))
    h = gap * (0.7 + 0.2 * rings + 0.1 * fnoise(s + 3, 150))
    return dict(albedo=alb, height=norm(h), rough=0.7 + 0.2 * (1 - rings), metal=0.0,
                cavity=1 - gap)


def m_pflaster(s, cols_=("#5d5a55", "#77726a", "#8d877c", "#6a645a"), count=90):
    f1, f2, cid = voronoi(s, count)
    edge = (f2 - f1) * N
    dome = smooth(0, 14, edge)
    stone = cell_rand(cid, s, count)
    h = dome * (0.8 + 0.2 * fbm(s + 1, 20, 3)) - (f1 * 1.2)
    t = 0.5 * stone + 0.5 * fbm(s + 2, 30, 4)
    alb = palette(t, list(cols_))
    gap = 1 - dome
    alb = alb * (1 - 0.6 * gap[..., None]) + hexcol("#3b3326") * 0.6 * gap[..., None]
    return dict(albedo=alb, height=norm(h), rough=0.6 + 0.35 * gap, metal=0.0, cavity=gap)


def m_schiefer(s):
    rows, cols = 10, 6
    edge, bid, u, v = bricks(rows, cols, 0, 0.5)
    # Schindeln überlappen: Höhe steigt pro Reihe von oben nach unten
    lap = v
    split = smooth(0, 3, edge * 2)
    tint = rng(s).random(rows * cols * 2)[bid % (rows * cols * 2)]
    n = fbm(s + 1, 12, 4, aniso=(1, 0.5))
    h = (0.3 + 0.7 * lap) * split + 0.08 * n
    t = 0.55 * tint + 0.45 * n
    alb = palette(t, ["#3a3f46", "#4b5159", "#5b6068", "#454b54"])
    return dict(albedo=alb, height=norm(h), rough=0.55 + 0.3 * n, metal=0.0,
                cavity=1 - split * lap)


def m_stroh(s, cols_=("#6b5631", "#8f7646", "#a78c58", "#7a6438"), stretch=0.04):
    n1 = fbm(s, 70, 4, aniso=(1.0, 1.0 / stretch))
    n2 = fbm(s + 3, 3, 3)
    # Bündel-Lagen
    x, y = grid()
    layer = (y * 8 + n2 * 0.6) % 1.0
    h = 0.6 * n1 + 0.4 * layer
    alb = palette(0.7 * n1 + 0.3 * n2, list(cols_))
    alb *= (0.65 + 0.35 * layer)[..., None]
    return dict(albedo=alb, height=norm(h), rough=0.9 + 0.05 * n1, metal=0.0,
                cavity=1 - layer)


def m_granitquader(s, cols_=("#3d3e40", "#4c4d4f", "#5a5a5a", "#44464a"), rows=4, cols=3):
    edge, bid, u, v = bricks(rows, cols, 0, 0.5)
    bevel = smooth(2, 18, edge)
    speck = fnoise(s, 250)
    n = fbm(s + 1, 8, 5)
    tint = rng(s).random(rows * cols + cols)[bid % (rows * cols + cols)]
    h = bevel * (0.85 + 0.15 * n)
    t = 0.35 * tint + 0.35 * n + 0.3 * speck
    alb = palette(t, list(cols_))
    alb = alb * (0.4 + 0.6 * bevel)[..., None]
    return dict(albedo=alb, height=norm(h), rough=0.6 + 0.25 * (1 - bevel), metal=0.0,
                cavity=1 - bevel)


def m_basalt_hex(s):
    # Sechseck-Gitter als Voronoi-Punkte (nahtlos: 8 Spalten x 10 Reihen)
    pts = []
    cols, rows = 8, 10
    for r in range(rows):
        for c in range(cols):
            pts.append(((c + 0.5 * (r % 2)) / cols, (r + 0.5) / rows))
    pts = np.array(pts, np.float32) % 1.0
    pts += (rng(s).random(pts.shape).astype(np.float32) - 0.5) * 0.012
    f1, f2, cid = voronoi(s, len(pts), points=pts % 1.0)
    edge = (f2 - f1) * N
    top = smooth(1, 8, edge)
    colh = cell_rand(cid, s + 1, len(pts))
    n = fbm(s + 2, 16, 4)
    h = top * (0.75 + 0.25 * colh) + 0.05 * n
    alb = palette(0.5 * colh + 0.5 * n, ["#1f2022", "#2b2c2e", "#38393b", "#26282b"])
    alb *= (0.35 + 0.65 * top)[..., None]
    return dict(albedo=alb, height=norm(h), rough=0.5 + 0.3 * n, metal=0.0, cavity=1 - top)


def m_rinde(s, cols_=("#2e2418", "#4a3a26", "#5f4c33", "#3b2f20")):
    ridges = fbm(s, 30, 4, aniso=(1.0, 8.0))
    cracks = np.abs(fbm(s + 3, 35, 4, aniso=(1.0, 7.0)) - 0.5) * 2
    h = 0.6 * ridges + 0.4 * smooth(0.05, 0.4, cracks)
    alb = palette(0.6 * ridges + 0.4 * fbm(s + 5, 10, 3), list(cols_))
    alb *= (0.45 + 0.55 * smooth(0.0, 0.35, cracks))[..., None]
    return dict(albedo=alb, height=norm(h), rough=0.85, metal=0.0,
                cavity=1 - smooth(0.0, 0.35, cracks))


def m_lebendholz(s):
    # Elfen: gewachsenes, fließendes Holz mit eingewachsenen Ranken
    d = m_rinde(s, ("#5c4a33", "#7a6446", "#94805f", "#6b583e"))
    vine = np.abs(fbm(s + 11, 3, 4) - 0.5)
    vine_m = 1 - smooth(0.0, 0.03, vine)
    leaf = palette(fbm(s + 12, 30, 3), ["#2f4a22", "#4a6b30", "#5d7f3a"])
    d["albedo"] = d["albedo"] * (1 - vine_m[..., None]) + leaf * vine_m[..., None]
    d["height"] = norm(d["height"] * 0.8 + vine_m * 0.5)
    d["rough"] = d["rough"] * (1 - vine_m) + 0.55 * vine_m
    return d


def m_mondstein(s):
    # Elfen: helle, unregelmäßige Steinplatten mit Moosfugen
    f1, f2, cid = voronoi(s, 45)
    edge = (f2 - f1) * N
    slab = smooth(1, 10, edge)
    n = fbm(s + 1, 10, 5)
    t = 0.4 * cell_rand(cid, s, 45) + 0.6 * n
    alb = palette(t, ["#a9aba3", "#c3c5bc", "#d6d8cf", "#b6b8ae"])
    moss = palette(fbm(s + 2, 40, 3), ["#3d5a2a", "#56783a", "#6b8f45"])
    alb = alb * slab[..., None] + moss * (1 - slab[..., None])
    h = slab * (0.85 + 0.15 * n)
    return dict(albedo=alb, height=norm(h), rough=0.65 + 0.25 * (1 - slab), metal=0.0,
                cavity=1 - slab)


def m_obsidian(s):
    # Dunkelelfen: schwarze polierte Blöcke mit violetten Kristalladern
    d = m_granitquader(s, ("#0d0b10", "#16131b", "#1d1924", "#120f16"), rows=3, cols=2)
    vein = np.abs(fbm(s + 7, 4, 5) - 0.5)
    v = 1 - smooth(0.0, 0.015, vein)
    d["albedo"] = d["albedo"] * (1 - v[..., None]) + hexcol("#7a3fb8") * v[..., None]
    d["rough"] = np.clip(d["rough"] * 0.35, 0.08, 1) * (1 - v) + 0.2 * v
    d["emissive_base"] = v[..., None] * hexcol("#9a5cff") * 0.6
    return d


def m_lehm_flechtwerk(s):
    # Tiermenschen: Lehm über geflochtenen Ruten, teils sichtbar
    x, y = grid()
    k = 12
    wx = np.sin((x * k) * 2 * np.pi) * 0.5 + 0.5
    weave = np.where((np.floor(y * k * 2) % 2) == 0, wx, 1 - wx)
    rods = 0.5 + 0.5 * np.sin(y * k * 2 * 2 * np.pi)
    wicker = weave * rods
    clay = fbm(s, 4, 6)
    cover = smooth(0.30, 0.46, fbm(s + 3, 3, 4))
    h = cover * (0.6 + 0.4 * clay) + (1 - cover) * (0.3 * wicker)
    alb_clay = palette(0.6 * clay + 0.4 * fbm(s + 4, 20, 3), ["#7a5a3c", "#8f6c49", "#a07c55", "#6e4f33"])
    alb_wood = palette(wicker, ["#2c2014", "#5a4126", "#6f5232"])
    alb = alb_clay * cover[..., None] + alb_wood * (1 - cover[..., None])
    return dict(albedo=alb, height=norm(h), rough=0.92, metal=0.0, cavity=1 - h)


def m_schilf(s):
    # Froschmenschen / Sumpf: Schilfbündel, grünlich-feucht
    return m_stroh(s, ("#3e4426", "#59603a", "#71784a", "#4b5230"), stretch=0.03)


def m_dorneneisen(s):
    # Dämonen: geschwärzte Eisenplatten mit Nieten und Rost
    rows, cols = 3, 3
    edge, bid, u, v = bricks(rows, cols, 0, 0.0)
    plate = smooth(1, 6, edge)
    # Nieten nahe den Ecken
    ru = (u * 8) % 1.0 - 0.5
    rv = (v * 8) % 1.0 - 0.5
    near_edge = (np.minimum(u, 1 - u) < 0.07) | (np.minimum(v, 1 - v) < 0.07)
    rivet = np.clip(1 - np.sqrt(ru ** 2 + rv ** 2) * 5, 0, 1) * near_edge * plate
    n = fbm(s, 10, 5)
    rust = smooth(0.55, 0.75, fbm(s + 4, 6, 5) + 0.3 * (1 - plate))
    iron = palette(n, ["#17171a", "#232327", "#2e2e33"])
    rustc = palette(fbm(s + 5, 40, 3), ["#4a2412", "#6b3418", "#80421d"])
    alb = iron * (1 - rust[..., None]) + rustc * rust[..., None]
    h = plate * 0.6 + rivet * 0.4 + 0.04 * n
    metal = np.clip(0.95 * (1 - rust), 0, 1)
    return dict(albedo=alb, height=norm(h), rough=0.35 + 0.55 * rust, metal=metal,
                cavity=1 - plate)


def m_lehmziegel(s):
    # Rotsand / Oasenbund: luftgetrocknete Lehmziegel, rotorange
    edge, bid, u, v = bricks(7, 4, 0, 0.5)
    brick = smooth(2, 9, edge + 4 * fbm(s, 30, 3))
    n = fbm(s + 1, 8, 5)
    tint = rng(s).random(7 * 4 + 4)[bid % (7 * 4 + 4)]
    alb = palette(0.4 * tint + 0.6 * n, ["#8a4a2c", "#a85d38", "#bd7247", "#9a5233"])
    mortar = palette(n, ["#b08a63", "#c39d75"])
    alb = alb * brick[..., None] + mortar * (1 - brick[..., None])
    h = brick * (0.8 + 0.2 * n)
    return dict(albedo=alb, height=norm(h), rough=0.9, metal=0.0, cavity=1 - brick)


def m_marmor(s):
    # Veyrath / Aurelsfeste: polierte Marmorplatten mit goldenen Fugen
    edge, bid, u, v = bricks(4, 4, 0, 0.0)
    tile = smooth(1, 4, edge)
    vein = np.abs(np.sin((fbm(s, 3, 6) * 8 + grid()[0] * 2) * np.pi))
    v_m = 1 - smooth(0.0, 0.12, vein)
    base = palette(fbm(s + 1, 5, 4), ["#e9e4da", "#f2eee6", "#ddd6c9"])
    alb = base * (1 - 0.55 * v_m[..., None]) + hexcol("#8c8478") * 0.55 * v_m[..., None]
    gold = hexcol("#b8902f")
    alb = alb * tile[..., None] + gold * (1 - tile[..., None])
    h = tile * 0.9 + 0.02 * fnoise(s + 3, 100)
    metal = (1 - tile) * 1.0
    return dict(albedo=alb, height=norm(h), rough=0.15 + 0.2 * (1 - tile), metal=metal,
                cavity=1 - tile)


MATERIALS = {
    # Menschen (Grundstil Velmora/Ascheron)
    "M_Menschen_Kalkputz": (m_putz, 11),
    "M_Menschen_Fachwerkholz": (m_holzbretter, 12),
    "M_Menschen_Kopfsteinpflaster": (m_pflaster, 13),
    "M_Menschen_Schieferdach": (m_schiefer, 14),
    "M_Menschen_Strohdach": (m_stroh, 15),
    # Menschen – regionale Varianten
    "M_Veyrath_Marmor": (m_marmor, 16),
    "M_Rotsand_Lehmziegel": (m_lehmziegel, 17),
    # Zwerge
    "M_Zwerge_Granitquader": (m_granitquader, 21),
    "M_Zwerge_Basaltsechseck": (m_basalt_hex, 22),
    # Elfen
    "M_Elfen_Lebendholz": (m_lebendholz, 31),
    "M_Elfen_Mondstein": (m_mondstein, 32),
    # Dunkelelfen
    "M_Dunkelelfen_Obsidian": (m_obsidian, 41),
    # Tiermenschen
    "M_Tiermenschen_Lehmflechtwerk": (m_lehm_flechtwerk, 51),
    "M_Froschmenschen_Schilf": (m_schilf, 52),
    # Dämonen (Eisernes Dornenreich)
    "M_Daemonen_Dorneneisen": (m_dorneneisen, 61),
}


# ---------------------------------------------------------------- Zustände
def ao_from_height(h):
    blur = ndimage.gaussian_filter(h, 6, mode="wrap")
    ao = 1 - np.clip((blur - h) * 3.0, 0, 1)
    blur2 = ndimage.gaussian_filter(h, 24, mode="wrap")
    ao *= 1 - np.clip((blur2 - h) * 1.5, 0, 0.5)
    return np.clip(ao, 0, 1)


def crack_mask(seed, density=25, width=1.6):
    f1, f2, _ = voronoi(seed, density)
    edge = (f2 - f1) * N
    wobble = fbm(seed + 1, 8, 3)
    cracks = 1 - smooth(0, width, edge + (wobble - 0.5) * 4)
    keep = smooth(0.45, 0.6, fbm(seed + 2, 3, 3))  # Risse nur in Teilen der Fläche
    return cracks * keep


def state_intakt(d, s):
    return d


def state_verfallen(d, s):
    d = dict(d)
    alb, h, cav = d["albedo"].copy(), d["height"].copy(), d["cavity"]
    cracks = crack_mask(s + 100)
    # ausgebrochene Stellen
    chips = smooth(0.62, 0.68, fbm(s + 101, 6, 5))
    h = h * (1 - 0.35 * chips) - 0.45 * cracks
    # Schmutz in Vertiefungen, Wasserläufe von oben
    x, y = grid()
    streak = fbm(s + 102, 40, 4, aniso=(1.0, 20.0))
    dirt = np.clip(0.6 * cav + 0.5 * smooth(0.5, 0.8, streak) + 0.6 * cracks, 0, 1)
    dirt_c = palette(fbm(s + 103, 20, 3), ["#2a241b", "#3b3326", "#4a4032"])
    alb = alb * (1 - 0.65 * dirt[..., None]) + dirt_c * 0.65 * dirt[..., None]
    # Moos/Flechten in Fugen
    moss = smooth(0.68, 0.82, fbm(s + 104, 5, 5) + 0.3 * cav) * (1 - chips * 0.5)
    moss_c = palette(fbm(s + 105, 50, 3), ["#2f4120", "#46592b", "#5a6e34"])
    alb = alb * (1 - moss[..., None]) + moss_c * moss[..., None]
    # Ausbleichen
    gray = alb.mean(-1, keepdims=True)
    alb = alb * 0.75 + gray * 0.25
    d.update(albedo=alb, height=norm(h + 0.1 * moss),
             rough=np.clip(d["rough"] * 0.8 + 0.25 * dirt + 0.1, 0, 1),
             metal=d["metal"] * 0.4 if np.ndim(d["metal"]) else d["metal"] * 0.4,
             cavity=np.clip(cav + cracks, 0, 1))
    return d


def state_blutmond(d, s):
    d = dict(d)
    alb, h, cav = d["albedo"].copy(), d["height"].copy(), d["cavity"]
    # Verdunkeln + roter Schimmer
    lum = alb.mean(-1, keepdims=True)
    blood = hexcol("#4a0a0e")
    alb = alb * 0.12 + (lum ** 1.6) * blood * 1.3 + blood * 0.08
    # pulsierende Adern, die sich durch Fugen und Risse ziehen
    vein = np.abs(fbm(s + 200, 3, 6) - 0.5)
    veins = 1 - smooth(0.0, 0.02, vein)
    veins = np.clip(veins + 0.8 * smooth(0.6, 0.9, cav) * (1 - smooth(0.0, 0.05, vein)), 0, 1)
    alb = alb * (1 - veins[..., None]) + hexcol("#6b0f12") * veins[..., None]
    # Krusten / geronnene Flecken
    crust = smooth(0.6, 0.72, fbm(s + 201, 7, 5))
    alb = alb * (1 - 0.7 * crust[..., None]) + hexcol("#1c0406") * 0.7 * crust[..., None]
    emis = veins[..., None] * hexcol("#ff2a1a") * (0.6 + 0.4 * fbm(s + 202, 4, 3))[..., None]
    if "emissive_base" in d:
        emis = np.clip(emis + d["emissive_base"] * hexcol("#ff3050"), 0, 1)
    d.update(albedo=alb, height=norm(h - 0.1 * veins + 0.08 * crust),
             rough=np.clip(d["rough"] * 0.55 + 0.05 * (1 - crust), 0.05, 1),  # nass glänzend
             emissive=emis)
    return d


def state_erstarrt(d, s):
    # Erstarrte Lande: Zeit steht still – entsättigt, aschgrau, staubbedeckt, kein Verfall
    d = dict(d)
    alb = d["albedo"].copy()
    lum = alb.mean(-1, keepdims=True)
    ash = hexcol("#8d8f93")
    alb = lum * 0.55 + ash * 0.35 + alb * 0.10
    dust = smooth(0.4, 0.75, fbm(s + 300, 6, 5) + 0.3 * (1 - d["cavity"]))
    alb = alb * (1 - 0.35 * dust[..., None]) + hexcol("#b4b6b8") * 0.35 * dust[..., None]
    # feine, eingefrorene Haarrisse wie Glas
    f1, f2, _ = voronoi(s + 301, 60)
    glass = 1 - smooth(0, 0.8, (f2 - f1) * N)
    alb = alb * (1 - 0.25 * glass[..., None]) + hexcol("#d8dce2") * 0.25 * glass[..., None]
    d.update(albedo=alb, rough=np.clip(0.75 + 0.2 * dust, 0, 1),
             metal=d["metal"] * 0.2 if np.ndim(d["metal"]) else d["metal"] * 0.2,
             height=norm(d["height"] + 0.04 * dust))
    return d


STATES = {
    "Intakt": state_intakt,
    "Verfallen": state_verfallen,
    "Blutmond": state_blutmond,
    "Erstarrt": state_erstarrt,
}


# ---------------------------------------------------------------- Ausgabe
def to8(a):
    return (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)


def normal_dx(h, strength=6.0):
    gx = ndimage.sobel(h, axis=1, mode="wrap") * strength
    gy = ndimage.sobel(h, axis=0, mode="wrap") * strength
    nz = np.ones_like(h)
    l = np.sqrt(gx ** 2 + gy ** 2 + nz ** 2)
    nx, ny, nz = -gx / l, -gy / l, nz / l
    # DirectX-Konvention (Unreal): Grün zeigt nach unten -> ny invertiert gegenüber OpenGL
    return np.stack([nx * 0.5 + 0.5, -ny * 0.5 + 0.5, nz * 0.5 + 0.5], -1)


def save_set(d, outdir, name):
    os.makedirs(outdir, exist_ok=True)
    alb = np.clip(d["albedo"], 0, 1)
    h = np.clip(d["height"], 0, 1)
    rough = np.broadcast_to(np.clip(d["rough"], 0, 1), (N, N))
    metal = np.broadcast_to(np.clip(d["metal"], 0, 1), (N, N))
    ao = ao_from_height(h)
    Image.fromarray(to8(alb)).save(f"{outdir}/{name}_BaseColor.png", optimize=True)
    Image.fromarray(to8(normal_dx(h))).save(f"{outdir}/{name}_Normal.png", optimize=True)
    Image.fromarray(to8(np.stack([ao, rough, metal], -1))).save(f"{outdir}/{name}_ORM.png", optimize=True)
    Image.fromarray((h * 65535).astype(np.uint16)).save(f"{outdir}/{name}_Height.png")
    if "emissive" in d:
        Image.fromarray(to8(d["emissive"])).save(f"{outdir}/{name}_Emissive.png", optimize=True)
    return alb, h, ao


def shaded_preview(alb, h, ao):
    """Kleine beleuchtete Vorschau (Licht von oben links), 2x2 gekachelt zum Nahtcheck."""
    n = normal_dx(h)
    nx, ny, nz = n[..., 0] * 2 - 1, -(n[..., 1] * 2 - 1), n[..., 2] * 2 - 1
    L = np.array([-0.5, 0.5, 0.7]); L /= np.linalg.norm(L)
    lam = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
    img = alb * (0.35 + 0.75 * lam)[..., None] * (0.6 + 0.4 * ao)[..., None]
    img = np.clip(img, 0, 1)
    tiled = np.tile(img, (2, 2, 1))
    return Image.fromarray(to8(tiled)).resize((256, 256), Image.LANCZOS)


def main():
    global N
    out = sys.argv[1] if len(sys.argv) > 1 else "out"
    if len(sys.argv) > 2:
        N = int(sys.argv[2])
    only = sys.argv[3].split(",") if len(sys.argv) > 3 else None
    previews = {}
    for mname, (fn, seed) in MATERIALS.items():
        if only and mname not in only:
            continue
        base = fn(seed)
        for sname, sfn in STATES.items():
            d = sfn(base, seed)
            name = f"T_{mname[2:]}_{sname}"
            alb, h, ao = save_set(d, f"{out}/{mname[2:]}/{sname}", name)
            previews[(mname, sname)] = shaded_preview(alb, h, ao)
            print("ok", name, flush=True)
    # Übersichtsbogen
    mats = [m for m in MATERIALS if not only or m in only]
    sts = list(STATES)
    cell, pad, lab = 256, 8, 200
    W = lab + len(sts) * (cell + pad)
    H = 40 + len(mats) * (cell + pad)
    sheet = Image.new("RGB", (W, H), (24, 22, 20))
    from PIL import ImageDraw
    dr = ImageDraw.Draw(sheet)
    for j, s in enumerate(sts):
        dr.text((lab + j * (cell + pad) + 10, 12), s, fill=(230, 220, 200))
    for i, m in enumerate(mats):
        y = 40 + i * (cell + pad)
        dr.text((10, y + cell // 2 - 6), m[2:].replace("_", " "), fill=(230, 220, 200))
        for j, s in enumerate(sts):
            sheet.paste(previews[(m, s)], (lab + j * (cell + pad), y))
    sheet.save(f"{out}/_Uebersicht.png", optimize=True)


if __name__ == "__main__":
    main()
