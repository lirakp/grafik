"""
Dungeonwand – mehrere untereinander kombinierbare Varianten.

Alle Varianten haben dieselben Randstreifen (gleiche Steine und Strukturen an den
Kanten), nur das Innere ist jeweils anders. Dadurch passt jede Variante an jede
andere, links/rechts und oben/unten, ohne Naht.

Aufruf: python3 dungeonwand_varianten.py AUSGABE [ANZAHL] [GROESSE]
"""
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, "/home/claude/texgen")
import numpy as np
import velmora_textures as vt
from PIL import Image
from scipy import ndimage

ROWS_SEED = 4711
ROWS = 4
RAND = 0.13          # Breite des gemeinsamen Randstreifens (Anteil der Kachel)


def setup(n):
    vt.N = n


def innen_maske():
    x, y = vt.grid()
    d = np.minimum(np.minimum(x, 1 - x), np.minimum(y, 1 - y))
    return vt.smooth(RAND * 0.55, RAND, d)


def mix(fn, seed, variante, m, *a, **k):
    """Feld, das am Rand für alle Varianten gleich ist und innen je Variante anders."""
    s = fn(seed, *a, **k)
    if variante == 0:
        return s
    v = fn(seed + 1000 * variante, *a, **k)
    return s * (1 - m) + v * m


def mauerwerk(variante, m):
    N = vt.N
    x, y = vt.grid()
    rs0 = np.random.default_rng(ROWS_SEED)
    rv = np.random.default_rng(ROWS_SEED + 97 * variante)
    wx = (mix(vt.fbm, 201, variante, m, 5, 4) - 0.5) * 0.035
    wy = (mix(vt.fbm, 202, variante, m, 5, 4) - 0.5) * 0.025
    xs, ys = (x + wx) % 1.0, (y + wy) % 1.0
    rh = rs0.uniform(0.7, 1.4, ROWS); rh /= rh.sum()          # Reihenhöhen: für alle gleich
    rcum = np.concatenate([[0], np.cumsum(rh)])
    row = np.clip(np.searchsorted(rcum, ys, side="right") - 1, 0, ROWS - 1)
    v = (ys - rcum[row]) / rh[row]
    dv = np.minimum(v, 1 - v) * rh[row] * N
    edge = np.zeros_like(x); sid = np.full(x.shape, -1);
    for r_ in range(ROWS):
        # gemeinsamer Stein über der linken/rechten Kante, versetzt je Reihe
        a = rs0.uniform(0.12, 0.3)          # Anteil rechts der Kante 0
        b = rs0.uniform(0.12, 0.3)          # Anteil links der Kante 1
        # Inneres: 1 bis 3 Steine je Variante
        k = rv.integers(1, 4)
        w = rv.uniform(0.6, 1.6, k); w = w / w.sum() * (1 - a - b)
        joints = np.concatenate([[a], a + np.cumsum(w)])       # Fugen von a bis 1-b
        bounds = np.concatenate([[-b], joints])                 # Stein 0 = Kantenstein
        msk = row == r_
        xx = xs[msk].copy()
        xx = np.where(xx >= 1 - b, xx - 1, xx)                  # Kantenstein zusammenfassen
        bi = np.clip(np.searchsorted(bounds, xx, side="right") - 1, 0, len(bounds) - 2)
        lo, hi = bounds[bi], bounds[bi + 1]
        du = np.minimum(xx - lo, hi - xx) * N
        edge[msk] = np.minimum(du, dv[msk])
        # Stein-ID: Kantenstein gemeinsam (r*20), innere je Variante
        sid[msk] = np.where(bi == 0, r_ * 1000, r_ * 1000 + 1 + bi + 10 * variante)
    return edge, sid, v


