"""
Velmora – Dungeon-Baukasten aus Code: Gänge, Raum, Bossarena als GLB.

Alle Teile liegen im 4-m-Raster (Gang 3 m breit, Wände 2,6 m, Gewölbe bis 3,4 m),
damit sie im Editor einrasten. Jedes Teil hat drei Materialplätze:
Wand, Boden, Decke -> dort kommen die Dungeon-Texturen drauf (1 Kachel = 2 m).
Wände sind leicht uneben (bis 6 cm), an den Anschlusskanten aber exakt gerade.

Aufruf: python3 gang_baukasten.py AUSGABE
"""
import os
import sys
import numpy as np
import trimesh
from trimesh.visual import TextureVisuals
from trimesh.visual.material import PBRMaterial

B, HW, WH, RISE = 3.0, 1.5, 2.6, 0.8         # Breite, halbe Breite, Wandhöhe, Gewölbestich
ZELLE = 4.0
KACHEL = 2.0                                  # Meter pro Texturkachel
R_V = (HW ** 2 + RISE ** 2) / (2 * RISE)      # Radius des Gewölbebogens
ZC_V = WH + RISE - R_V
SCHRITT = 0.2


def gewoelbe(t):
    """Deckenhöhe über der Querposition t (-HW..HW)."""
    t = np.clip(t, -HW, HW)
    return ZC_V + np.sqrt(np.maximum(R_V ** 2 - t ** 2, 0))


def rauschen(p, seed=1):
    r = np.random.default_rng(seed)
    out = np.zeros(len(p))
    for k in range(4):
        f = 0.6 * 2 ** k
        a, b, c = r.random(3) * 6.28
        out += np.sin(p[:, 0] * f + a) * np.sin(p[:, 1] * f * 1.3 + b) * np.sin(p[:, 2] * f * 0.9 + c) / 2 ** k
    return out


def gitter(nu, nv):
    """Dreiecke für ein Gitter aus nu x nv Punkten."""
    f = []
    for i in range(nu - 1):
        for j in range(nv - 1):
            a = i * nv + j; b = a + nv
            f += [[a, b, a + 1], [a + 1, b, b + 1]]
    return np.array(f)


def teil(verts, faces, uv, innen, uneben=0.0, kantenfest=None):
    """Mesh bauen, Flächen nach innen ausrichten, optional Unebenheit."""
    verts = np.array(verts, float)
    if uneben > 0:
        m = trimesh.Trimesh(verts, faces, process=False)
        n = m.vertex_normals
        w = np.ones(len(verts)) if kantenfest is None else kantenfest(verts)
        verts = verts + n * (rauschen(verts) * uneben * w)[:, None]
    m = trimesh.Trimesh(verts, faces, process=False)
    # Flächen umdrehen, die vom Inneren wegzeigen
    zentren = m.triangles_center
    ziel = innen(zentren) - zentren
    falsch = (m.face_normals * ziel).sum(1) < 0
    f = faces.copy(); f[falsch] = f[falsch][:, ::-1]
    m = trimesh.Trimesh(verts, f, process=False)
    m.visual = TextureVisuals(uv=np.array(uv, float))
    return m


def wandflaeche(pfad, z0, z1, loch=None, seed=0):
    """Senkrechte Wand entlang eines Pfads (Liste von xy-Punkten), Höhe z0..z1.
    loch(s, z) -> True entfernt die Fläche (Türöffnungen)."""
    pfad = np.array(pfad, float)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pfad, axis=0), axis=1))]
    zs = np.arange(z0, z1 + 1e-6, SCHRITT)
    if zs[-1] < z1 - 1e-6:
        zs = np.r_[zs, z1]
    V, UV = [], []
    for (x, y), s in zip(pfad, seg):
        for z in zs:
            V.append([x, y, z]); UV.append([s / KACHEL, z / KACHEL])
    F = gitter(len(pfad), len(zs))
    if loch is not None:
        V_ = np.array(V); UV_ = np.array(UV)
        keep = []
        for f in F:
            c = (V_[f].mean(0)); cs = UV_[f].mean(0)[0] * KACHEL
            if not loch(cs, c[2]):
                keep.append(f)
        F = np.array(keep)
    return V, F, UV


