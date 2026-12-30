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

# Real Blender meshes with a small mock of the Sollumz LOD API.
class MockLOD(bpy.types.PropertyGroup):
    mesh:bpy.props.PointerProperty(type=bpy.types.Mesh)
class MockLODs(bpy.types.PropertyGroup):
    high:bpy.props.PointerProperty(type=MockLOD)
    medium:bpy.props.PointerProperty(type=MockLOD)
    low:bpy.props.PointerProperty(type=MockLOD)
    def get_lod(self,level):return getattr(self,level)
bpy.utils.register_class(MockLOD);bpy.utils.register_class(MockLODs)
bpy.types.Object.sz_lods=bpy.props.PointerProperty(type=MockLODs)
class LL:
    HIGH='high';MEDIUM='medium';LOW='low'
Props.LODLevel=LL
Props.SollumType.BOUND_GEOMETRYBVH='BOUND_GEOMETRYBVH'
bpy.types.Scene.sz_default_flag_preset_name=bpy.props.StringProperty(default='default')
D.__name__="mock_sollumz.tools.drawablehelper"
def cv(obj):
    obj.sollum_type="drawable_model";obj.sz_lods.high.mesh=obj.data
D.convert_obj_to_model=staticmethod(cv)
bh=types.ModuleType("mock_sollumz.tools.boundhelper")
def composite(boxes,bound_type,preset):
    col=boxes[0].users_collection[0]
    comp=bpy.data.objects.new("MockComposite",None);col.objects.link(comp)
    for box in boxes:
        assert len(box.data.vertices)==8
        w=box.matrix_world.copy();box.parent=comp;box.matrix_world=w
    return comp
bh.convert_objs_to_single_composite=composite
sys.modules[bh.__name__]=bh
bpy.ops.mesh.primitive_uv_sphere_add(segments=16,ring_count=8)
obj=bpy.context.object;obj.name="LOD test"
mat=bpy.data.materials.new("surface");mat.use_nodes=True;obj.data.materials.append(mat)
f=m.mesh_fingerprint(obj.data)
m.GEN_LODS=True;m.GEN_COLLISION=True
res=m.main();par=bpy.context.object
model=next(o for o in par.children if o.type=="MESH")
assert model.sz_lods.high.mesh==model.data
assert 0<len(model.sz_lods.low.mesh.polygons)<len(model.sz_lods.medium.mesh.polygons)<len(model.data.polygons)
assert m.same_geometry(f,m.mesh_fingerprint(obj.data))
assert len([o for o in par.children if o.name.endswith(".col")])==1
print("LOD/COLLISION MOCK PASS")

# Inject a helper failure after creating objects: rollback preserves earlier outputs.
def fail(boxes,bound_type,preset):
    mesh=bpy.data.meshes.new("LSLifeFailedMesh")
    ob=bpy.data.objects.new("LSLifeFailedObject",mesh);boxes[0].users_collection[0].objects.link(ob)
    raise RuntimeError("Injected collision failure")
bh.convert_objs_to_single_composite=fail
obj2,mat2,bs2=plane("Failure")
m.GEN_LODS=False
existing=set(o.name for o in bpy.data.objects)
try:m.main()
except RuntimeError as err:assert "Injected" in str(err)
else:raise AssertionError("Expected rollback")
assert set(o.name for o in bpy.data.objects)==existing
assert not obj2.hide_get()
assert pathlib.Path(m.LAST_RESULT["report"]).is_file()
print("ROLLBACK PASS")
m.GEN_COLLISION=False

# Two distinct material slots, same source color; exact DDS dedup across names.
o,mat,bs=plane("Dedup")
mat2=mat.copy();mat2.name="surface2";o.data.materials.append(mat2)
m.DEDUP_DDS=True;m.DEDUP_MATS=False
r=m.main()
mods=bpy.context.object.children[0].data.materials
assert len(mods)==2 and mods[0]!=mods[1] and r["dds_count"]==1
assert mods[0].node_tree.nodes["DiffuseSampler"].image==mods[1].node_tree.nodes["DiffuseSampler"].image
print("DDS DEDUP PASS")
# Binary alpha detection and fallback to alpha blend when CUTOUT unavailable.
orig_create=S.create_shader
def no_cutout(filename):
    if "cutout" in filename: raise RuntimeError("cutout unavailable")
    return orig_create(filename)
S.create_shader=staticmethod(no_cutout)
o,mat,bs=plane("Alpha")
img=bpy.data.images.new("mask_Opacity",4,4,alpha=True)
rgba=np.ones((4,4,4),np.float32);rgba[:2,:,:3]=0
img.pixels.foreach_set(rgba.ravel());img.update()
n=mat.node_tree.nodes.new("ShaderNodeTexImage");n.image=img
mat.node_tree.links.new(n.outputs["Color"],bs.inputs["Alpha"])
r=m.main()
assert r["success"]
assert bpy.context.object.children[0].data.materials[0].shader_properties.filename.endswith("_alpha.sps")
assert any("alpha blend" in w for w in m.WARNINGS),m.WARNINGS
print("ALPHA FALLBACK PASS")
print("ALL GEOMETRY/DEDUP/ROLLBACK CHECKS PASSED")
