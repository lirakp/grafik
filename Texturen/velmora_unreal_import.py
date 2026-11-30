"""
Velmora – Texturen automatisch in Unreal Engine 5 importieren.

So benutzt du das Skript:
  1. Entpacke den Ordner Velmora_Texturen irgendwo auf deinem PC.
  2. Unreal: Edit > Plugins > "Python Editor Script Plugin" aktivieren, Editor neu starten.
  3. Tools > Execute Python Script... > diese Datei auswählen.

Was passiert:
  - Alle Texturen landen unter /Game/Velmora/Texturen/<Material>/<Zustand>
    mit den richtigen Einstellungen (Normal Map, ORM ohne sRGB usw.).
  - Ein Master-Material M_Velmora_Master wird gebaut, mit Reglern für
    Kachelung, Blutmond-Stärke (0 = normal, 1 = Blutmond) und Puls-Tempo.
  - Pro Material und Zustand entsteht eine Material-Instanz (MI_...),
    dazu je Material eine Instanz "Dynamisch", die per Regler von Intakt
    zu Blutmond überblendet.
"""
import os
import unreal

QUELLE = os.path.dirname(os.path.abspath(__file__))
ZIEL_TEX = "/Game/Velmora/Texturen"
ZIEL_MAT = "/Game/Velmora/Materialien"
ZUSTAENDE = ["Intakt", "Verfallen", "Blutmond", "Erstarrt"]

tools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


# ------------------------------------------------------------ 1. Import
def importiere(datei, ziel):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", datei)
    task.set_editor_property("destination_path", ziel)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", False)
    tools.import_asset_tasks([task])
    pfade = task.get_editor_property("imported_object_paths")
    return unreal.load_asset(pfade[0]) if pfade else None


def einstellen(tex, art):
    if art == "Normal":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property("srgb", False)
    elif art == "ORM":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        tex.set_editor_property("srgb", False)
    elif art == "Height":
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_GRAYSCALE)
        tex.set_editor_property("srgb", False)


texturen = {}  # (material, zustand, art) -> Texture2D
materialien = sorted(d for d in os.listdir(QUELLE) if os.path.isdir(os.path.join(QUELLE, d)))
with unreal.ScopedSlowTask(len(materialien) * 4, "Velmora-Texturen importieren") as fortschritt:
    fortschritt.make_dialog(True)
    for mat in materialien:
        for z in ZUSTAENDE:
            fortschritt.enter_progress_frame(1, f"{mat} – {z}")
            ordner = os.path.join(QUELLE, mat, z)
            if not os.path.isdir(ordner):
                continue
            for datei in sorted(os.listdir(ordner)):
                if not datei.endswith(".png"):
                    continue
                art = datei[:-4].split("_")[-1]  # BaseColor, Normal, ORM, Height, Emissive
                tex = importiere(os.path.join(ordner, datei), f"{ZIEL_TEX}/{mat}/{z}")
                if tex:
                    einstellen(tex, art)
                    texturen[(mat, z, art)] = tex

unreal.log(f"Velmora: {len(texturen)} Texturen importiert")


# ------------------------------------------------------------ 2. Master-Material
def knoten(mat, klasse, x, y):
    return mel.create_material_expression(mat, klasse, x, y)


def sampler(mat, name, x, y, typ, standard):
    s = knoten(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y)
    s.set_editor_property("parameter_name", name)
    s.set_editor_property("sampler_type", typ)
    s.set_editor_property("texture", standard)
    return s


def skalar(mat, name, wert, x, y):
    p = knoten(mat, unreal.MaterialExpressionScalarParameter, x, y)
    p.set_editor_property("parameter_name", name)
    p.set_editor_property("default_value", wert)
    return p


def lerp(mat, a, a_pin, b, b_pin, alpha, x, y):
    l = knoten(mat, unreal.MaterialExpressionLinearInterpolate, x, y)
    mel.connect_material_expressions(a, a_pin, l, "A")
    mel.connect_material_expressions(b, b_pin, l, "B")
    mel.connect_material_expressions(alpha, "", l, "Alpha")
    return l


erstes = materialien[0]
beispiel_blut_emissive = next(v for (m, z, a), v in texturen.items() if a == "Emissive")
master_pfad = f"{ZIEL_MAT}/M_Velmora_Master"
if eal.does_asset_exist(master_pfad):
    eal.delete_asset(master_pfad)
master = tools.create_asset("M_Velmora_Master", ZIEL_MAT, unreal.Material, unreal.MaterialFactoryNew())

ST = unreal.MaterialSamplerType
# Kachelung
uv = knoten(master, unreal.MaterialExpressionTextureCoordinate, -1600, 0)
kachel = skalar(master, "Kachelung", 1.0, -1600, 120)
uvmul = knoten(master, unreal.MaterialExpressionMultiply, -1400, 40)
mel.connect_material_expressions(uv, "", uvmul, "A")
mel.connect_material_expressions(kachel, "", uvmul, "B")

