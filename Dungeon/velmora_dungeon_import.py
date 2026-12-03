"""
Velmora – Dungeon-Baukasten in Unreal Engine 5 importieren.

So benutzt du das Skript:
  1. Ordner "Dungeon" aus dem Repository grafik auf den PC holen (mit Git LFS).
  2. Unreal: Edit > Plugins > "Python Editor Script Plugin" aktivieren, Editor neu starten.
  3. Tools > Execute Python Script... > diese Datei wählen.
     Der Import dauert einige Minuten (viele Texturen und Modelle).

Was entsteht unter /Game/Velmora/Dungeon:
  Texturen/     alle Flächen mit Varianten und Zuständen
  Materialien/  M_Dungeon_Flaeche (Master) + je Variante/Zustand eine Instanz MI_...
  Modelle/      alle 3D-Modelle (Nanite an)
  Effekte/      Flipbook-Effekte mit Materialien M_FX_... (Tempo, Leuchtstärke, Fortschritt)
  Decals/       Decal-Materialien MI_Decal_... (einfach ins Level ziehen)
  Bildschirm/   Overlays für Erschöpfung, Störenfried-Bruch, Erinnerungsschleier (für UMG/HUD)
  Farbstimmung/ LUTs je Dungeon-Typ (im Post Process Volume unter Color Grading > Misc > Color Grading LUT)

Regler-Materialien (Abschnitt 6):
  M_Dungeon_Blutmond     BlutmondStaerke 0..1: Physisch -> Blut stufenlos (Instanzen MI_..._Dynamisch)
  M_Erinnerung_Epochen   Epoche 0..2 (Stein, Holz, Marmor), Flackern 0..1, Blutbad 0..1 (aktive Schleife)
  M_Portal_Fristring     Frist 1..0: Mana-Ring am Portal, Cyan -> Bernstein -> Rot
  MI_FX_Blutmond_Lichtstrahl + SM_Lichtstrahl (Modelle/Effekte): roter Lichtstrahl durch einen Deckenriss
Im Spiel stellt man die Regler per Blueprint ein ("Set Scalar Parameter Value" auf einer
dynamischen Materialinstanz oder über eine Material Parameter Collection für alle Wände zugleich).
"""
import os
import unreal

QUELLE = os.path.dirname(os.path.abspath(__file__))
ZIEL = "/Game/Velmora/Dungeon"
tools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType


def importiere(datei, ziel):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", datei)
    task.set_editor_property("destination_path", ziel)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    tools.import_asset_tasks([task])
    return [unreal.load_asset(p) for p in task.get_editor_property("imported_object_paths")]


def tex_einstellen(t, art):
    if art == "Normal":
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        t.set_editor_property("srgb", False)
    elif art in ("ORM", "Height"):
        t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        t.set_editor_property("srgb", False)


def knoten(mat, klasse, x, y):
    return mel.create_material_expression(mat, klasse, x, y)


def skalar(mat, name, wert, x, y):
    p = knoten(mat, unreal.MaterialExpressionScalarParameter, x, y)
    p.set_editor_property("parameter_name", name)
    p.set_editor_property("default_value", wert)
    return p


