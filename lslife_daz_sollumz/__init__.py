# SPDX-License-Identifier: GPL-3.0-or-later
"""LS Life - DAZ to Sollumz: static prop converter for GTA V Legacy/FiveM."""
bl_info = {
    "name": "LS Life - DAZ to Sollumz",
    "author": "LS Life",
    "version": (5, 1, 3),  # Layered DAZ surface compatibility
    "blender": (4, 3, 0),
    "location": "View3D > Sidebar > LS Life",
    "description": "Conversion DAZ vers Sollumz : DDS, shaders, statues, baking et options LOD/collision",
    "category": "Object",
}

import bpy
import traceback
import importlib
import sys
from pathlib import Path
from bpy.props import BoolProperty, EnumProperty, FloatProperty, IntProperty, PointerProperty, StringProperty
# Blender reloads the package entry point when a ZIP is overwritten, but
# leaves previously imported submodules cached in sys.modules (even after
# addon_disable). Reload dependencies first, then the conversion engine;
# this also repairs a fresh parent import with stale cached submodules.
def _load_components():
    importlib.invalidate_caches()
    for name in ("baking", "geometry", "selection", "surface", "advanced", "core"):
        qualified = f"{__name__}.{name}"
        cached = sys.modules.get(qualified)
        module = importlib.reload(cached) if cached is not None else importlib.import_module("." + name, __name__)
        globals()[name] = module


_load_components()


def _engine_error():
    version = getattr(core, "ENGINE_VERSION", None)
    if version != bl_info["version"]:
        return ("Moteur de conversion d'une ancienne version encore en mémoire. "
                "Fermer complètement Blender puis le relancer après la mise à jour.")
    return None


class LSLIFE_PG_settings(bpy.types.PropertyGroup):
    prop_name: StringProperty(name="Drawable Name",description="Vide : nom du mesh, de l'armature ou du groupe actif (préfixé lslife_prop_ si nécessaire)")
    material_prefix: StringProperty(name="Material Prefix",description="Vide : déduit automatiquement du nom du prop")
    output_dir: StringProperty(name="Output Directory",subtype='DIR_PATH',default=r"E:\Blender\DAZ_Sollumz")
    texconv: StringProperty(name="texconv.exe",subtype='FILE_PATH',default=r"C:\Tools\DirectXTex\texconv.exe")
    daz_root: StringProperty(name="DAZ Texture Library",subtype='DIR_PATH',
        default=r"E:\Daz3D\Applications\Data\DAZ 3D\My DAZ 3D Library\Runtime\Textures")
    resolution: EnumProperty(name="Maximum Resolution",items=[("256","256 px",""),("512","512 px",""),("1024","1024 px","Recommandé")],default="1024")
    dds_mode: EnumProperty(name="DDS Format",items=[("BC","BC1 / BC3","Compressé, recommandé"),("LOSSLESS_8BIT","RGBA 32-bit","Plus lourd ; quantification 8 bits")],default="BC")
    embed: BoolProperty(name="Embedded Textures",description="Sinon YTD externe à créer puis associer au YTYP",default=True)
    hide_originals: BoolProperty(name="Hide Original Objects",default=True)
    interior: BoolProperty(name="Interior Prop",description="Vert pour l'attribut Color 1 généré",default=True)
    auto_bake: BoolProperty(name="Automatic Baking",description="Cycles sur copies temporaires, UV existantes requises",default=True)
    bake_samples: IntProperty(name="Bake Samples",default=8,min=1,max=128)
    emission: BoolProperty(name="Convert Emission",description="Génère un DDS émissif ; intégré seulement si un shader compatible est trouvé",default=True)
    ao: BoolProperty(name="Multiply AO into Diffuse",description="Applique l'AO nommée dans la couleur (peut assombrir le rendu)",default=False)
    glass: BoolProperty(name="Approximate Glass by Alpha",description="Approximation transparente, sans réfraction physique",default=False)
    alpha_mode: EnumProperty(name="Transparency",items=[("AUTO","Auto","Détection du canal alpha"),("OPAQUE","Opaque","Ignore la transparence"),("ALPHA","Alpha Blend","Transparence progressive"),("CUTOUT","Cutout","Découpe nette")],default="AUTO")
    auto_cutout: BoolProperty(name="Detect Binary Cutout",description="Masques quasi binaires automatiquement en cutout",default=True)
    metal_correction: FloatProperty(name="Metal Diffuse Compensation",default=.85,min=0,max=1,subtype='FACTOR')
    combine_height: BoolProperty(name="Combine Height + Normal",description="Approximation du relief; désactivée pour conserver la normale DAZ",default=False)
    height_strength: FloatProperty(name="Height Strength",default=2,min=0,max=20)
    flip_green: BoolProperty(name="Flip Normal Green",default=False)
    dedup_dds: BoolProperty(name="Reuse Identical DDS",description="Réutilise les fichiers strictement identiques dans cette conversion",default=True)
    dedup_mats: BoolProperty(name="Reuse Equivalent Materials",description="Même images/paramètres, noms différents; conserve les slots",default=False)
    freeze_modifiers: BoolProperty(name="Freeze Evaluated Mesh",description="Pour les meshes sélectionnés seuls. Armatures/groupes figés automatiquement sans modifier les sources",default=False)
    lods: BoolProperty(name="Generate Medium / Low LOD",description="Décimation sur copies distinctes du High",default=False)
    medium: FloatProperty(name="Medium Ratio",default=.5,min=.05,max=.99,subtype='FACTOR')
    low: FloatProperty(name="Low Ratio",default=.2,min=.01,max=.98,subtype='FACTOR')
    collision: BoolProperty(name="Generate Box Collisions",description="Bounding boxes approximatives avec API Sollumz, à vérifier en jeu",default=False)
    last_folder: StringProperty(name="Last Output",subtype='DIR_PATH',options={'HIDDEN'})
    last_report: StringProperty(name="Last Report",subtype='FILE_PATH',options={'HIDDEN'})
    last_status: StringProperty(name="Status",options={'HIDDEN'})