def baue(variante):
    N = vt.N
    m = innen_maske()
    R = np.random.default_rng(900 + variante)
    edge, sid, vloc = mauerwerk(variante, m)
    ids = np.unique(sid)
    rs = {i: np.random.default_rng(int(i) * 7 + 13 + (0 if i % 1000 == 0 else variante * 1000)).random(6) for i in ids}
    look = np.zeros(sid.shape + (6,), np.float32)
    for i, val in rs.items():
        look[sid == i] = val
    F = lambda fn, seed, *a, **k: mix(fn, seed, variante, m, *a, **k)

    chip = F(vt.fbm, 210, 14, 5)
    fuge = 4 + 34 * vt.smooth(0.45, 0.9, chip) ** 1.3
    stein = vt.smooth(0, 1, (edge - fuge) / 5.0)
    wölb = np.clip(ndimage.gaussian_filter(stein, 14 * N / 1024, mode="wrap") * 1.6 - 0.45, 0, 1) ** 0.7
    kipp = (vloc - 0.5) * (look[..., 0] - 0.5) * 0.25
    vor = 0.55 + 0.45 * look[..., 1]
    grob = F(vt.fbm, 211, 8, 7)
    erosion = 1 - np.abs(F(vt.fbm, 208, 9, 6) * 2 - 1)
    pocken = vt.smooth(0.6, 0.85, F(vt.fbm, 212, 25, 5)) * vt.smooth(0.3, 0.7, F(vt.fbm, 209, 4, 3))
    risse = 1 - vt.smooth(0.0, 0.016, np.abs(F(vt.fbm, 213, 4, 6) - 0.5))
    risse *= vt.smooth(0.45, 0.6, F(vt.fbm, 214, 3, 3))
    hoehe = stein * (0.35 * wölb + 0.3 * vor + kipp + 0.22 * grob + 0.12 * erosion - 0.15 * pocken) - 0.2 * risse * stein
    hoehe = vt.norm(hoehe)

    # Ausbrüche: nur in inneren Steinen, Anzahl je Variante 0 bis 3
    innere = [i for i in ids if i % 1000 != 0]
    anz = [1, 0, 0, 2, 0, 1, 0, 1][variante % 8]
    weg = R.choice(innere, size=min(anz, len(innere)), replace=False) if anz else []
    sel = np.isin(sid, weg).astype(np.float32)
    randabstand = np.clip((edge - fuge) / (70.0 * N / 1024), 0, 1)
    fehlt = sel * vt.smooth(0.5, 0.56, 0.4 * randabstand + 0.65 * vt.fbm(229 + variante, 7, 5) + 0.02)
    fehlt = ndimage.gaussian_filter(fehlt, 1.2, mode="wrap")
    f1, f2, cid = vt.voronoi(230 + variante, 700)
    kiesel = vt.smooth(0, 1, np.clip(1 - f1 * 38, 0, 1)) * (0.3 + 0.7 * vt.cell_rand(cid, 231, 700))
    hoehe = hoehe * (1 - fehlt) + (0.07 * kiesel + 0.02 * vt.fbm(232, 30, 3)) * fehlt

    # Wurzeln: Stärke je Variante unterschiedlich
    wstark = [0.6, 1.0, 0.2, 0.8, 0.0, 1.0, 0.4, 0.7][variante % 8]
    wurzel = 1 - vt.smooth(0.0, 0.016, np.abs(F(vt.fbm, 233, 2, 5) - 0.5))
    wurzel *= vt.smooth(0.45, 0.6, F(vt.fbm, 234, 2, 3) * (0.6 + 0.6 * wstark))
    fein = (1 - vt.smooth(0.0, 0.008, np.abs(F(vt.fbm, 235, 5, 5) - 0.5))) * vt.smooth(0.5, 0.62, F(vt.fbm, 236, 3, 3))
    wurzel = np.clip(wurzel + 0.7 * fein * wstark, 0, 1)
    wurzel_h = ndimage.gaussian_filter(wurzel, 2.5 * N / 1024, mode="wrap")
    hoehe = vt.norm(hoehe + 0.3 * wurzel_h)

    t = 0.5 * look[..., 2] + 0.3 * grob + 0.1 * erosion + 0.1 * F(vt.fnoise, 215, 300)
    alb = vt.palette(t, ["#0f1011", "#17181a", "#211f1d", "#1a1c1c", "#2b2926"])
    alb = alb * (0.6 + 0.7 * look[..., 3])[..., None] * 0.9
    alb = alb * (0.7 + 0.3 * wölb)[..., None]
    fugen_c = vt.palette(F(vt.fbm, 216, 40, 3), ["#07070a", "#0e0d0f", "#151312"])
    alb = alb * stein[..., None] + fugen_c * (1 - stein[..., None])
    unten = vt.smooth(0.55, 1.0, vloc) * stein
    dreck = np.clip(0.5 * unten + 0.6 * (1 - hoehe) + 0.4 * pocken, 0, 1) * F(vt.fbm, 217, 6, 4)
    alb = alb * (1 - 0.55 * dreck[..., None]) + vt.hexcol("#0c0a08") * 0.55 * dreck[..., None]
    lauf = vt.smooth(0.58, 0.8, F(vt.fbm, 218, 35, 4, aniso=(1.0, 18.0)))
    alb = alb * (1 - 0.35 * lauf[..., None])
    kalk = vt.smooth(0.74, 0.86, F(vt.fbm, 219, 8, 5)) * (1 - stein * 0.5)
    alb = alb + vt.hexcol("#3a3d3c") * 0.35 * kalk[..., None]
    moos = vt.smooth(0.72, 0.84, F(vt.fbm, 220, 5, 5) + 0.25 * (1 - stein))
    alb = alb * (1 - 0.6 * moos[..., None]) + vt.palette(vt.fnoise(221, 120), ["#11170d", "#1a2312", "#222c16"]) * 0.6 * moos[..., None]
    tief = np.clip(ndimage.gaussian_filter(fehlt, 10 * N / 1024, mode="wrap") * 1.5 - 0.2, 0, 1) * fehlt
    schutt_c = vt.palette(0.6 * kiesel + 0.4 * vt.fnoise(237, 200), ["#050404", "#0d0b09", "#18160f", "#201e1a"])
    schutt_c = schutt_c * (1 - 0.8 * tief[..., None])
    alb = alb * (1 - fehlt[..., None]) + schutt_c * fehlt[..., None]
    wurzel_c = vt.palette(F(vt.fbm, 238, 40, 3, aniso=(1.0, 6.0)), ["#120d09", "#1d1610", "#272016"])
    alb = alb * (1 - wurzel[..., None]) + wurzel_c * wurzel[..., None]
    moos2 = vt.smooth(0.6, 0.78, F(vt.fbm, 239, 4, 5) + 0.3 * wurzel_h + 0.2 * (1 - stein)) * (1 - fehlt)
    alb = alb * (1 - 0.55 * moos2[..., None]) + vt.palette(vt.fnoise(240, 150), ["#0d140a", "#151f0e", "#1c2812"]) * 0.55 * moos2[..., None]
    netz = (1 - vt.smooth(0.0, 0.004, np.abs(vt.fnoise(241, 90) - 0.5))) * ndimage.gaussian_filter(fehlt, 12, mode="wrap") * 0.5
    alb = alb + vt.hexcol("#3a3a3c") * netz[..., None]
    rau = np.clip(0.85 + 0.1 * grob - 0.45 * lauf - 0.1 * moos, 0.25, 1)

    # Mana-Adern: Menge je Variante unterschiedlich, manche Varianten ganz ohne
    amenge = [0.62, 0.7, 0.9, 0.58, 0.66, 0.9, 0.6, 0.75][variante % 8]
    aderform = 1 - vt.smooth(0.0, 0.012, np.abs(F(vt.fbm, 222, 3, 6) - 0.5))
    wo = vt.smooth(amenge, amenge + 0.14, F(vt.fbm, 223, 2, 3)) * m   # nie am Rand: kein Abriss an der Kante
    ader = np.clip(aderform * wo + risse * wo * 0.8, 0, 1) * (1 - fehlt) * (1 - wurzel)
    ader = ndimage.gaussian_filter(ader, 0.7, mode="wrap")
    glimm = 0.35 + 0.65 * vt.fbm(224, 20, 3)
    return dict(alb=alb, hoehe=hoehe, rau=rau, stein=stein, fehlt=fehlt, lauf=lauf, ader=ader, glimm=glimm)