# Set A = Grundzustand, Set B = Blutmond
a_col = sampler(master, "BaseColor", -1100, -400, ST.SAMPLERTYPE_COLOR, texturen[(erstes, "Intakt", "BaseColor")])
a_nrm = sampler(master, "Normal", -1100, -100, ST.SAMPLERTYPE_NORMAL, texturen[(erstes, "Intakt", "Normal")])
a_orm = sampler(master, "ORM", -1100, 200, ST.SAMPLERTYPE_MASKS, texturen[(erstes, "Intakt", "ORM")])
b_col = sampler(master, "Blut_BaseColor", -1100, 500, ST.SAMPLERTYPE_COLOR, texturen[(erstes, "Blutmond", "BaseColor")])
b_nrm = sampler(master, "Blut_Normal", -1100, 800, ST.SAMPLERTYPE_NORMAL, texturen[(erstes, "Blutmond", "Normal")])
b_orm = sampler(master, "Blut_ORM", -1100, 1100, ST.SAMPLERTYPE_MASKS, texturen[(erstes, "Blutmond", "ORM")])
b_emi = sampler(master, "Blut_Emissive", -1100, 1400, ST.SAMPLERTYPE_COLOR, beispiel_blut_emissive)
for s in (a_col, a_nrm, a_orm, b_col, b_nrm, b_orm, b_emi):
    mel.connect_material_expressions(uvmul, "", s, "UVs")

blut = skalar(master, "BlutmondStaerke", 0.0, -700, 1700)

col = lerp(master, a_col, "RGB", b_col, "RGB", blut, -400, -300)
nrm = lerp(master, a_nrm, "RGB", b_nrm, "RGB", blut, -400, -50)
ao = lerp(master, a_orm, "R", b_orm, "R", blut, -400, 200)
rau = lerp(master, a_orm, "G", b_orm, "G", blut, -400, 400)
met = lerp(master, a_orm, "B", b_orm, "B", blut, -400, 600)

# Leuchtende Adern mit Puls: Emissive * Blutmond * Stärke * (0.6 + 0.4 * sin(Zeit * Tempo))
zeit = knoten(master, unreal.MaterialExpressionTime, -900, 1900)
tempo = skalar(master, "PulsTempo", 1.5, -900, 2000)
zt = knoten(master, unreal.MaterialExpressionMultiply, -700, 1900)
mel.connect_material_expressions(zeit, "", zt, "A")
mel.connect_material_expressions(tempo, "", zt, "B")
sinus = knoten(master, unreal.MaterialExpressionSine, -550, 1900)
mel.connect_material_expressions(zt, "", sinus, "")
s04 = knoten(master, unreal.MaterialExpressionMultiply, -400, 1900)
s04.set_editor_property("const_b", 0.4)
mel.connect_material_expressions(sinus, "", s04, "A")
puls = knoten(master, unreal.MaterialExpressionAdd, -250, 1900)
puls.set_editor_property("const_b", 0.6)
mel.connect_material_expressions(s04, "", puls, "A")
staerke = skalar(master, "LeuchtStaerke", 8.0, -400, 1600)
e1 = knoten(master, unreal.MaterialExpressionMultiply, -250, 1450)
mel.connect_material_expressions(b_emi, "RGB", e1, "A")
mel.connect_material_expressions(blut, "", e1, "B")
e2 = knoten(master, unreal.MaterialExpressionMultiply, -100, 1500)
mel.connect_material_expressions(e1, "", e2, "A")
mel.connect_material_expressions(staerke, "", e2, "B")
e3 = knoten(master, unreal.MaterialExpressionMultiply, 50, 1600)
mel.connect_material_expressions(e2, "", e3, "A")
mel.connect_material_expressions(puls, "", e3, "B")

MP = unreal.MaterialProperty
mel.connect_material_property(col, "", MP.MP_BASE_COLOR)
mel.connect_material_property(nrm, "", MP.MP_NORMAL)
mel.connect_material_property(ao, "", MP.MP_AMBIENT_OCCLUSION)
mel.connect_material_property(rau, "", MP.MP_ROUGHNESS)
mel.connect_material_property(met, "", MP.MP_METALLIC)
mel.connect_material_property(e3, "", MP.MP_EMISSIVE_COLOR)
mel.recompile_material(master)
eal.save_loaded_asset(master)


# ------------------------------------------------------------ 3. Material-Instanzen
def instanz(name, ordner, basis_z, blut_z, blut_wert, leucht):
    pfad = f"{ordner}/{name}"
    if eal.does_asset_exist(pfad):
        eal.delete_asset(pfad)
    mi = tools.create_asset(name, ordner, unreal.MaterialInstanceConstant,
                            unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, master)
    for param, art in (("BaseColor", "BaseColor"), ("Normal", "Normal"), ("ORM", "ORM")):
        t = texturen.get((mat, basis_z, art))
        if t:
            mel.set_material_instance_texture_parameter_value(mi, param, t)
    for param, art in (("Blut_BaseColor", "BaseColor"), ("Blut_Normal", "Normal"),
                       ("Blut_ORM", "ORM"), ("Blut_Emissive", "Emissive")):
        t = texturen.get((mat, blut_z, art))
        if t:
            mel.set_material_instance_texture_parameter_value(mi, param, t)
    mel.set_material_instance_scalar_parameter_value(mi, "BlutmondStaerke", blut_wert)
    mel.set_material_instance_scalar_parameter_value(mi, "LeuchtStaerke", leucht)
    eal.save_loaded_asset(mi)


for mat in materialien:
    ordner = f"{ZIEL_MAT}/{mat}"
    for z in ZUSTAENDE:
        if z == "Blutmond":
            instanz(f"MI_{mat}_Blutmond", ordner, "Intakt", "Blutmond", 1.0, 8.0)
        else:
            instanz(f"MI_{mat}_{z}", ordner, z, "Blutmond", 0.0, 0.0)
    # überblendbar: BlutmondStaerke im Spiel per Blueprint oder Parameter Collection steuern
    instanz(f"MI_{mat}_Dynamisch", ordner, "Intakt", "Blutmond", 0.0, 8.0)

eal.save_directory("/Game/Velmora", only_if_is_dirty=True, recursive=True)
unreal.log("Velmora: Master-Material und Instanzen fertig")
