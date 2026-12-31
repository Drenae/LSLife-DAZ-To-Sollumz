"""Reproduce the live ZIP upgrade bug and exercise the repaired UI operator.
Run only in an isolated BLENDER_USER_CONFIG / BLENDER_USER_SCRIPTS profile.
"""
import os
import pathlib
import sys
import types
import bpy
import numpy as np

root=pathlib.Path.cwd()
assert os.environ.get("BLENDER_USER_CONFIG") and os.environ.get("BLENDER_USER_SCRIPTS"), "Use isolated Blender profile"
MODULE="lslife_daz_sollumz"
for filename,version in [
    ("LSLife_DAZ_to_Sollumz_V5_0.zip",(5,0,0)),
    ("LSLife_DAZ_to_Sollumz_V5_1.zip",(5,1,0)),
    ("LSLife_DAZ_to_Sollumz_V5_1_1.zip",(5,1,1)),
]:
    assert bpy.ops.preferences.addon_install(filepath=str(root/"release"/filename),overwrite=True)=={"FINISHED"}
    assert bpy.ops.preferences.addon_enable(module=MODULE)=={"FINISHED"}
    addon=sys.modules[MODULE]
    assert addon.bl_info["version"]==version,addon.bl_info
    if version==(5,1,0):
        stale="Selectionne un ou plusieurs meshes DAZ en Object Mode." in addon.core.main.__code__.co_consts
        print("V5.1 STALE ENGINE REPRODUCED:",stale)
        # Newer Blender versions might reload all dependencies automatically.
    print("INSTALLED",version,addon.core.__file__)
assert addon.core.ENGINE_VERSION==addon.bl_info["version"]==(5,1,1)
assert addon._engine_error() is None
assert addon.core.selection is addon.selection
assert addon.core.advanced is addon.advanced
assert addon.advanced.baking is addon.baking
assert "Selectionne un ou plusieurs meshes DAZ en Object Mode." not in addon.core.main.__code__.co_consts
assert pathlib.Path(addon.core.__file__).is_relative_to(pathlib.Path(os.environ["BLENDER_USER_SCRIPTS"]))
print("SAME-SESSION ENGINE RELOAD PASS")
m=addon.core
s=bpy.context.scene.lslife_daz_settings
# Mock only missing Sollumz API and external Windows texconv; actual Blender and Cycles.
class P(bpy.types.PropertyGroup):
    embedded:bpy.props.BoolProperty()
class SP(bpy.types.PropertyGroup):
    filename:bpy.props.StringProperty()
bpy.utils.register_class(P);bpy.utils.register_class(SP)
bpy.types.ShaderNodeTexImage.texture_properties=bpy.props.PointerProperty(type=P)
bpy.types.Material.shader_properties=bpy.props.PointerProperty(type=SP)
bpy.types.Object.sollum_type=bpy.props.StringProperty()
class S:
    shadermats=[types.SimpleNamespace(value='emissive.sps'),types.SimpleNamespace(value='normal_spec_emissive.sps')]
    @staticmethod
    def create_shader(shader):
        mat=bpy.data.materials.new(shader);mat.use_nodes=True;mat.shader_properties.filename=shader
        for key in ['DiffuseSampler']+(['BumpSampler'] if 'normal' in shader else [])+(['SpecSampler'] if 'spec' in shader else []):
            node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.name=key
        if shader=='normal_spec_emissive.sps':
            node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.name='EmissiveSampler'
        if 'emissive' in shader:
            node=mat.node_tree.nodes.new('ShaderNodeValue');node.name='emissiveMultiplier'
        return mat
class D:
    @staticmethod
    def convert_obj_to_model(obj):obj.sollum_type='drawable_model'
class Props:
    class SollumType:
        DRAWABLE='drawable'
m.find_api=lambda:(S,Props,D,types.SimpleNamespace())
m.TEXCONV=root/'tests/fake_texconv_v3';m.MAX_TEXTURE_SIZE=16;m.BAKE_SIZE=16;m.BAKE_SAMPLES=1
m.OUTPUT_ROOT=root/'tests/output/v5'
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def plane(name):
    bpy.ops.mesh.primitive_plane_add()
    obj=bpy.context.object;obj.name=name
    mat=bpy.data.materials.new(name+'_mat');mat.use_nodes=True;obj.data.materials.append(mat)
    bs=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    return obj,mat,bs
def fingerprint(obj):
    return m.mesh_fingerprint(obj.data)


# Create a seated/posed armature analogue with 15 individually stored meshes,
# exactly the kind of selection that previously failed in the user screenshot.
bpy.ops.object.armature_add(location=(1,2,0))
rig=bpy.context.object
rig.name="Test statue 15 meshes"
rig.pose.bones[0].rotation_mode="XYZ"
rig.pose.bones[0].rotation_euler=(.3,.1,.2)
rig.pose.bones[0].location=(.1,.2,.3)
parts=[]
for i in range(15):
    ob,mat,bs=plane(f"Part_{i:02}")
    ob.parent=rig
    ob.location=(i*.1,0,.2)
    vg=ob.vertex_groups.new(name=rig.data.bones[0].name)
    vg.add(list(range(len(ob.data.vertices))),1,"REPLACE")
    mod=ob.modifiers.new("Armature","ARMATURE");mod.object=rig
    parts.append(ob)
bpy.context.view_layer.update()
m.select_only([rig],rig)
assert len(addon.selected_sources(bpy.context))==15
assert addon.LSLIFE_OT_convert.poll(bpy.context)
s.texconv=str(m.TEXCONV);s.output_dir=str(m.OUTPUT_ROOT)
s.resolution="256";s.hide_originals=False
assert bpy.ops.lslife_daz.analyze()=={"FINISHED"}
assert "15 mesh(es)" in s.last_status
assert bpy.ops.lslife_daz.convert()=={"FINISHED"},s.last_status
result=m.LAST_RESULT
assert result["success"] and result["mesh_count"]==15 and result["statue"],result
assert len(bpy.context.object.children)==15
assert all(p.parent==rig and len(p.modifiers)==1 for p in parts)
assert all(not p.hide_get() for p in parts)
assert not rig.hide_get()
print("15-MESH ARMATURE THROUGH INSTALLED UI PASS")
assert bpy.ops.preferences.addon_disable(module=MODULE)=={"FINISHED"}
assert bpy.ops.preferences.addon_enable(module=MODULE)=={"FINISHED"}
assert addon._engine_error() is None
print("DISABLE/ENABLE PASS")
print("ALL V5.1.1 UPGRADE TESTS PASSED")