def zustand(b, blut):
    alb = b["alb"] * (1 - 0.35 * blut)
    blutfuge = np.clip((1 - b["stein"]) + b["fehlt"] * 0.6, 0, 1) * blut
    alb = alb * (1 - 0.8 * blutfuge[..., None]) + vt.hexcol("#1e0204") * 0.8 * blutfuge[..., None]
    laufb = b["lauf"] * blut
    alb = alb * (1 - 0.6 * laufb[..., None]) + vt.hexcol("#260306") * 0.6 * laufb[..., None]
    # Aderfarbe: Cyan -> (dunkles Violett statt Rosa) -> Blutrot
    c0, c1, c2 = vt.hexcol("#29b6e6"), vt.hexcol("#4a1a5a"), vt.hexcol("#c4140c")
    farbe = c0 * (1 - blut) ** 2 + c1 * 2 * blut * (1 - blut) + c2 * blut ** 2
    alb = alb * (1 - 0.5 * b["ader"][..., None]) + farbe * 0.12 * b["ader"][..., None]
    emis = b["ader"][..., None] * b["glimm"][..., None] * farbe * (0.55 + 0.25 * blut)
    rau = np.clip(b["rau"] * (1 - 0.55 * blut) + 0.05, 0.08, 1)
    return dict(albedo=alb, height=b["hoehe"], rough=rau, metal=0.0, emissive=emis)


def speichern(d, ordner, name):
    os.makedirs(ordner, exist_ok=True)
    N = vt.N
    h = np.clip(d["height"], 0, 1)
    ao = vt.ao_from_height(h)
    Image.fromarray(vt.to8(d["albedo"])).save(f"{ordner}/{name}_BaseColor.png", optimize=True)
    Image.fromarray(vt.to8(vt.normal_dx(h, 7.0))).save(f"{ordner}/{name}_Normal.png", optimize=True)
    Image.fromarray(vt.to8(np.stack([ao, np.broadcast_to(d["rough"], (N, N)), np.zeros((N, N))], -1))).save(f"{ordner}/{name}_ORM.png", optimize=True)
    Image.fromarray((h * 65535).astype(np.uint16)).save(f"{ordner}/{name}_Height.png")
    Image.fromarray(vt.to8(d["emissive"])).save(f"{ordner}/{name}_Emissive.png", optimize=True)


if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "out"
    anz = int(sys.argv[2]) if len(sys.argv) > 2 else 6
    setup(int(sys.argv[3]) if len(sys.argv) > 3 else 1024)
    for v in range(anz):
        b = baue(v)
        np.savez_compressed(f"{out}_cache_{v}.npz", **{k: b[k] for k in b})
        for zname, bl in (("Physisch", 0.0), ("Blut", 1.0)):
            speichern(zustand(b, bl), f"{out}/Variante_{v + 1:02d}/{zname}", f"T_Dungeonwand_V{v + 1:02d}_{zname}")
        print("ok Variante", v + 1, flush=True)
