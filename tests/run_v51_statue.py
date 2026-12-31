import sys,pathlib,types,bpy,numpy as np
root=pathlib.Path.cwd()
sys.path.insert(0,str(root))
import lslife_daz_sollumz as addon
from lslife_daz_sollumz import core as m
addon.register()
s=bpy.context.scene.lslife_daz_settings
assert s.resolution=='1024' and s.auto_bake and s.emission and not s.lods and not s.collision
assert s.output_dir==r'E:\Blender\DAZ_Sollumz',repr(s.output_dir)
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

from mathutils import Vector
from lslife_daz_sollumz import selection

# A synthetic posed rig: parented skin, detached clothing using Armature modifier,
# a nested rigid accessory, hidden geometry, and a visible custom bone widget.
bpy.ops.object.armature_add(location=(2,3,1))
rig=bpy.context.object; rig.name="Test Character"
rig.pose.bones[0].rotation_mode="XYZ"
rig.pose.bones[0].rotation_euler=(0,0,.4)
rig.pose.bones[0].location=(.4,.1,.2)

def skin(name, parent=True):
    o,mat,bs=plane(name)
    if parent:
        o.parent=rig
        o.location=(0,.2,0)
    else:
        o.location=(2,3,1.4)
    vg=o.vertex_groups.new(name=rig.data.bones[0].name)
    vg.add(list(range(len(o.data.vertices))),1.,"REPLACE")
    mod=o.modifiers.new("Rig deformation","ARMATURE");mod.object=rig
    return o,mat,bs

body,bodymat,bs=skin("Body")
# Direct color map with explicit UV name.
img=bpy.data.images.new("Body_Col",4,4,alpha=True)
img.generated_color=(.4,.15,.1,1)
node=bodymat.node_tree.nodes.new("ShaderNodeTexImage");node.image=img
bodymat.node_tree.links.new(node.outputs["Color"],bs.inputs["Base Color"])

# Current morph must be frozen as well as current bone pose.
body.shape_key_add(name="Basis")
key=body.shape_key_add(name="Pose morph");key.data[0].co.z+=.7;key.value=.65
cloth,clothmat,_=skin("Clothing",False)
# Object-linked material overrides must survive the evaluation.
override=bpy.data.materials.new("Clothing Override");override.use_nodes=True
override.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value=(.1,.7,.2,1)
cloth.material_slots[0].link="OBJECT";cloth.material_slots[0].material=override
# Topology-changing modifiers preserve the evaluated detail, not the rest mesh.
sub=cloth.modifiers.new("Visible subdivisions","SUBSURF")
sub.subdivision_type="SIMPLE";sub.levels=1
group=bpy.data.objects.new("Nested",None);bpy.context.collection.objects.link(group)
group.parent=rig
acc,accmat,absdf=plane("Accessory");acc.parent=group;acc.location=(.2,.3,.8)
# One complex graph baked against a posed snapshot, not against a merged object.
rgb=accmat.node_tree.nodes.new("ShaderNodeRGB");rgb.outputs[0].default_value=(.23,.5,.8,1)
accmat.node_tree.links.new(rgb.outputs[0],absdf.inputs["Base Color"])
acc.rotation_euler=(.3,.1,0);acc.scale=(.8,1.1,.9)
hidden,_,_=skin("Hidden helper");hidden.hide_set(True)
widget,_,_=plane("Bone Widget");widget.parent=rig;rig.pose.bones[0].custom_shape=widget
unrelated,_,_=plane("Unrelated")
bpy.context.view_layer.update()
m.select_only([rig],rig)

picked=selection.collect(bpy.context)
assert set(picked.meshes)=={body,cloth,acc},[x.name for x in picked.meshes]
assert picked.anchor==rig and picked.statue
assert {x[0] for x in picked.skipped}=={hidden.name,widget.name}
assert addon.LSLIFE_OT_convert.poll(bpy.context)
# Analysis and conversion use the same selection; no manual mesh merging.
s.texconv=str(m.TEXCONV);s.output_dir=str(m.OUTPUT_ROOT)
assert bpy.ops.lslife_daz.analyze()=={"FINISHED"}
assert "3 mesh(es)" in s.last_status
m.MAX_TEXTURE_SIZE=16;m.BAKE_SIZE=16;m.BAKE_SAMPLES=1
bpy.context.view_layer.update()
deps=bpy.context.evaluated_depsgraph_get()
expected={}
rest={}
for obj in (body,cloth,acc):
    ev=obj.evaluated_get(deps)
    me=bpy.data.meshes.new_from_object(ev,preserve_all_data_layers=True,depsgraph=deps)
    expected[obj.name]=(m.mesh_fingerprint(me),np.array(ev.matrix_world))
    rest[obj.name]=m.mesh_fingerprint(obj.data)
    bpy.data.meshes.remove(me)