def sampler(mat, name, x, y, typ, standard):
    s = knoten(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    s.set_editor_property("parameter_name", name)
    s.set_editor_property("sampler_type", typ)
    if standard:
        s.set_editor_property("texture", standard)
    return s


def neues_material(name, ordner):
    p = f"{ordner}/{name}"
    if eal.does_asset_exist(p):
        eal.delete_asset(p)
    return tools.create_asset(name, ordner, unreal.Material, unreal.MaterialFactoryNew())


def instanz(name, ordner, eltern, texturen, skalare=None):
    p = f"{ordner}/{name}"
    if eal.does_asset_exist(p):
        eal.delete_asset(p)
    mi = tools.create_asset(name, ordner, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, eltern)
    for k, v in texturen.items():
        if v:
            mel.set_material_instance_texture_parameter_value(mi, k, v)
    for k, v in (skalare or {}).items():
        mel.set_material_instance_scalar_parameter_value(mi, k, v)
    eal.save_loaded_asset(mi)
    return mi


def custom(mat, code, eingaenge, ausgabe, x, y):
    c = knoten(mat, unreal.MaterialExpressionCustom, x, y)
    c.set_editor_property("code", code)
    c.set_editor_property("output_type", ausgabe)
    ins = []
    for n in eingaenge:
        ci = unreal.CustomInput(); ci.set_editor_property("input_name", n); ins.append(ci)
    c.set_editor_property("inputs", ins)
    return c


def dateien(ordner, endung=".png"):
    for wurzel, _, files in os.walk(ordner):
        for f in sorted(files):
            if f.endswith(endung):
                yield wurzel, f


# ======================================================== 1. Flächen-Texturen
flaechen = {}   # (flaeche, variante, zustand) -> {art: texture}
quelle_tex = os.path.join(QUELLE, "Texturen")
alle = list(dateien(quelle_tex))
with unreal.ScopedSlowTask(len(alle), "Dungeon-Texturen importieren") as st:
    st.make_dialog(True)
    for wurzel, f in alle:
        st.enter_progress_frame(1, f)
        rel = os.path.relpath(wurzel, quelle_tex).replace("\\", "/")
        teile = rel.split("/")
        if len(teile) != 3:
            continue
        flaeche, variante, zustand = teile
        art = f[:-4].split("_")[-1]
        objs = importiere(os.path.join(wurzel, f), f"{ZIEL}/Texturen/{rel}")
        if objs:
            tex_einstellen(objs[0], art)
            flaechen.setdefault((flaeche, variante, zustand), {})[art] = objs[0]

# Master-Material für Flächen
mat = neues_material("M_Dungeon_Flaeche", f"{ZIEL}/Materialien")
beispiel = next(iter(flaechen.values()), {})
uv = knoten(mat, unreal.MaterialExpressionTextureCoordinate, -1500, 0)
kachel = skalar(mat, "Kachelung", 1.0, -1500, 120)
uvm = knoten(mat, unreal.MaterialExpressionMultiply, -1300, 50)
mel.connect_material_expressions(uv, "", uvm, "A"); mel.connect_material_expressions(kachel, "", uvm, "B")
s_col = sampler(mat, "BaseColor", -1000, -300, ST.SAMPLERTYPE_COLOR, beispiel.get("BaseColor"))
s_nrm = sampler(mat, "Normal", -1000, 0, ST.SAMPLERTYPE_NORMAL, beispiel.get("Normal"))
s_orm = sampler(mat, "ORM", -1000, 300, ST.SAMPLERTYPE_MASKS, beispiel.get("ORM"))
s_emi = sampler(mat, "Emissive", -1000, 600, ST.SAMPLERTYPE_COLOR, beispiel.get("Emissive"))
for s in (s_col, s_nrm, s_orm, s_emi):
    mel.connect_material_expressions(uvm, "", s, "UVs")
# Leuchten pulsiert langsam: Emissive * Stärke * (0.7 + 0.3 * sin(Zeit * Tempo))
zeit = knoten(mat, unreal.MaterialExpressionTime, -1000, 900)
tempo = skalar(mat, "PulsTempo", 1.2, -1000, 1000)
staerke = skalar(mat, "LeuchtStaerke", 6.0, -700, 750)
zt = knoten(mat, unreal.MaterialExpressionMultiply, -800, 900)
mel.connect_material_expressions(zeit, "", zt, "A"); mel.connect_material_expressions(tempo, "", zt, "B")
sinus = knoten(mat, unreal.MaterialExpressionSine, -650, 900); mel.connect_material_expressions(zt, "", sinus, "")
s3 = knoten(mat, unreal.MaterialExpressionMultiply, -500, 900); s3.set_editor_property("const_b", 0.3)
mel.connect_material_expressions(sinus, "", s3, "A")
puls = knoten(mat, unreal.MaterialExpressionAdd, -350, 900); puls.set_editor_property("const_b", 0.7)
mel.connect_material_expressions(s3, "", puls, "A")
e1 = knoten(mat, unreal.MaterialExpressionMultiply, -500, 650)
mel.connect_material_expressions(s_emi, "RGB", e1, "A"); mel.connect_material_expressions(staerke, "", e1, "B")
e2 = knoten(mat, unreal.MaterialExpressionMultiply, -300, 700)
mel.connect_material_expressions(e1, "", e2, "A"); mel.connect_material_expressions(puls, "", e2, "B")
mel.connect_material_property(s_col, "RGB", MP.MP_BASE_COLOR)
mel.connect_material_property(s_nrm, "RGB", MP.MP_NORMAL)
mel.connect_material_property(s_orm, "R", MP.MP_AMBIENT_OCCLUSION)
mel.connect_material_property(s_orm, "G", MP.MP_ROUGHNESS)
mel.connect_material_property(s_orm, "B", MP.MP_METALLIC)
mel.connect_material_property(e2, "", MP.MP_EMISSIVE_COLOR)
mel.recompile_material(mat); eal.save_loaded_asset(mat)

for (flaeche, variante, zustand), t in flaechen.items():
    nr = variante.split("_")[-1]
    instanz(f"MI_{flaeche}_V{nr}_{zustand}", f"{ZIEL}/Materialien/{flaeche}", mat,
            {"BaseColor": t.get("BaseColor"), "Normal": t.get("Normal"), "ORM": t.get("ORM"), "Emissive": t.get("Emissive")},
            {"PulsTempo": 3.0 if zustand == "Blut" else 1.2})
unreal.log(f"Velmora Dungeon: {len(flaechen)} Flächen-Instanzen")


# ======================================================== 2. 3D-Modelle
quelle_mod = os.path.join(QUELLE, "Modelle")
for wurzel, f in dateien(quelle_mod, ".glb"):
    rel = os.path.relpath(wurzel, quelle_mod).replace("\\", "/")
    for o in importiere(os.path.join(wurzel, f), f"{ZIEL}/Modelle/{rel}/{f[:-4]}"):
        if isinstance(o, unreal.StaticMesh) and "Effekte" not in rel:
            ns = o.get_editor_property("nanite_settings"); ns.set_editor_property("enabled", True)
            o.set_editor_property("nanite_settings", ns); eal.save_loaded_asset(o)


# ======================================================== 3. Effekte (Flipbooks)
def fx_master(name, additiv):
    m = neues_material(name, f"{ZIEL}/Effekte")
    m.set_editor_property("blend_mode", unreal.BlendMode.BLEND_ADDITIVE if additiv else unreal.BlendMode.BLEND_TRANSLUCENT)
    m.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    m.set_editor_property("two_sided", True)
    uv_ = knoten(m, unreal.MaterialExpressionTextureCoordinate, -1200, 0)
    zeit_ = knoten(m, unreal.MaterialExpressionTime, -1200, 100)
    tempo_ = skalar(m, "Tempo", 0.4, -1200, 200)            # Schleifen pro Sekunde
    schleife = skalar(m, "Schleife", 1.0, -1200, 300)       # 1 = Schleife, 0 = Einmal-Effekt über "Fortschritt"
    fort = skalar(m, "Fortschritt", 0.0, -1200, 400)
    leucht = skalar(m, "Leuchtstaerke", 2.0, -600, 300)
    fb = custom(m, "float p = lerp(Fortschritt, frac(Zeit * Tempo), Schleife);\n"
                   "float f = min(floor(p * 64.0), 63.0);\n"
                   "float2 zelle = float2(fmod(f, 8.0), floor(f / 8.0));\n"
                   "return (UV + zelle) / 8.0;",
                ["UV", "Zeit", "Tempo", "Schleife", "Fortschritt"], unreal.CustomMaterialOutputType.CMOT_FLOAT2, -900, 150)
    for pin, q in (("UV", uv_), ("Zeit", zeit_), ("Tempo", tempo_), ("Schleife", schleife), ("Fortschritt", fort)):
        mel.connect_material_expressions(q, "", fb, pin)
    tx = sampler(m, "Flipbook", -600, 100, ST.SAMPLERTYPE_COLOR, None)
    mel.connect_material_expressions(fb, "", tx, "UVs")
    em = knoten(m, unreal.MaterialExpressionMultiply, -350, 100)
    mel.connect_material_expressions(tx, "RGB", em, "A"); mel.connect_material_expressions(leucht, "", em, "B")
    if additiv:
        em2 = knoten(m, unreal.MaterialExpressionMultiply, -200, 150)
        mel.connect_material_expressions(em, "", em2, "A"); mel.connect_material_expressions(tx, "A", em2, "B")
        mel.connect_material_property(em2, "", MP.MP_EMISSIVE_COLOR)
    else:
        mel.connect_material_property(em, "", MP.MP_EMISSIVE_COLOR)
        mel.connect_material_property(tx, "A", MP.MP_OPACITY)
    return m, tx


ADDITIV = {"Fackelfeuer", "Sporen", "Erinnerungsfetzen", "Kern_zerspringt", "Staub", "Blutmond_Lichtstrahl"}
EINMAL = {"Kern_zerspringt", "Eingang_schliesst"}
fx_tex = {}
for wurzel, f in dateien(os.path.join(QUELLE, "Effekte")):
    if f.startswith("T_FX_"):
        o = importiere(os.path.join(wurzel, f), f"{ZIEL}/Effekte/Texturen")
        if o:
            o[0].set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
            fx_tex[f[5:-len("_Flipbook.png")]] = o[0]
m_add, t_add = fx_master("M_FX_Additiv", True)
m_tr, t_tr = fx_master("M_FX_Transparent", False)
if fx_tex:
    erstes = next(iter(fx_tex.values()))
    for m_, t_ in ((m_add, t_add), (m_tr, t_tr)):
        t_.set_editor_property("texture", erstes)
        mel.recompile_material(m_); eal.save_loaded_asset(m_)
for name, t in fx_tex.items():
    instanz(f"MI_FX_{name}", f"{ZIEL}/Effekte", m_add if name in ADDITIV else m_tr, {"Flipbook": t},
            {"Schleife": 0.0 if name in EINMAL else 1.0, "Tempo": {"Fackelfeuer": 0.8, "Fliegen": 0.5}.get(name, 0.3)})


# ======================================================== 4. Decals
dmat = neues_material("M_Dungeon_Decal", f"{ZIEL}/Decals")
dmat.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
dmat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
d_col = sampler(dmat, "BaseColor", -700, 0, ST.SAMPLERTYPE_COLOR, None)
d_nrm = sampler(dmat, "Normal", -700, 300, ST.SAMPLERTYPE_NORMAL, None)
d_leucht = skalar(dmat, "Leuchtstaerke", 0.0, -700, 600)
d_rau = skalar(dmat, "Rauheit", 0.6, -700, 700)
d_em = knoten(dmat, unreal.MaterialExpressionMultiply, -400, 500)
mel.connect_material_expressions(d_col, "RGB", d_em, "A"); mel.connect_material_expressions(d_leucht, "", d_em, "B")
mel.connect_material_property(d_col, "RGB", MP.MP_BASE_COLOR)
mel.connect_material_property(d_col, "A", MP.MP_OPACITY)
mel.connect_material_property(d_nrm, "RGB", MP.MP_NORMAL)
mel.connect_material_property(d_em, "", MP.MP_EMISSIVE_COLOR)
mel.connect_material_property(d_rau, "", MP.MP_ROUGHNESS)
decal_tex = {}
for wurzel, f in dateien(os.path.join(QUELLE, "Decals")):
    if f.startswith("Vorschau") or f.startswith("T_Fristring"):
        continue
    o = importiere(os.path.join(wurzel, f), f"{ZIEL}/Decals/Texturen")
    if o:
        art = f[:-4].split("_")[-1]
        tex_einstellen(o[0], art)
        decal_tex.setdefault(f[len("T_Decal_"):-len("_" + art + ".png")], {})[art] = o[0]
flach = None
if decal_tex:
    erstes = next(iter(decal_tex.values()))
    d_col.set_editor_property("texture", erstes.get("BaseColor"))
    nrm = next((v["Normal"] for v in decal_tex.values() if "Normal" in v), None)
    d_nrm.set_editor_property("texture", nrm)
    flach = nrm
mel.recompile_material(dmat); eal.save_loaded_asset(dmat)
for name, t in decal_tex.items():
    instanz(f"MI_Decal_{name}", f"{ZIEL}/Decals", dmat, {"BaseColor": t.get("BaseColor"), "Normal": t.get("Normal")},
            {"Leuchtstaerke": 4.0 if name.startswith("Schutzrune") else 0.0,
             "Rauheit": 0.08 if name.startswith("Blut") else 0.7})


# ======================================================== 5. Overlays und Farbstimmungen
for wurzel, f in dateien(os.path.join(QUELLE, "Bildschirm")):
    for o in importiere(os.path.join(wurzel, f), f"{ZIEL}/Bildschirm"):
        o.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_UI)
