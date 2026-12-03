"""
Velmora – Monster in Unreal Engine 5 importieren.

So benutzt du das Skript:
  1. Ordner "Monster" aus dem Repository grafik auf den PC holen (mit Git LFS).
  2. Unreal: Edit > Plugins > "Python Editor Script Plugin" aktivieren, Editor neu starten.
  3. Tools > Execute Python Script... > diese Datei wählen.

Pro Monster entsteht unter /Game/Velmora/Monster/Rang_X/<Name>:
  SK_<Name>               Skelett-Mesh (mit Material und Texturen)
  SK_<Name>_Skeleton      Skelett
  A_<Name>_Idle, _Gehen, _Rennen, _Angriff, _Treffer, _Tod, ...   Animationen auf diesem Skelett
Monster ohne Gerüst (z. B. Graswolf) werden als normales Modell importiert.

Hinweis: Das Skript schaltet für den Import den älteren FBX-Importer ein, weil nur dieser
Animationen direkt auf ein vorhandenes Skelett legen kann (ohne die Figur jedes Mal neu
zu importieren). Danach wird die Einstellung wieder zurückgesetzt.
"""
import os
import unreal

QUELLE = os.path.dirname(os.path.abspath(__file__))
ZIEL = "/Game/Velmora/Monster"
tools = unreal.AssetToolsHelpers.get_asset_tools()
eal = unreal.EditorAssetLibrary

unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX False")


def fbx_task(datei, ziel, ui):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", datei)
    t.set_editor_property("destination_path", ziel)
    t.set_editor_property("automated", True)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("save", True)
    t.set_editor_property("options", ui)
    tools.import_asset_tasks([t])
    return [unreal.load_asset(p) for p in t.get_editor_property("imported_object_paths")]


def mesh_ui():
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", True)
    ui.set_editor_property("import_as_skeletal", True)
    ui.set_editor_property("import_animations", False)
    ui.set_editor_property("import_materials", True)
    ui.set_editor_property("import_textures", True)
    ui.set_editor_property("create_physics_asset", True)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
    return ui


def anim_ui(skelett):
    ui = unreal.FbxImportUI()
    ui.set_editor_property("import_mesh", False)
    ui.set_editor_property("import_as_skeletal", True)
    ui.set_editor_property("import_animations", True)
    ui.set_editor_property("import_materials", False)
    ui.set_editor_property("import_textures", False)
    ui.set_editor_property("skeleton", skelett)
    ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_ANIMATION)
    ad = ui.get_editor_property("anim_sequence_import_data")
    ad.set_editor_property("animation_length", unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME)
    return ui


def glb_task(datei, ziel):
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", datei)
    t.set_editor_property("destination_path", ziel)
    t.set_editor_property("automated", True)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("save", True)
    tools.import_asset_tasks([t])


anzahl = 0
for rang in sorted(os.listdir(QUELLE)):
    rpfad = os.path.join(QUELLE, rang)
    if not (os.path.isdir(rpfad) and rang.startswith("Rang_")):
        continue
    for name in sorted(os.listdir(rpfad)):
        mpfad = os.path.join(rpfad, name)
        if not os.path.isdir(mpfad):
            continue
        ziel = f"{ZIEL}/{rang}/{name}"
        sk = os.path.join(mpfad, f"SK_{name}.fbx")
        if not os.path.exists(sk):
            glb = os.path.join(mpfad, f"SM_{name}.glb")
            if os.path.exists(glb):
                glb_task(glb, ziel)
                anzahl += 1
            continue
        objs = fbx_task(sk, ziel, mesh_ui())
        mesh = next((o for o in objs if isinstance(o, unreal.SkeletalMesh)), None)
        if not mesh:
            unreal.log_warning(f"Velmora Monster: {name} – Skelett-Mesh nicht importiert")
            continue
        skelett = mesh.get_editor_property("skeleton")
        for f in sorted(os.listdir(mpfad)):
            if f.startswith("A_") and f.endswith(".fbx"):
                for o in fbx_task(os.path.join(mpfad, f), f"{ziel}/Animationen", anim_ui(skelett)):
                    if isinstance(o, unreal.AnimSequence):
                        neu = f"{ziel}/Animationen/{f[:-4]}"
                        if o.get_path_name().split(".")[0] != neu:
                            eal.rename_asset(o.get_path_name().split(".")[0], neu)
        anzahl += 1
        unreal.log(f"Velmora Monster: {name} importiert")

unreal.SystemLibrary.execute_console_command(None, "Interchange.FeatureFlags.Import.FBX True")
eal.save_directory(ZIEL, only_if_is_dirty=True, recursive=True)
unreal.log(f"Velmora Monster: {anzahl} Monster fertig")