def bind_settings(s):
    """Apply UI settings to core; all state is per scene/run."""
    core.PROP_NAME=s.prop_name.strip()
    core.MATERIAL_PREFIX=s.material_prefix.strip()
    core.OUTPUT_ROOT=Path(bpy.path.abspath(s.output_dir))
    core.TEXCONV=Path(bpy.path.abspath(s.texconv))
    core.DAZ_TEXTURE_ROOTS=[Path(bpy.path.abspath(s.daz_root))] if s.daz_root else []
    core.MAX_TEXTURE_SIZE=int(s.resolution)
    core.BAKE_SIZE=core.MAX_TEXTURE_SIZE
    core.DDS_MODE=s.dds_mode
    core.EMBED_TEXTURES=s.embed
    core.HIDE_ORIGINALS=s.hide_originals
    core.INTERIOR_PROP=s.interior
    core.AUTO_BAKE=s.auto_bake
    core.BAKE_SAMPLES=s.bake_samples
    core.CONVERT_EMISSION=s.emission
    core.APPLY_AO=s.ao
    core.GLASS_APPROX=s.glass
    core.ALPHA_MODE=s.alpha_mode
    core.AUTO_CUTOUT=s.auto_cutout
    core.METAL_DIFFUSE_COMPENSATION=s.metal_correction
    core.HEIGHT_WITH_NORMAL=s.combine_height
    core.HEIGHT_STRENGTH=s.height_strength
    core.FLIP_NORMAL_GREEN=s.flip_green
    core.DEDUP_DDS=s.dedup_dds
    core.DEDUP_MATS=s.dedup_mats
    core.FREEZE_MODIFIERS=s.freeze_modifiers
    core.GEN_LODS=s.lods
    core.MEDIUM_RATIO=s.medium
    core.LOW_RATIO=s.low
    core.GEN_COLLISION=s.collision
    core.ALLOW_APPROX_COMPLEX=False


def selected_sources(context):
    return selection.collect(context).meshes