def kurve_pfad(mitte, radius, a0, a1, n=None):
    n = n or max(8, int(abs(a1 - a0) * radius / SCHRITT))
    a = np.linspace(a0, a1, n)
    return np.stack([mitte[0] + radius * np.cos(a), mitte[1] + radius * np.sin(a)], 1)


def gerade_pfad(p0, p1):
    n = max(2, int(np.linalg.norm(np.subtract(p1, p0)) / SCHRITT) + 1)
    return np.linspace(p0, p1, n)


def decke_sweep(mitte_pfad, quer_dirs):
    """Gewölbedecke entlang eines Mittelpfads."""
    ts = np.linspace(-HW, HW, int(B / SCHRITT) + 1)
    seg = np.r_[0, np.cumsum(np.linalg.norm(np.diff(mitte_pfad, axis=0), axis=1))]
    bogen = np.r_[0, np.cumsum(np.sqrt(np.diff(ts) ** 2 + np.diff(gewoelbe(ts)) ** 2))]
    V, UV = [], []
    for p, q, s in zip(mitte_pfad, quer_dirs, seg):
        for t, b in zip(ts, bogen):
            V.append([p[0] + q[0] * t, p[1] + q[1] * t, gewoelbe(t)]); UV.append([s / KACHEL, b / KACHEL])
    return V, gitter(len(mitte_pfad), len(ts)), UV


def boden_rechteck(x0, x1, y0, y1):
    xs = np.arange(x0, x1 + 1e-6, SCHRITT * 2); ys = np.arange(y0, y1 + 1e-6, SCHRITT * 2)
    V = [[x, y, 0] for x in xs for y in ys]; UV = [[x / KACHEL, y / KACHEL] for x in xs for y in ys]
    return V, gitter(len(xs), len(ys)), UV


def szene(teile, name, out):
    sc = trimesh.Scene()
    farben = {"Wand": [90, 88, 85, 255], "Boden": [70, 66, 60, 255], "Decke": [60, 60, 62, 255]}
    for slot, m in teile:
        m.visual.material = PBRMaterial(name=f"M_{slot}", baseColorFactor=farben[slot], roughnessFactor=0.9)
        sc.add_geometry(m, node_name=f"{name}_{slot}", geom_name=f"{name}_{slot}")
    os.makedirs(out, exist_ok=True)
    sc.export(f"{out}/SM_{name}.glb")
    return sc


def fest_an_enden(achse, a, b, rand=0.4):
    """Unebenheit an Anschlusskanten auf 0 ziehen."""
    def w(v):
        d = np.minimum(np.abs(v[:, achse] - a), np.abs(v[:, achse] - b))
        return np.clip(d / rand, 0, 1)
    return w


# ------------------------------------------------------------------ Teile
def gang_gerade(out):
    T = []
    for sy in (-1, 1):
        V, F, UV = wandflaeche(gerade_pfad((0, sy * HW), (ZELLE, sy * HW)), 0, WH)
        T.append(("Wand", teil(V, F, UV, lambda c: c * [1, 0, 1], 0.06, fest_an_enden(0, 0, ZELLE))))
    V, F, UV = boden_rechteck(0, ZELLE, -HW, HW)
    T.append(("Boden", teil(V, F, UV, lambda c: c + [0, 0, 1])))
    p = gerade_pfad((0, 0), (ZELLE, 0))
    V, F, UV = decke_sweep(p, [(0, 1)] * len(p))
    T.append(("Decke", teil(V, F, UV, lambda c: c * [1, 1, 0] + [0, 0, 1.3], 0.04, fest_an_enden(0, 0, ZELLE))))
    return szene(T, "Gang_Gerade", out)


