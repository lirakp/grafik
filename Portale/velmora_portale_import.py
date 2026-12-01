"""
Velmora – Dungeon-Portale (Physisch, Dorn, Blut) in Unreal Engine 5 importieren.

So benutzt du das Skript:
  1. Ordner "Portale" aus dem Repository grafik auf den PC holen (mit Git LFS).
  2. Unreal: Edit > Plugins > "Python Editor Script Plugin" aktivieren, Editor neu starten.
  3. Ein Level öffnen, dann Tools > Execute Python Script... > diese Datei wählen.

Was passiert:
  - Steinrahmen (GLB) werden importiert, Nanite wird eingeschaltet.
  - Wirbel-Flipbooks werden importiert.
  - Material M_Portal_Wirbel mit Reglern:
        Oeffnung     0 = zu, 1 = ganz offen (für die Öffnen/Schließen-Animation)
        Durchgang    0..1, kurzes Aufleuchten, wenn jemand hindurchgeht
        Tempo        Geschwindigkeit des Wirbels
        Leuchtstaerke
  - Instanzen MI_Portal_Physisch, MI_Portal_Dorn, MI_Portal_Blut.
  - Im offenen Level werden die drei Portale nebeneinander aufgebaut
    (Rahmen + Wirbelscheibe + farbiges Licht), damit du sie sofort siehst.
"""
import os
import unreal

QUELLE = os.path.dirname(os.path.abspath(__file__))
ZIEL = "/Game/Velmora/Portale"
TYPEN = {
    # Typ: Lichtfarbe, Position der Scheibe relativ zum Rahmen (cm), Größe der Scheibe (cm)
    "Physisch": dict(licht=(0.35, 0.75, 0.9), mitte_z=None, breite=None, hoehe=None),
    "Dorn": dict(licht=(0.55, 0.85, 0.25), mitte_z=None, breite=None, hoehe=None),
    "Blut": dict(licht=(0.9, 0.15, 0.12), mitte_z=None, breite=None, hoehe=None),
}
FRAMES = 64

tools = unreal.AssetToolsHelpers.get_asset_tools()
mel = unreal.MaterialEditingLibrary
eal = unreal.EditorAssetLibrary


def importiere(datei, ziel):
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", datei)
    task.set_editor_property("destination_path", ziel)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    tools.import_asset_tasks([task])
    pfade = list(task.get_editor_property("imported_object_paths"))
    return [unreal.load_asset(p) for p in pfade]


# ------------------------------------------------------------ 1. Import
rahmen, flipbooks = {}, {}
for typ in TYPEN:
    tex = importiere(os.path.join(QUELLE, "Wirbel", f"T_Portal_{typ}_Flipbook.png"), f"{ZIEL}/Wirbel")
    if tex:
        t = tex[0]
        t.set_editor_property("mip_gen_settings", unreal.TextureMipGenSettings.TMGS_NO_MIPMAPS)
        t.set_editor_property("lod_group", unreal.TextureGroup.TEXTUREGROUP_EFFECTS)
        flipbooks[typ] = t
    objs = importiere(os.path.join(QUELLE, "Rahmen", f"SM_Portal_{typ}.glb"), f"{ZIEL}/Rahmen/{typ}")
    mesh = next((o for o in objs if isinstance(o, unreal.StaticMesh)), None)
    if mesh:
        ns = mesh.get_editor_property("nanite_settings")
        ns.set_editor_property("enabled", True)
        mesh.set_editor_property("nanite_settings", ns)
        eal.save_loaded_asset(mesh)
        rahmen[typ] = mesh
unreal.log(f"Velmora Portale: {len(rahmen)} Rahmen, {len(flipbooks)} Wirbel importiert")


# ------------------------------------------------------------ 2. Material
def knoten(mat, klasse, x, y):
    return mel.create_material_expression(mat, klasse, x, y)


def skalar(mat, name, wert, x, y):
    p = knoten(mat, unreal.MaterialExpressionScalarParameter, x, y)
    p.set_editor_property("parameter_name", name)
    p.set_editor_property("default_value", wert)
    return p