for wurzel, f in dateien(os.path.join(QUELLE, "Farbstimmung")):
    for o in importiere(os.path.join(wurzel, f), f"{ZIEL}/Farbstimmung"):
        o.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        o.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_COLOR_LOOKUP_TABLE)

# ======================================================== 6. Regler-Materialien
UVK = None


def uv_kachel(m):
    uv_ = knoten(m, unreal.MaterialExpressionTextureCoordinate, -2000, 0)
    k_ = skalar(m, "Kachelung", 1.0, -2000, 120)
    mul = knoten(m, unreal.MaterialExpressionMultiply, -1800, 50)
    mel.connect_material_expressions(uv_, "", mul, "A"); mel.connect_material_expressions(k_, "", mul, "B")
    return mul


def satz(m, praefix, y, uvk, std, mit_emissive=True):
    arten = [("BaseColor", ST.SAMPLERTYPE_COLOR), ("Normal", ST.SAMPLERTYPE_NORMAL), ("ORM", ST.SAMPLERTYPE_MASKS)]
    if mit_emissive:
        arten.append(("Emissive", ST.SAMPLERTYPE_COLOR))
    out = {}
    for i, (art, typ) in enumerate(arten):
        smp = sampler(m, praefix + art, -1500, y + i * 260, typ, std.get(art))
        mel.connect_material_expressions(uvk, "", smp, "UVs")
        out[art] = smp
    return out


