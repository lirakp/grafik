"""
Velmora – Zusatz-Assets für die offenen Punkte:
  1. Dungeonwand im Zustand Erinnerung (Stein-Epoche für den Epochen-Regler)
  2. T_Blutbad_Maske: in welcher Reihenfolge sich eine Erinnerungsszene mit Blut füllt
  3. Blutmond-Lichtstrahl: Flipbook + Strahl-Mesh
  4. T_Fristring_Maske: Mana-Ring am Portal, der die verbleibende Frist anzeigt
Aufruf: python3 offene_punkte.py DUNGEON_ORDNER
"""
import os
import sys
import glob
sys.path.insert(0, "/home/claude/texgen")
sys.path.insert(0, "/home/claude/dungeon")
import numpy as np
import velmora_textures as vt
from PIL import Image
from scipy import ndimage

D = sys.argv[1]
vt.N = 1024
N = 1024

# ---------------------------------------------------------------- 1. Stein-Epoche
for bc in sorted(glob.glob(f"{D}/Texturen/Dungeonwand/Variante_*/Physisch/*_BaseColor.png")):
    var_dir = os.path.dirname(os.path.dirname(bc))
    ziel = os.path.join(var_dir, "Erinnerung"); os.makedirs(ziel, exist_ok=True)
    basis = os.path.basename(bc).replace("_Physisch_BaseColor.png", "")
    a = np.asarray(Image.open(bc).convert("RGB"), np.float32) / 255
    lum = a.mean(-1, keepdims=True)
    sep = a * 0.45 + lum * vt.hexcol("#c9b08a") * 0.5
    Image.fromarray(vt.to8(sep)).save(f"{ziel}/{basis}_Erinnerung_BaseColor.png", optimize=True)
    for art in ("Normal", "ORM", "Height"):
        src = bc.replace("_BaseColor", "_" + art)
        Image.open(src).save(f"{ziel}/{basis}_Erinnerung_{art}.png")
    Image.fromarray(np.zeros((N, N, 3), np.uint8)).save(f"{ziel}/{basis}_Erinnerung_Emissive.png", optimize=True)
print("ok Stein-Epoche", flush=True)

# ---------------------------------------------------------------- 2. Blutbad-Maske
# Wert = Zeitpunkt (0..1), zu dem Blut an dieser Stelle erscheint. Erst Spritzer und
# Fugen, dann Laufspuren nach unten, zuletzt die ganze Fläche. Nahtlos kachelbar.
x, y = vt.grid()
spritzer = np.zeros((N, N), np.float32)
r = np.random.default_rng(77)
for _ in range(14):
    px, py, rr = r.random(), r.random(), r.uniform(0.02, 0.07)
    dx = np.minimum(np.abs(x - px), 1 - np.abs(x - px)); dy = np.minimum(np.abs(y - py), 1 - np.abs(y - py))
    spritzer = np.maximum(spritzer, vt.smooth(rr * 1.6, rr * 0.4, np.sqrt(dx * dx + dy * dy) + (vt.fbm(78, 20, 3) - 0.5) * 0.04))
lauf = vt.fbm(79, 40, 4, aniso=(1.0, 20.0))
ausbreitung = vt.fbm(80, 3, 5)
zeit = 0.85 * ausbreitung + 0.35 * (1 - lauf) - 0.55 * spritzer
zeit = (zeit - zeit.min()) / (zeit.max() - zeit.min())
os.makedirs(f"{D}/Texturen/Masken", exist_ok=True)
Image.fromarray((zeit * 255).astype(np.uint8)).save(f"{D}/Texturen/Masken/T_Blutbad_Maske.png", optimize=True)
print("ok Blutbad-Maske", flush=True)

# ---------------------------------------------------------------- 3. Blutmond-Lichtstrahl
import effekte as fx
C, G = fx.C, fx.G


def lichtstrahl(t, n1, n2):
    xx, yy = fx.xy()
    # Strahl fällt von oben, wird nach unten breiter und schwächer
    breite = 0.12 + 0.22 * yy
    kern = np.exp(-((xx - 0.5) ** 2) / (2 * (breite * 0.45) ** 2))
    staub = fx.probe(n1, xx * 2, yy * 1.2 - t)                 # treibt langsam nach unten
    schleier = fx.probe(n2, xx * 1.5 + t, yy * 0.8)
    intens = kern * (0.55 + 0.3 * schleier + 0.25 * staub) * fx.sm(0.0, 0.15, yy) * (1 - 0.45 * yy)
    teilchen = fx.partikel(t, 91, 40, fx.hexcol("#ffb0a0"), 0.004, 0.25, 0.02, 3, 0.9)[1] * kern
    a = np.clip(intens * 0.9 + teilchen * 0.8, 0, 1)
    col = fx.ramp(np.clip(intens * 1.3, 0, 1), ["#3a0204", "#a3100e", "#ff4a32", "#ffc2b0"])
    return col, a


