"""
Velmora – realistische Portal-Wirbel als nahtlos loopende Flipbooks für Unreal.

Grundidee wie portal.py (Spirale, heller Kern, leuchtender Rand, Funken nach innen),
aber mit weichen, rauchigen Strukturen statt Pixel-Bändern.

Ausgabe je Typ:
  T_Portal_<Typ>_Flipbook.png   8 x 8 Bilder à 256 px (2048 x 2048), RGBA, Loop
  Vorschau_Portal_<Typ>.gif
Aufruf: python3 portal_wirbel.py AUSGABE
"""
import os
import sys
import numpy as np
from PIL import Image
from scipy import ndimage

CELL, GRID = 256, 8
FRAMES = GRID * GRID
NOISE = 512

TYPEN = {
    # Name: Farben (dunkel, mittel, hell, Rand), Wirbel-Charakter
    "Physisch": dict(cols=["#071219", "#17506c", "#58bfdc", "#e8fbff"], twist=2, arms=3, freq=6, ridged=False, speed=1, dicke=0.0, hell=1.0),
    "Dorn":     dict(cols=["#050a04", "#264c14", "#93d63f", "#f3ffd6"], twist=3, arms=5, freq=9, ridged=True, speed=1, dicke=0.15, hell=0.55),
    "Blut":     dict(cols=["#120203", "#5e0a0f", "#d42a24", "#ffd9c6"], twist=1, arms=2, freq=4, ridged=False, speed=1, dicke=0.35, hell=0.95),
}


def hexcol(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)], np.float32)


def torus_noise(seed, freq):
    """Periodisches Rauschen auf NOISE x NOISE (in beide Richtungen nahtlos)."""
    r = np.random.default_rng(seed)
    out = np.zeros((NOISE, NOISE), np.float32)
    amp, tot = 1.0, 0.0
    fy = np.fft.fftfreq(NOISE)[:, None] * NOISE
    fx = np.fft.fftfreq(NOISE)[None, :] * NOISE
    for o in range(5):
        F = np.fft.fft2(r.standard_normal((NOISE, NOISE)))
        f = freq * 2 ** o
        F *= np.exp(-(fx ** 2 + fy ** 2) / (2 * f * f))
        n = np.real(np.fft.ifft2(F)).astype(np.float32)
        n = (n - n.mean()) / (n.std() + 1e-8)
        out += amp * n
        tot += amp
        amp *= 0.5
    out /= tot
    out = (out - out.min()) / (out.max() - out.min())
    return out


def sample(tex, u, v):
    """u, v in Perioden (1.0 = einmal ganz herum)."""
    u, v = np.broadcast_arrays(np.asarray(u, np.float32), np.asarray(v, np.float32))
    return ndimage.map_coordinates(tex, [(v % 1.0) * NOISE, (u % 1.0) * NOISE], order=1, mode="grid-wrap")


def ramp(t, cols):
    cols = np.stack([hexcol(c) for c in cols])
    t = np.clip(t, 0, 1) * (len(cols) - 1)
    i = np.minimum(t.astype(int), len(cols) - 2)
    f = (t - i)[..., None]
    return cols[i] * (1 - f) + cols[i + 1] * f