def mischen(m, a, a_pin, b, b_pin, alpha, x, y):
    l = knoten(m, unreal.MaterialExpressionLinearInterpolate, x, y)
    mel.connect_material_expressions(a, a_pin, l, "A"); mel.connect_material_expressions(b, b_pin, l, "B")
    mel.connect_material_expressions(alpha, "", l, "Alpha")
    return l


def tex(fl, nr, z):
    return flaechen.get((fl, f"Variante_{nr}", z), {})


# --- 6a. Blutmond-Regler: stufenlos von Physisch zu Blut
bm = neues_material("M_Dungeon_Blutmond", f"{ZIEL}/Materialien")
uvk = uv_kachel(bm)
beisp_p, beisp_b = tex("Dungeonwand", "01", "Physisch"), tex("Dungeonwand", "01", "Blut")
A = satz(bm, "", -600, uvk, beisp_p)
Bs = satz(bm, "Blut_", 500, uvk, beisp_b)
staerke_bm = skalar(bm, "BlutmondStaerke", 0.0, -1100, 1600)
leucht_bm = skalar(bm, "LeuchtStaerke", 6.0, -1100, 1700)
col = mischen(bm, A["BaseColor"], "RGB", Bs["BaseColor"], "RGB", staerke_bm, -800, -600)
nrm = mischen(bm, A["Normal"], "RGB", Bs["Normal"], "RGB", staerke_bm, -800, -350)
ao = mischen(bm, A["ORM"], "R", Bs["ORM"], "R", staerke_bm, -800, -100)
ra = mischen(bm, A["ORM"], "G", Bs["ORM"], "G", staerke_bm, -800, 100)
em = mischen(bm, A["Emissive"], "RGB", Bs["Emissive"], "RGB", staerke_bm, -800, 300)
puls = custom(bm, "return 0.7 + 0.3 * sin(Zeit * lerp(1.2, 3.0, B));", ["Zeit", "B"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -800, 550)
mel.connect_material_expressions(knoten(bm, unreal.MaterialExpressionTime, -1100, 550), "", puls, "Zeit")
mel.connect_material_expressions(staerke_bm, "", puls, "B")
e1 = knoten(bm, unreal.MaterialExpressionMultiply, -550, 350)
mel.connect_material_expressions(em, "", e1, "A"); mel.connect_material_expressions(leucht_bm, "", e1, "B")
e2 = knoten(bm, unreal.MaterialExpressionMultiply, -400, 400)
mel.connect_material_expressions(e1, "", e2, "A"); mel.connect_material_expressions(puls, "", e2, "B")
for q, ziel in ((col, MP.MP_BASE_COLOR), (nrm, MP.MP_NORMAL), (ao, MP.MP_AMBIENT_OCCLUSION), (ra, MP.MP_ROUGHNESS), (e2, MP.MP_EMISSIVE_COLOR)):
    mel.connect_material_property(q, "", ziel)
mel.recompile_material(bm); eal.save_loaded_asset(bm)
for (fl, var, z) in list(flaechen.keys()):
    if z != "Physisch" or (fl, var, "Blut") not in flaechen:
        continue
    nr = var.split("_")[-1]
    p_, b_ = flaechen[(fl, var, "Physisch")], flaechen[(fl, var, "Blut")]
    instanz(f"MI_{fl}_V{nr}_Dynamisch", f"{ZIEL}/Materialien/{fl}", bm,
            {"BaseColor": p_.get("BaseColor"), "Normal": p_.get("Normal"), "ORM": p_.get("ORM"), "Emissive": p_.get("Emissive"),
             "Blut_BaseColor": b_.get("BaseColor"), "Blut_Normal": b_.get("Normal"), "Blut_ORM": b_.get("ORM"), "Blut_Emissive": b_.get("Emissive")})

# --- 6b. Erinnerung: Epochen-Regler (0 Stein, 1 Holz, 2 Marmor) + Blutbad der aktiven Schleife
maske = importiere(os.path.join(QUELLE, "Texturen", "Masken", "T_Blutbad_Maske.png"), f"{ZIEL}/Texturen/Masken")
if maske:
    maske[0].set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_GRAYSCALE)
    maske[0].set_editor_property("srgb", False)
