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
        if isinstance(o, unreal.StaticMesh):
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


ADDITIV = {"Fackelfeuer", "Sporen", "Erinnerungsfetzen", "Kern_zerspringt", "Staub"}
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

eal.save_directory(ZIEL, only_if_is_dirty=True, recursive=True)
unreal.log("Velmora Dungeon: Import fertig")