def frame(p, n1, n2, t, rng_sparks):
    y, x = np.mgrid[0:CELL, 0:CELL].astype(np.float32)
    x = (x + 0.5) / CELL * 2 - 1
    y = (y + 0.5) / CELL * 2 - 1
    r = np.sqrt(x * x + y * y)
    a = np.arctan2(y, x)
    lr = np.log(r + 0.03)
    A = a / (2 * np.pi)
    s = p["speed"]

    # Spiralkoordinaten: Drehung (u) + Sog nach innen (v); ganzzahlige Faktoren -> nahtloser Loop
    u1 = A * p["arms"] + t * s
    v1 = lr * 0.55 + A * p["twist"] - t * 2 * s
    warp = sample(n2, A * p["arms"] + t * s + 0.3, lr * 0.3 + A * p["twist"] - t * s) - 0.5
    w1 = sample(n1, u1 + warp * 0.35, v1 + warp * 0.35)
    w2 = sample(n2, A * (p["arms"] + 1) - t * s, lr * 0.9 + A * (p["twist"] + 1) - t * 3 * s)
    if p["ridged"]:
        w1 = 1 - np.abs(w1 * 2 - 1)
        w1 = w1 ** 4.0
    arms = 0.5 + 0.5 * np.sin(2 * np.pi * (A * p["arms"] + lr * 0.6 * p["twist"] - t * p["arms"] * s))
    I = 0.5 * w1 + 0.25 * w2 + 0.25 * arms
    I = np.clip((I - 0.25) * 1.6, 0, 1)

    # Kern und Tiefe: innen heller, Mitte wirkt wie ein Tunnel
    core = np.exp(-(r ** 2) / 0.035)
    depth = np.clip(1 - r, 0, 1)
    col = ramp(I * (0.55 + 0.45 * depth) + p["dicke"] * 0.2, p["cols"][:3] + [p["cols"][3]])
    col = col * (0.5 + 0.9 * I[..., None]) * p["hell"] + hexcol(p["cols"][3]) * core[..., None] * 1.1

    # Leuchtender Rand, flackert mit Rauschen entlang des Umfangs
    flick = sample(n2, A * 7 + t * 2, t * 3 + 0.5)
    rimband = np.exp(-((r - 0.94) ** 2) / (0.0005 + 0.0010 * flick))
    rimcol = ramp(0.45 + 0.35 * flick, p["cols"])
    col = col * (1 - rimband[..., None]) + rimcol * rimband[..., None] * (1.0 + 0.6 * flick[..., None])

    # Funken: kreisen und werden nach innen gezogen (periodisch über t)
    sp = np.zeros_like(r)
    for i in range(28):
        a0, ph, sz = rng_sparks[i]
        k = (ph + t * 2) % 1.0  # zweimal pro Loop
        rr = 1.05 - k * 0.95
        ang = a0 + (1 - rr) * 2.5 * (1 if i % 2 else -1) + 2 * np.pi * t * (1 if i % 2 else -1)
        sx, sy = np.cos(ang) * rr, np.sin(ang) * rr
        sp += np.exp(-((x - sx) ** 2 + (y - sy) ** 2) / (0.00012 + 0.0003 * sz)) * (0.6 + 0.4 * np.sin(k * np.pi))
    col = col + hexcol(p["cols"][3]) * np.clip(sp, 0, 1)[..., None] * 1.5

    # Deckkraft: Inneres halbtransparent wie im Pixel-Original, Rand und Kern fast deckend
    edge = np.clip((1.0 - r) / 0.04, 0, 1)
    alpha = np.clip(0.35 + 0.45 * I + 0.25 * depth + core * 0.5 + p["dicke"] * 0.3, 0, 1)
    alpha = np.maximum(alpha, np.clip(rimband * 1.3, 0, 1))
    alpha = np.maximum(alpha * edge, np.clip(sp, 0, 1) * (r < 1.06))
    return np.clip(col, 0, 1), alpha


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else "out"
    os.makedirs(out, exist_ok=True)
    for k, (name, p) in enumerate(TYPEN.items()):
        n1 = torus_noise(100 + k, p["freq"])
        n2 = torus_noise(200 + k, p["freq"] * 0.6)
        rs = np.random.default_rng(300 + k)
        sparks = [(rs.random() * 2 * np.pi, rs.random(), rs.random()) for _ in range(28)]
        sheet = np.zeros((CELL * GRID, CELL * GRID, 4), np.float32)
        gif = []
        bg = hexcol("#0e0c14")
        for f in range(FRAMES):
            t = f / FRAMES
            c, al = frame(p, n1, n2, t, sparks)
            gy, gx = divmod(f, GRID)
            sheet[gy * CELL:(gy + 1) * CELL, gx * CELL:(gx + 1) * CELL] = np.dstack([c, al])
            comp = c * al[..., None] + bg * (1 - al[..., None])
            gif.append(Image.fromarray((comp * 255).astype(np.uint8)))
        Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGBA").save(f"{out}/T_Portal_{name}_Flipbook.png", optimize=True)
        gif[0].save(f"{out}/Vorschau_Portal_{name}.gif", save_all=True, append_images=gif[1:], duration=40, loop=0)
        print("ok", name, flush=True)


if __name__ == "__main__":
    main()