er = neues_material("M_Erinnerung_Epochen", f"{ZIEL}/Materialien")
uvk = uv_kachel(er)
S_ = satz(er, "Stein_", -900, uvk, tex("Dungeonwand", "01", "Erinnerung"), False)
H_ = satz(er, "Holz_", -100, uvk, tex("Erinnerung_Holz", "01", "Erinnerung"), False)
M_ = satz(er, "Marmor_", 700, uvk, tex("Erinnerung_Marmor", "01", "Erinnerung"), False)
epoche = skalar(er, "Epoche", 0.0, -1500, 1600)
flackern = skalar(er, "Flackern", 0.0, -1500, 1700)
blutbad = skalar(er, "Blutbad", 0.0, -1500, 1800)
zeit_e = knoten(er, unreal.MaterialExpressionTime, -1500, 1900)
alpha = {}
for name, code in (("A1", "float e = clamp(Epoche + Flackern * sin(Zeit * 17.0) * sin(Zeit * 5.3), 0.0, 2.0); return saturate(e);"),
                   ("A2", "float e = clamp(Epoche + Flackern * sin(Zeit * 17.0) * sin(Zeit * 5.3), 0.0, 2.0); return saturate(e - 1.0);")):
    c = custom(er, code, ["Epoche", "Flackern", "Zeit"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -1200, 1600 + len(alpha) * 150)
    for pin, q in (("Epoche", epoche), ("Flackern", flackern), ("Zeit", zeit_e)):
        mel.connect_material_expressions(q, "", c, pin)
    alpha[name] = c


def drei(art, pin):
    l1 = mischen(er, S_[art], pin, H_[art], pin, alpha["A1"], -900, 0)
    return mischen(er, l1, "", M_[art], pin, alpha["A2"], -700, 0)


col = drei("BaseColor", "RGB"); nrm = drei("Normal", "RGB"); ao = drei("ORM", "R"); ra = drei("ORM", "G")
bm_s = sampler(er, "BlutbadMaske", -1200, 2100, ST.SAMPLERTYPE_GRAYSCALE, maske[0] if maske else None)
mel.connect_material_expressions(uvk, "", bm_s, "UVs")
bfarbe = custom(er, "float b = saturate((Blutbad - Maske) * 8.0);\n"
                    "float3 blut = float3(0.10, 0.004, 0.008) * (0.7 + 0.6 * frac(Maske * 37.0));\n"
                    "return lerp(Farbe, blut, b);",
                ["Farbe", "Maske", "Blutbad"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -450, 0)
brau = custom(er, "float b = saturate((Blutbad - Maske) * 8.0); return lerp(Rau, 0.08, b);",
              ["Rau", "Maske", "Blutbad"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -450, 300)
for c, eing in ((bfarbe, col), (brau, ra)):
    mel.connect_material_expressions(eing, "", c, "Farbe" if c is bfarbe else "Rau")
    mel.connect_material_expressions(bm_s, "R", c, "Maske")
    mel.connect_material_expressions(blutbad, "", c, "Blutbad")
for q, ziel in ((bfarbe, MP.MP_BASE_COLOR), (nrm, MP.MP_NORMAL), (ao, MP.MP_AMBIENT_OCCLUSION), (brau, MP.MP_ROUGHNESS)):
    mel.connect_material_property(q, "", ziel)
mel.recompile_material(er); eal.save_loaded_asset(er)
for i in range(1, 7):
    nr = f"{i:02d}"
    st_, ho_, ma_ = tex("Dungeonwand", nr, "Erinnerung"), tex("Erinnerung_Holz", nr, "Erinnerung"), tex("Erinnerung_Marmor", nr, "Erinnerung")
    texs = {}
    for pr, t_ in (("Stein_", st_), ("Holz_", ho_), ("Marmor_", ma_)):
        for art in ("BaseColor", "Normal", "ORM"):
            texs[pr + art] = t_.get(art)
    instanz(f"MI_Erinnerung_Epochen_V{nr}", f"{ZIEL}/Materialien/Erinnerung_Epochen", er, texs)

# --- 6c. Mana-Fristanzeige am Portal (Decal: Frist 1 = viel Zeit, 0 = Ausbruch)
fm = importiere(os.path.join(QUELLE, "Decals", "T_Fristring_Maske.png"), f"{ZIEL}/Decals/Texturen")
if fm:
    fm[0].set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    fm[0].set_editor_property("srgb", False)
    fm[0].set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
fr = neues_material("M_Portal_Fristring", f"{ZIEL}/Decals")
fr.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
fr.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
f_s = sampler(fr, "FristMaske", -900, 0, ST.SAMPLERTYPE_MASKS, fm[0] if fm else None)
frist = skalar(fr, "Frist", 1.0, -900, 300)
f_l = skalar(fr, "Leuchtstaerke", 10.0, -900, 400)
f_em = custom(fr, "float an = (M.g <= Frist) ? 1.0 : 0.12;\n"
                  "float3 c = Frist > 0.5 ? lerp(float3(1.0, 0.36, 0.02), float3(0.04, 0.62, 1.0), (Frist - 0.5) * 2.0)\n"
                  "                       : lerp(float3(1.0, 0.03, 0.01), float3(1.0, 0.36, 0.02), Frist * 2.0);\n"
                  "return c * M.r * an * L;",
              ["M", "Frist", "L"], unreal.CustomMaterialOutputType.CMOT_FLOAT3, -550, 100)
mel.connect_material_expressions(f_s, "RGB", f_em, "M"); mel.connect_material_expressions(frist, "", f_em, "Frist")
mel.connect_material_expressions(f_l, "", f_em, "L")
f_op = custom(fr, "return saturate(M.r * 1.5);", ["M"], unreal.CustomMaterialOutputType.CMOT_FLOAT1, -550, 300)
mel.connect_material_expressions(f_s, "RGB", f_op, "M")
schwarz = knoten(fr, unreal.MaterialExpressionConstant3Vector, -550, 450)
mel.connect_material_property(schwarz, "", MP.MP_BASE_COLOR)
mel.connect_material_property(f_em, "", MP.MP_EMISSIVE_COLOR)
mel.connect_material_property(f_op, "", MP.MP_OPACITY)
mel.recompile_material(fr); eal.save_loaded_asset(fr)

eal.save_directory(ZIEL, only_if_is_dirty=True, recursive=True)
unreal.log("Velmora Dungeon: Import fertig")