n1, n2 = fx.torus(92, 6), fx.torus(93, 3)
sheet = np.zeros((C * G, C * G, 4), np.float32)
gif = []
for f in range(G * G):
    c, a = lichtstrahl(f / (G * G), n1, n2)
    gy, gx = divmod(f, G)
    sheet[gy * C:(gy + 1) * C, gx * C:(gx + 1) * C] = np.dstack([c, a])
    gif.append(Image.fromarray((np.clip(fx.hexcol("#0c0a0e") + c * a[..., None], 0, 1) * 255).astype(np.uint8)))
Image.fromarray((sheet * 255 + 0.5).astype(np.uint8), "RGBA").save(f"{D}/Effekte/T_FX_Blutmond_Lichtstrahl_Flipbook.png", optimize=True)
gif[0].save(f"{D}/Effekte/Vorschau_FX_Blutmond_Lichtstrahl.gif", save_all=True, append_images=gif[1:], duration=40, loop=0)

# Strahl-Mesh: drei gekreuzte, nach unten breiter werdende Flächen, 6 m hoch
import trimesh
from trimesh.visual import TextureVisuals
V, F, UV = [], [], []
for k in range(3):
    a = k * np.pi / 3
    ox, oy = np.cos(a), np.sin(a)
    base = len(V)
    for (s, z, u, v) in ((-0.35, 6, 0, 1), (0.35, 6, 1, 1), (1.4, 0, 1, 0), (-1.4, 0, 0, 0)):
        V.append([ox * s, oy * s, z]); UV.append([u, v])
    F += [[base, base + 1, base + 2], [base, base + 2, base + 3]]
m = trimesh.Trimesh(np.array(V), np.array(F), process=False)
m.visual = TextureVisuals(uv=np.array(UV, float))
os.makedirs(f"{D}/Modelle/Effekte", exist_ok=True)
m.export(f"{D}/Modelle/Effekte/SM_Lichtstrahl.glb")
print("ok Lichtstrahl", flush=True)

# ---------------------------------------------------------------- 4. Fristring
# R = Ring (wo leuchtet es), G = Winkel 0..1 im Uhrzeigersinn ab oben (Füllstand), B = Runen-Segmente
yy, xx = np.mgrid[0:N, 0:N].astype(np.float32) / N
rr = np.sqrt((xx - 0.5) ** 2 + (yy - 0.5) ** 2)
ang = (np.arctan2(xx - 0.5, -(yy - 0.5)) / (2 * np.pi)) % 1.0
ring = np.clip(1 - np.abs(rr - 0.44) / 0.018, 0, 1) + 0.5 * np.clip(1 - np.abs(rr - 0.405) / 0.004, 0, 1)
segmente = ((ang * 24) % 1.0 > 0.08).astype(np.float32)
ring = np.clip(ring, 0, 1) * segmente
import decals as dc
runen = np.zeros((N, N), np.float32)
rg = np.random.default_rng(94)
for k in range(24):
    g = dc.rune_glyph(rg, 40)
    w = (k + 0.5) / 24 * 2 * np.pi
    cx, cy = int((0.5 + 0.475 * np.sin(w)) * N - 20), int((0.5 - 0.475 * np.cos(w)) * N - 20)
    runen[cy:cy + 40, cx:cx + 40] = np.maximum(runen[cy:cy + 40, cx:cx + 40], g)
maske = np.dstack([np.clip(ring + runen, 0, 1), ang, runen])
os.makedirs(f"{D}/Decals", exist_ok=True)
Image.fromarray(vt.to8(maske)).save(f"{D}/Decals/T_Fristring_Maske.png")
# Vorschau in drei Füllständen
vorschau = []
for frist in (1.0, 0.5, 0.15):
    farbe = vt.palette(np.array([frist]), ["#ff2a1a", "#ffa020", "#3ad0ff"])[0]
    an = (ang <= frist).astype(np.float32)
    hell = maske[..., 0] * (0.15 + 0.85 * an)
    glow = ndimage.gaussian_filter(hell, 6) * 1.5
    img = np.clip(vt.hexcol("#0e0c12") + farbe * (hell + glow * 0.6)[..., None], 0, 1)
    vorschau.append(Image.fromarray(vt.to8(img)).resize((340, 340), Image.LANCZOS))
out = Image.new("RGB", (3 * 350, 350), (14, 12, 18))
for i, v in enumerate(vorschau):
    out.paste(v, (5 + i * 350, 5))
out.save(f"{D}/Decals/Vorschau_Fristring.png")
print("ok Fristring", flush=True)