def custom(mat, code, eingaenge, ausgabe, x, y, beschreibung):
    c = knoten(mat, unreal.MaterialExpressionCustom, x, y)
    c.set_editor_property("code", code)
    c.set_editor_property("output_type", ausgabe)
    c.set_editor_property("description", beschreibung)
    ins = []
    for n in eingaenge:
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", n)
        ins.append(ci)
    c.set_editor_property("inputs", ins)
    return c


pfad = f"{ZIEL}/M_Portal_Wirbel"
if eal.does_asset_exist(pfad):
    eal.delete_asset(pfad)
mat = tools.create_asset("M_Portal_Wirbel", ZIEL, unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
mat.set_editor_property("two_sided", True)

uv = knoten(mat, unreal.MaterialExpressionTextureCoordinate, -1400, 0)
zeit = knoten(mat, unreal.MaterialExpressionTime, -1400, 120)
tempo = skalar(mat, "Tempo", 0.39, -1400, 220)        # 64 Bilder in ca. 2,6 s
oeff = skalar(mat, "Oeffnung", 1.0, -1400, 320)
durch = skalar(mat, "Durchgang", 0.0, -1400, 420)
leucht = skalar(mat, "Leuchtstaerke", 4.0, -1400, 520)

# Flipbook-Koordinaten: richtiges Bild wählen und beim Öffnen vom Mittelpunkt aus aufziehen
fb_uv = custom(mat,
               "float o = max(Oeffnung, 0.001);\n"
               "float2 c = (UV - 0.5) / float2(o, 0.35 + 0.65 * o) + 0.5;\n"
               "float f = floor(frac(Zeit * Tempo) * %d.0);\n"
               "float2 zelle = float2(fmod(f, 8.0), floor(f / 8.0));\n"
               "return (saturate(c) + zelle) / 8.0;" % FRAMES,
               ["UV", "Zeit", "Tempo", "Oeffnung"], unreal.CustomMaterialOutputType.CMOT_FLOAT2,
               -1000, 100, "Flipbook-UV")
innen = custom(mat,
               "float o = max(Oeffnung, 0.001);\n"
               "float2 c = (UV - 0.5) / float2(o, 0.35 + 0.65 * o) + 0.5;\n"
               "return all(c >= 0.0) && all(c <= 1.0) ? saturate(Oeffnung * 20.0) : 0.0;",
               ["UV", "Oeffnung"], unreal.CustomMaterialOutputType.CMOT_FLOAT1,
               -1000, 350, "Maske")
for c, pins in ((fb_uv, (("UV", uv), ("Zeit", zeit), ("Tempo", tempo), ("Oeffnung", oeff))),
                (innen, (("UV", uv), ("Oeffnung", oeff)))):
    for pin, quelle in pins:
        mel.connect_material_expressions(quelle, "", c, pin)

tex = knoten(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 100)
tex.set_editor_property("parameter_name", "Wirbel")
tex.set_editor_property("texture", flipbooks.get("Physisch"))
mel.connect_material_expressions(fb_uv, "", tex, "UVs")

# Emissive = Farbe * Leuchtstärke * (1 + 2 * Durchgang)
d2 = knoten(mat, unreal.MaterialExpressionMultiply, -700, 450)
d2.set_editor_property("const_b", 2.0)
mel.connect_material_expressions(durch, "", d2, "A")
d3 = knoten(mat, unreal.MaterialExpressionAdd, -550, 450)
d3.set_editor_property("const_b", 1.0)
mel.connect_material_expressions(d2, "", d3, "A")
e1 = knoten(mat, unreal.MaterialExpressionMultiply, -400, 100)
mel.connect_material_expressions(tex, "RGB", e1, "A")
mel.connect_material_expressions(leucht, "", e1, "B")
e2 = knoten(mat, unreal.MaterialExpressionMultiply, -250, 150)
mel.connect_material_expressions(e1, "", e2, "A")
mel.connect_material_expressions(d3, "", e2, "B")
# Opacity = Alpha * Maske, beim Durchgang etwas dichter
o1 = knoten(mat, unreal.MaterialExpressionMultiply, -400, 300)
mel.connect_material_expressions(tex, "A", o1, "A")
mel.connect_material_expressions(innen, "", o1, "B")
o2 = knoten(mat, unreal.MaterialExpressionLinearInterpolate, -250, 330)
mel.connect_material_expressions(o1, "", o2, "A")
mel.connect_material_expressions(innen, "", o2, "B")
d4 = knoten(mat, unreal.MaterialExpressionMultiply, -400, 500)
d4.set_editor_property("const_b", 0.5)
mel.connect_material_expressions(durch, "", d4, "A")
mel.connect_material_expressions(d4, "", o2, "Alpha")

MP = unreal.MaterialProperty
mel.connect_material_property(e2, "", MP.MP_EMISSIVE_COLOR)
mel.connect_material_property(o2, "", MP.MP_OPACITY)
mel.recompile_material(mat)
eal.save_loaded_asset(mat)

instanzen = {}
for typ in TYPEN:
    name = f"MI_Portal_{typ}"
    p = f"{ZIEL}/{name}"
    if eal.does_asset_exist(p):
        eal.delete_asset(p)
    mi = tools.create_asset(name, ZIEL, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    mel.set_material_instance_parent(mi, mat)
    if typ in flipbooks:
        mel.set_material_instance_texture_parameter_value(mi, "Wirbel", flipbooks[typ])
    # Blut wirbelt zäher, Dorn unruhiger
    mel.set_material_instance_scalar_parameter_value(mi, "Tempo", {"Physisch": 0.39, "Dorn": 0.5, "Blut": 0.28}[typ])
    eal.save_loaded_asset(mi)
    instanzen[typ] = mi


# ------------------------------------------------------------ 3. Beispielaufbau im Level
actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
ebene = unreal.load_asset("/Engine/BasicShapes/Plane")
for i, typ in enumerate(TYPEN):
    x = i * 600.0
    mesh = rahmen.get(typ)
    if mesh:
        a = actors.spawn_actor_from_object(mesh, unreal.Vector(x, 0, 0), unreal.Rotator(0, 0, 0))
        a.set_actor_label(f"Portal_{typ}_Rahmen")
        b = mesh.get_bounds()
        ext = b.box_extent
        mitte = b.origin
        # die dünne Seite des Rahmens ist die Blickrichtung
        quer_x = ext.y < ext.x
        breite = 2 * (ext.x if quer_x else ext.y)
        hoehe = 2 * ext.z
    else:
        mitte, breite, hoehe, quer_x = unreal.Vector(0, 0, 150), 300.0, 400.0, True
    # Scheibe: ca. 55 % der Rahmenbreite, 62 % der Rahmenhöhe, aufrecht in der Mitte
    sb, sh = breite * 0.55, hoehe * 0.62
    s = actors.spawn_actor_from_object(ebene, unreal.Vector(x + mitte.x, mitte.y, mitte.z + hoehe * 0.05),
                                       unreal.Rotator(roll=90, pitch=0, yaw=0 if quer_x else 90))
    s.set_actor_label(f"Portal_{typ}_Wirbel")
    s.set_actor_scale3d(unreal.Vector(sb / 100.0, sh / 100.0, 1))
    s.static_mesh_component.set_material(0, instanzen[typ])
    s.static_mesh_component.set_editor_property("cast_shadow", False)
    vorne = unreal.Vector(0, -80, 0) if quer_x else unreal.Vector(-80, 0, 0)
    l = actors.spawn_actor_from_class(unreal.PointLight, unreal.Vector(x + mitte.x + vorne.x, mitte.y + vorne.y, mitte.z))
    l.set_actor_label(f"Portal_{typ}_Licht")
    lc = l.point_light_component
    r, g, bl = TYPEN[typ]["licht"]
    lc.set_light_color(unreal.LinearColor(r, g, bl, 1))
    lc.set_intensity(8000)
    lc.set_attenuation_radius(800)

unreal.log("Velmora Portale: fertig. Größe der Wirbelscheibe bei Bedarf im Level anpassen.")