def gang_kurve(out):
    # Zelle 0..4 x 0..4; Eingang Westkante (0,2), Ausgang Nordkante (2,4); Mittelpunkt (0,4)
    M = (0.0, ZELLE)
    T = []
    for r in (2 - HW, 2 + HW):
        pf = kurve_pfad(M, r, -np.pi / 2, 0)
        V, F, UV = wandflaeche(pf, 0, WH)
        T.append(("Wand", teil(V, F, UV, lambda c: np.c_[M[0] + (c[:, 0] - M[0]) * 2 / np.hypot(c[:, 0] - M[0], c[:, 1] - M[1]),
                                                          M[1] + (c[:, 1] - M[1]) * 2 / np.hypot(c[:, 0] - M[0], c[:, 1] - M[1]), c[:, 2]], 0.06)))
    # Boden als Ring-Sektor
    rs = np.arange(2 - HW, 2 + HW + 1e-6, SCHRITT * 2); a = np.linspace(-np.pi / 2, 0, 24)
    V = [[M[0] + r * np.cos(t), M[1] + r * np.sin(t), 0] for t in a for r in rs]
    UV = [[(M[0] + r * np.cos(t)) / KACHEL, (M[1] + r * np.sin(t)) / KACHEL] for t in a for r in rs]
    T.append(("Boden", teil(V, gitter(len(a), len(rs)), UV, lambda c: c + [0, 0, 1])))
    pf = kurve_pfad(M, 2, -np.pi / 2, 0)
    quer = [((p[0] - M[0]) / 2, (p[1] - M[1]) / 2) for p in pf]
    V, F, UV = decke_sweep(pf, quer)
    T.append(("Decke", teil(V, F, UV, lambda c: c * [1, 1, 0] + [0, 0, 1.3])))
    return szene(T, "Gang_Kurve", out)


def gang_kreuzung(out):
    # Zelle -2..2; Gänge in x und y
    T = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            for pf in (gerade_pfad((sx * 2, sy * HW), (sx * HW, sy * HW)), gerade_pfad((sx * HW, sy * HW), (sx * HW, sy * 2))):
                V, F, UV = wandflaeche(pf, 0, WH)
                T.append(("Wand", teil(V, F, UV, lambda c: c * [0, 0, 1], 0.0)))
    V, F, UV = boden_rechteck(-2, 2, -2, 2)
    T.append(("Boden", teil(V, F, UV, lambda c: c + [0, 0, 1])))
    xs = np.arange(-2, 2 + 1e-6, SCHRITT); ys = xs
    v = lambda t: np.where(np.abs(t) <= HW, gewoelbe(t), WH)
    V = [[x, y, max(v(x), v(y))] for x in xs for y in ys]
    UV = [[x / KACHEL, y / KACHEL] for x in xs for y in ys]
    T.append(("Decke", teil(V, gitter(len(xs), len(ys)), UV, lambda c: c * [1, 1, 0] + [0, 0, 0.5])))
    return szene(T, "Gang_Kreuzung", out)


def gang_sackgasse(out):
    sc_t = []
    for sy in (-1, 1):
        V, F, UV = wandflaeche(gerade_pfad((0, sy * HW), (ZELLE * 0.75, sy * HW)), 0, WH)
        sc_t.append(("Wand", teil(V, F, UV, lambda c: c * [1, 0, 1], 0.06, fest_an_enden(0, 0, 99))))
    # Rückwand mit Gewölbeform, stark uneben (eingestürzt)
    ys = np.arange(-HW, HW + 1e-6, SCHRITT); zs = np.arange(0, WH + RISE + 1e-6, SCHRITT)
    V, UV = [], []
    for y in ys:
        for z in zs:
            V.append([ZELLE * 0.75, y, min(z, gewoelbe(y))]); UV.append([y / KACHEL, z / KACHEL])
    sc_t.append(("Wand", teil(V, gitter(len(ys), len(zs)), UV, lambda c: c * [0, 1, 1], 0.15)))
    V, F, UV = boden_rechteck(0, ZELLE * 0.75, -HW, HW)
    sc_t.append(("Boden", teil(V, F, UV, lambda c: c + [0, 0, 1])))
    p = gerade_pfad((0, 0), (ZELLE * 0.75, 0))
    V, F, UV = decke_sweep(p, [(0, 1)] * len(p))
    sc_t.append(("Decke", teil(V, F, UV, lambda c: c * [1, 1, 0] + [0, 0, 1.3], 0.04, fest_an_enden(0, 0, 99))))
    return szene(sc_t, "Gang_Sackgasse", out)