assert not np.array_equal(expected["Body"][0][0],rest["Body"][0])
assert len(expected["Clothing"][0][0])>len(rest["Clothing"][0])
bone_before=rig.pose.bones[0].matrix_basis.copy()
world_before=rig.matrix_world.copy()
m.HIDE_ORIGINALS=False
result=m.main()
parent=bpy.context.object
assert result["success"] and result["statue"] and result["mesh_count"]==3
assert any("Baking Cycles" in line for line in m.LOG)
assert parent.name.startswith("lslife_prop_test_character")
assert len(parent.children)==3 and parent.type=="EMPTY"
assert np.allclose(parent.matrix_world.translation,world_before.translation)
for ob in parent.children:
    source=next(name for name in expected if ob.name.endswith("_"+name.lower()))
    f,world=expected[source]
    new=m.mesh_fingerprint(ob.data)
    assert m.same_geometry(f,new),source
    assert all(any(np.array_equal(a,b) for b in new[3].values()) for a in f[3].values()),source
    assert np.allclose(np.array(ob.matrix_world),world,atol=1e-5),source
    assert ob.type=="MESH" and not ob.modifiers and not ob.data.shape_keys
    assert ob.parent==parent
    if source=="Clothing":
        assert "override" in ob.data.materials[0].name.lower(),ob.data.materials[0].name
for obj in (body,cloth,acc):
    assert m.same_geometry(rest[obj.name],m.mesh_fingerprint(obj.data))
    assert not obj.hide_get()
assert body.data.shape_keys.key_blocks["Pose morph"].value==.65 or abs(body.data.shape_keys.key_blocks["Pose morph"].value-.65)<1e-6
assert cloth.material_slots[0].material==override and cloth.material_slots[0].link=="OBJECT"
assert rig.pose.bones[0].matrix_basis==bone_before and not rig.hide_get()
assert hidden.hide_get() and not widget.hide_get() and not unrelated.hide_get()
print("STATUE POSE / MORPH / DETACHED CLOTHING / MATERIAL OVERRIDE / UV / SEPARATE MESHES PASS")

# Selecting the generated Drawable must not attempt a second conversion.
assert not selection.collect(bpy.context).meshes
assert not addon.LSLIFE_OT_convert.poll(bpy.context)
# Single explicitly-selected deformed mesh still requires the old opt-in.
m.select_only([body],body)
objects_before=set(bpy.data.objects.keys())
try: m.main()
except RuntimeError as err: assert "Freeze Evaluated Mesh" in str(err)
else: raise AssertionError("Strict mesh mode was bypassed")
assert set(bpy.data.objects.keys())==objects_before and bpy.context.object==body

# Rollback for group conversion: active armature and selection must be restored.
m.select_only([rig,body],rig)
assert len(selection.collect(bpy.context).meshes)==3 # no duplicate body
before_objects=set(bpy.data.objects.keys())
orig_build=m.build_material
def fail(*args,**kwargs): raise RuntimeError("Injected statue failure")
m.build_material=fail
try: m.main()
except RuntimeError as err: assert "Injected statue failure" in str(err)
else: raise AssertionError("Expected rollback")
finally: m.build_material=orig_build
assert set(bpy.data.objects.keys())==before_objects
assert bpy.context.view_layer.objects.active==rig and set(bpy.context.selected_objects)=={rig,body}
assert not rig.hide_get() and not body.hide_get() and not cloth.hide_get()

# Empty group can select a nested armature, preserving all the same visible parts.
container=bpy.data.objects.new("Statue Group",None);bpy.context.collection.objects.link(container)
w=rig.matrix_world.copy();rig.parent=container;rig.matrix_world=w
m.select_only([container],container)
assert set(selection.collect(bpy.context).meshes)=={body,cloth,acc}
# User's original visibility preference: hide entire contributing group after conversion,
# not unrelated or hidden helpers. The source rig continues to exist.
m.HIDE_ORIGINALS=True
r=m.main()
assert r["mesh_count"]==3 and container.hide_get() and rig.hide_get()
assert all(o.hide_get() for o in (body,cloth,acc))
assert not unrelated.hide_get() and hidden.hide_get() and not widget.hide_get()
print("STATUE GROUP / HIDE ORIGINALS / STRICT LEGACY / ROLLBACK PASS")
print("ALL V5.1 STATUE TESTS PASSED")