class LSLIFE_OT_analyze(bpy.types.Operator):
    bl_idname="lslife_daz.analyze"
    bl_label="Analyze Selection"
    bl_description="Diagnostic en lecture seule, sans baking ni création de Drawable"

    def execute(self,context):
        s=context.scene.lslife_daz_settings
        if error := _engine_error():
            s.last_status=error
            self.report({'ERROR'},error)
            return {'CANCELLED'}
        bind_settings(s)
        sources=selection.collect(context)
        meshes=sources.meshes
        if not meshes:
            self.report({'WARNING'},"Sélectionner un mesh, une armature ou un groupe DAZ.")
            return {'CANCELLED'}
        lines=["LS Life V5.1.3 — Analyse (lecture seule)"]
        if sources.statue:
            lines.append("Mode Statue / Groupe : pose actuelle et modifiers visibles figés sur copies séparées.")
            lines.extend(f"  Ignoré : {name} ({reason})" for name,reason in sources.skipped)
        errors=[]
        try: core.find_api()
        except Exception as e: errors.append(str(e))
        if not core.TEXCONV.is_file(): errors.append("texconv.exe introuvable : "+str(core.TEXCONV))
        if s.lods and s.low>=s.medium: errors.append("Low Ratio doit être inférieur à Medium Ratio.")
        mats=set(); images=set()
        for o in meshes:
            lines.append(f"{o.name}: {len(o.data.vertices)} vertices | {len(o.data.polygons)} faces | {len(o.data.uv_layers)} UV")
            if str(getattr(o,"sollum_type","")).lower().endswith(("drawable","drawable_model")):
                errors.append(o.name+": déjà converti en Sollumz.")
            if o in sources.grouped_meshes:
                lines.append("  Copie évaluée (pose, morphs et modifiers actifs).")
            elif o.modifiers or o.data.shape_keys: lines.append("  Modificateurs/shape keys : contrôle de géométrie à la conversion.")
            for slot in o.material_slots:
                m=slot.material
                if not m or m in mats:continue
                mats.add(m)
                bs=baking.principled(m)
                ns=core.all_image_nodes(m.node_tree)
                images.update(n.image for n in ns)
                channels=[]
                if not bs:
                    channels.append("shader non Principled : vérifier manuellement")
                else:
                    if advanced.active_emission(bs):channels.append("émission")
                    for name in ("Base Color","Metallic","Roughness","Specular IOR Level","Alpha"):
                        v=bs.inputs.get(name)
                        if v and v.is_linked and not core.direct(v):channels.append("graphe "+name)
                    if bs.inputs.get("Normal") and bs.inputs["Normal"].is_linked:channels.append("relief")
                lines.append(f"  {m.name}: {len(ns)} images"+(" | "+", ".join(channels) if channels else ""))
        lines.append(f"Total : {len(meshes)} meshes, {len(mats)} matériaux, {len(images)} images distinctes.")
        if errors: lines.extend(["ATTENTION : "+e for e in errors])
        print("\n".join(lines),flush=True)
        s.last_status=("Statue : " if sources.statue else "")+f"{len(meshes)} mesh(es), {len(mats)} matériaux, {len(images)} images."
        if errors:
            s.last_status+=" "+errors[0]
            self.report({'WARNING'},errors[0])
        else:
            self.report({'INFO'},s.last_status+" Détails : System Console.")
        return {'FINISHED'}


class LSLIFE_OT_convert(bpy.types.Operator):
    bl_idname="lslife_daz.convert"
    bl_label="Convert to Sollumz"
    bl_description="Crée une copie Drawable et génère les DDS, sans modifier la source"
    bl_options={'REGISTER','UNDO'}

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT' and bool(selected_sources(context))

    def execute(self,context):
        s=context.scene.lslife_daz_settings
        if error := _engine_error():
            s.last_status=error
            self.report({'ERROR'},error)
            return {'CANCELLED'}
        if not s.output_dir.strip() or not s.texconv.strip():
            self.report({'ERROR'},"Renseigner le dossier de sortie et texconv.exe.")
            return {'CANCELLED'}
        bind_settings(s)
        context.window_manager.progress_begin(0,100)
        try:
            context.window_manager.progress_update(10)
            r=core.main()
            s.last_folder=r.get("folder","");s.last_report=r.get("report","")
            s.last_status=f"{r['mesh_count']} mesh(es), {r['materials']} matériau(x), {r['dds_count']} DDS, {r['dds_mib']} Mio | {r['warnings']} avertissement(s)."
            context.window_manager.progress_update(100)
            self.report({'INFO'},"Conversion réussie. "+s.last_status)
            return {'FINISHED'}
        except Exception as exc:
            traceback.print_exc()
            r=core.LAST_RESULT
            s.last_folder=r.get("folder","")
            s.last_report=r.get("report","")
            s.last_status="Échec : "+str(exc).splitlines()[0][:220]
            self.report({'ERROR'},s.last_status)
            return {'CANCELLED'}
        finally:
            context.window_manager.progress_end()


class LSLIFE_OT_open_result(bpy.types.Operator):
    bl_idname="lslife_daz.open_result"
    bl_label="Open Output"
    bl_description="Ouvre les DDS ou le rapport de conversion"
    kind: EnumProperty(items=[('FOLDER','Output Folder',''),('REPORT','Conversion Report','')],default='FOLDER')

    def execute(self,context):
        s=context.scene.lslife_daz_settings
        path=s.last_report if self.kind=='REPORT' else s.last_folder
        if not path or not Path(path).exists():
            self.report({'WARNING'},"Aucun résultat disponible.")
            return {'CANCELLED'}
        try:
            bpy.ops.wm.path_open(filepath=path)
            return {'FINISHED'}
        except Exception as e:
            self.report({'WARNING'},str(e));return {'CANCELLED'}


