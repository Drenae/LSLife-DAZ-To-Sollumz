import sys, pathlib, types, bpy, numpy as np
root=pathlib.Path.cwd()
sys.path.insert(0,str(root))
from lslife_daz_sollumz import core as m
m.TEXCONV=root/'tests/fake_texconv_v3'
m.MAX_TEXTURE_SIZE=4
m.BAKE_SIZE=4
m.OUTPUT_ROOT=root/'tests/output'
# Mock only the unavailable add-on API; use actual Blender meshes/nodes/images.
class P(bpy.types.PropertyGroup):
    embedded:bpy.props.BoolProperty()
class SP(bpy.types.PropertyGroup):
    filename:bpy.props.StringProperty()
bpy.utils.register_class(P); bpy.utils.register_class(SP)
bpy.types.ShaderNodeTexImage.texture_properties=bpy.props.PointerProperty(type=P)
bpy.types.Material.shader_properties=bpy.props.PointerProperty(type=SP)
bpy.types.Object.sollum_type=bpy.props.StringProperty()
class S:
    @staticmethod
    def create_shader(shader):
        mat=bpy.data.materials.new(shader);mat.use_nodes=True
        mat.shader_properties.filename=shader
        for key in ['DiffuseSampler']+(['BumpSampler'] if 'normal' in shader else [])+(['SpecSampler'] if 'spec' in shader else []):
            node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.name=key
        return mat
class D:
    @staticmethod
    def convert_obj_to_model(obj):obj.sollum_type='drawable_model'
class Props:
    class SollumType:
        DRAWABLE='drawable'
m.find_api=lambda:(S,Props,D,types.SimpleNamespace())
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
def make_mat():
    mat=bpy.data.materials.new('DAZ multi');mat.use_nodes=True
    bs=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    for role,inp,color in [('Col','Base Color',(0.3,0.2,0.1,1)),('Rough','Roughness',(0.4,0.4,0.4,1)),('Metal','Metallic',(0.6,0.6,0.6,1)),('Norml',None,(0.5,0.5,1,1)),('Hght',None,(0.5,0.5,0.5,1))]:
        img=bpy.data.images.new('TEST_'+role+'_1001',8,8,alpha=True)
        a=np.tile(np.array(color,dtype=np.float32),64)
        img.pixels.foreach_set(a); img.update()
        node=mat.node_tree.nodes.new('ShaderNodeTexImage');node.image=img
        if inp:mat.node_tree.links.new(node.outputs['Color'],bs.inputs[inp])
        if role=='Norml':
            normal=mat.node_tree.nodes.new('ShaderNodeNormalMap')
            mat.node_tree.links.new(node.outputs['Color'],normal.inputs['Color'])
            mat.node_tree.links.new(normal.outputs['Normal'],bs.inputs['Normal'])
    return mat
bpy.ops.mesh.primitive_cube_add()
obj=bpy.context.object;obj.name='test prop';mat=make_mat()
obj.data.materials.append(mat)
mat2=bpy.data.materials.new('solid');mat2.use_nodes=True
obj.data.materials.append(mat2)
obj.data.polygons[0].material_index=1
before=m.mesh_fingerprint(obj.data)
orig_mat=obj.data.materials[0]
# A second mesh with a translated origin and explicit alpha
bpy.ops.mesh.primitive_cube_add(location=(2,0,0))
obj2=bpy.context.object
obj2.data.materials.append(mat)
obj.select_set(True)
bpy.context.view_layer.objects.active=obj
m.main()
parent=bpy.context.view_layer.objects.active
assert len(parent.children)==2
assert all(ch.sollum_type=='drawable_model' for ch in parent.children)
assert obj.data.materials[0]==orig_mat
assert m.same_geometry(before,m.mesh_fingerprint(obj.data))
print('TEST PASSED', parent.name, [len(ch.data.vertices) for ch in parent.children])

assert m.capped_texture_size((4096,2048))==(4,2)
assert m.capped_texture_size((2,2))==(2,2)
for child in parent.children:
    for mat in child.data.materials:
        for n in mat.node_tree.nodes:
            if n.type=="TEX_IMAGE" and n.image:
                assert tuple(n.image.size)==(4,4),tuple(n.image.size)
print("V4 resolution/format TEST PASSED")
assert m.compact_asset("03_Nami") == "nami"
assert m.compact_label("lslife_prop_genesis_9_toon_eye_socket_mesh_01_5_top_1_0_0_1_mat", "nami") == "top"
assert m.compact_label("lslife_prop_genesis_9_toon_eye_socket_mesh_02_5_body_1_0_0_10_mat", "nami") == "body"
assert m.compact_label("XI_CWS_K_Blade_MAT-1", "katana") == "blade"
assert all(len(mat.name)<46 for child in parent.children for mat in child.data.materials)
assert all(n.image.name.endswith(("_d.dds","_n.dds","_s.dds")) for child in parent.children for mat in child.data.materials for n in mat.node_tree.nodes if n.type=="TEX_IMAGE" and n.image)
print("V4 NAMING TEST PASSED")