def tuerloch(mitte_s):
    """Öffnung in Gangform (3 m breit, Gewölbe) um Position mitte_s entlang der Wand."""
    return lambda s, z: abs(s - mitte_s) < HW and z < gewoelbe(s - mitte_s)


def raum(out):
    # 8 x 8 m, 4,5 m hoch, Durchgänge in der Mitte jeder Seite
    G, H = 8.0, 4.5
    T = []
    ecken = [(0, 0), (G, 0), (G, G), (0, G), (0, 0)]
    for i in range(4):
        V, F, UV = wandflaeche(gerade_pfad(ecken[i], ecken[i + 1]), 0, H, loch=tuerloch(G / 2))
        T.append(("Wand", teil(V, F, UV, lambda c: c * [0, 0, 1] + [G / 2, G / 2, 0], 0.07)))
    V, F, UV = boden_rechteck(0, G, 0, G)
    T.append(("Boden", teil(V, F, UV, lambda c: c + [0, 0, 1])))
    xs = np.arange(0, G + 1e-6, SCHRITT * 2)
    V = [[x, y, H + 0.6 * np.sin(np.pi * x / G) * np.sin(np.pi * y / G)] for x in xs for y in xs]
    UV = [[x / KACHEL, y / KACHEL] for x in xs for y in xs]
    T.append(("Decke", teil(V, gitter(len(xs), len(xs)), UV, lambda c: c * [1, 1, 0] - [0, 0, 1], 0.05)))
    return szene(T, "Raum_8x8", out)


def bossarena(out):
    # Rund, Radius 12 m, Wand 6 m, Kuppel bis 11 m mit Öffnung (Blutmond-Lichtstrahl), 2 Eingänge
    R, H, KUP = 12.0, 6.0, 5.0
    T = []
    umfang = 2 * np.pi * R
    a = np.linspace(0, 2 * np.pi, int(umfang / SCHRITT) + 1)
    pf = np.stack([R * np.cos(a), R * np.sin(a)], 1)
    loch = lambda s, z: (abs(s - 0) < HW or abs(s - umfang) < HW or abs(s - umfang / 2) < HW) and z < gewoelbe(min(abs(s), abs(s - umfang), abs(s - umfang / 2)))
    V, F, UV = wandflaeche(pf, 0, H, loch=loch)
    T.append(("Wand", teil(V, F, UV, lambda c: c * [0, 0, 1], 0.1)))
    rs = np.arange(0, R + 1e-6, 0.5); aa = np.linspace(0, 2 * np.pi, 96)
    V = [[r * np.cos(t), r * np.sin(t), 0] for t in aa for r in rs]
    UV = [[r * np.cos(t) / KACHEL, r * np.sin(t) / KACHEL] for t in aa for r in rs]
    T.append(("Boden", teil(V, gitter(len(aa), len(rs)), UV, lambda c: c + [0, 0, 1])))
    # Kuppel mit Öffnung oben (Radius 1,5 m)
    phis = np.linspace(0, np.arcsin(1.0) - 0.13, 30)
    V, UV = [], []
    for t in aa:
        for k, ph in enumerate(phis):
            r = R * np.cos(ph); z = H + KUP * np.sin(ph) / np.sin(phis[-1]) * (1 - 0.0)
            V.append([r * np.cos(t), r * np.sin(t), z]); UV.append([t * R / KACHEL, k * 0.6 / KACHEL])
    T.append(("Decke", teil(V, gitter(len(aa), len(phis)), UV, lambda c: c * [0, 0, 1], 0.12)))
    return szene(T, "Bossarena", out)


if __name__ == "__main__":
    out = sys.argv[1]
    for fn in (gang_gerade, gang_kurve, gang_kreuzung, gang_sackgasse, raum, bossarena):
        sc = fn(out)
        print("ok", fn.__name__, round(sum(len(g.faces) for g in sc.geometry.values())), "Dreiecke", flush=True)