class LSLIFE_PT_main(bpy.types.Panel):
    bl_label="DAZ to Sollumz"
    bl_idname="LSLIFE_PT_daz_main"
    bl_space_type='VIEW_3D'
    bl_region_type='UI'
    bl_category="LS Life"

    def draw(self,context):
        l=self.layout; s=context.scene.lslife_daz_settings
        l.label(text="Static props • GTA V / FiveM",icon='OBJECT_DATA')
        version=".".join(map(str,bl_info["version"]))
        l.label(text=f"Version {version}")
        if _engine_error():
            l.label(text="Restart Blender to reload engine",icon='ERROR')
        sources=selection.collect(context)
        n=len(sources.meshes)
        l.label(text=f"{n} mesh(es) detected" if sources.statue else f"{n} mesh(es) selected")
        if sources.statue:
            l.label(text="Statue / Group • current pose",icon='ARMATURE_DATA')
            l.label(text="Separate meshes • one Drawable")
        elif not n:
            l.label(text="Select a mesh or armature",icon='INFO')
        l.prop(s,"prop_name");l.prop(s,"material_prefix")
        l.operator("lslife_daz.analyze",icon='VIEWZOOM')
        row=l.row();row.scale_y=1.5
        row.operator("lslife_daz.convert",icon='EXPORT')
        if s.last_status:
            box=l.box()
            # Avoid cutting off long error reports.
            import textwrap
            for line in textwrap.wrap(s.last_status,38):
                box.label(text=line)
        row=l.row(align=True);row.enabled=bool(s.last_folder)
        row.operator("lslife_daz.open_result",text="DDS Folder",icon='FILE_FOLDER').kind='FOLDER'
        row.operator("lslife_daz.open_result",text="Report",icon='TEXT').kind='REPORT'


class LSLIFE_PT_textures(bpy.types.Panel):
    bl_label="Textures & Materials";bl_idname="LSLIFE_PT_daz_textures"
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='LS Life';bl_parent_id="LSLIFE_PT_daz_main"
    def draw(self,context):
        s=context.scene.lslife_daz_settings;l=self.layout
        l.prop(s,"resolution");l.prop(s,"dds_mode");l.prop(s,"embed")
        l.prop(s,"dedup_dds");l.prop(s,"dedup_mats")
        l.prop(s,"alpha_mode")
        if s.alpha_mode=="AUTO":l.prop(s,"auto_cutout")
        l.prop(s,"emission");l.prop(s,"ao");l.prop(s,"glass")


class LSLIFE_PT_baking(bpy.types.Panel):
    bl_label="Baking & Relief";bl_idname="LSLIFE_PT_daz_baking"
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='LS Life';bl_parent_id="LSLIFE_PT_daz_main"
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene.lslife_daz_settings;l=self.layout
        l.prop(s,"auto_bake")
        row=l.row();row.enabled=s.auto_bake;row.prop(s,"bake_samples")
        l.prop(s,"metal_correction");l.prop(s,"combine_height")
        if s.combine_height:l.prop(s,"height_strength")
        l.prop(s,"flip_green")


class LSLIFE_PT_geometry(bpy.types.Panel):
    bl_label="Geometry & LOD";bl_idname="LSLIFE_PT_daz_geometry"
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='LS Life';bl_parent_id="LSLIFE_PT_daz_main"
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene.lslife_daz_settings;l=self.layout
        l.prop(s,"hide_originals");l.prop(s,"interior");l.prop(s,"freeze_modifiers")
        l.prop(s,"lods")
        if s.lods:
            l.prop(s,"medium");l.prop(s,"low")
        l.prop(s,"collision")
        if s.collision:l.label(text="Approximate boxes; verify in game",icon='ERROR')


class LSLIFE_PT_paths(bpy.types.Panel):
    bl_label="Paths";bl_idname="LSLIFE_PT_daz_paths"
    bl_space_type='VIEW_3D';bl_region_type='UI';bl_category='LS Life';bl_parent_id="LSLIFE_PT_daz_main"
    bl_options={'DEFAULT_CLOSED'}
    def draw(self,context):
        s=context.scene.lslife_daz_settings;l=self.layout
        l.prop(s,"output_dir");l.prop(s,"texconv");l.prop(s,"daz_root")


CLASSES=(LSLIFE_PG_settings,LSLIFE_OT_analyze,LSLIFE_OT_convert,LSLIFE_OT_open_result,
         LSLIFE_PT_main,LSLIFE_PT_textures,LSLIFE_PT_baking,LSLIFE_PT_geometry,LSLIFE_PT_paths)


def register():
    for cls in CLASSES:bpy.utils.register_class(cls)
    bpy.types.Scene.lslife_daz_settings=PointerProperty(type=LSLIFE_PG_settings)


def unregister():
    if hasattr(bpy.types.Scene,"lslife_daz_settings"):del bpy.types.Scene.lslife_daz_settings
    for cls in reversed(CLASSES):bpy.utils.unregister_class(cls)
