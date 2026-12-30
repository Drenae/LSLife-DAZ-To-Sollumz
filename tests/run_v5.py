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
# Real procedural graph + emission + roughness; independent emissive sampler mock.
o,mat,bs=plane('Complex Prop')
bs.inputs['Metallic'].default_value=.25
rgb=mat.node_tree.nodes.new('ShaderNodeRGB');rgb.outputs[0].default_value=(.2,.4,.6,1)
mat.node_tree.links.new(rgb.outputs[0],bs.inputs['Base Color'])
r=mat.node_tree.nodes.new('ShaderNodeValue');r.outputs[0].default_value=.35
mat.node_tree.links.new(r.outputs[0],bs.inputs['Roughness'])
e=mat.node_tree.nodes.new('ShaderNodeRGB');e.outputs[0].default_value=(.9,.05,.01,1)
mat.node_tree.links.new(e.outputs[0],bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value=2
before=fingerprint(o)
counts=(len(bpy.data.scenes),len(bpy.data.objects))
result=m.main()
print('RESULT',result)
assert result['success'] and result['materials']==1
parent=bpy.context.object
newmat=parent.children[0].data.materials[0]
assert newmat.shader_properties.filename=='normal_spec_emissive.sps',newmat.shader_properties.filename
assert newmat.node_tree.nodes['EmissiveSampler'].image is not None
assert newmat.node_tree.nodes['emissiveMultiplier'].outputs[0].default_value>1
assert len(bpy.data.scenes)==counts[0]
assert not any(x.name.startswith('LSLife_TMP_') for x in bpy.data.objects)
assert not any(x.name.startswith('LSLife_TMP_') for x in bpy.data.materials)
assert m.same_geometry(before,fingerprint(o)) and o.data.materials[0]==mat
assert bs.inputs['Base Color'].is_linked and bs.inputs['Emission Color'].is_linked
assert all(max(im.size)<=16 for im in [n.image for n in newmat.node_tree.nodes if n.type=='TEX_IMAGE'])
print('COMPLEX BAKE + DEDICATED EMISSION PASS')
# Same diffuse and emission constant, no spec normal requirement.
o2,mat2,bs2=plane('Glow')
bs2.inputs['Base Color'].default_value=(.2,.2,.2,1);bs2.inputs['Emission Color'].default_value=(.2,.2,.2,1);bs2.inputs['Emission Strength'].default_value=2.
res2=m.main()
par2=bpy.context.object
assert res2['success'] and res2['drawable']!=result['drawable']
assert par2.children[0].data.materials[0].shader_properties.filename in {'emissive.sps','normal_spec_emissive.sps'}
assert parent.name in bpy.data.objects and o.name in bpy.data.objects
print('REPEATED RUN PASS')
# Force a non-compatible masked emission; preserve base and save sidecar.
S.shadermats=[types.SimpleNamespace(value='emissive.sps')]
o3,mat3,bs3=plane('Mask')
bs3.inputs['Base Color'].default_value=(.1,.2,.3,1)
bs3.inputs['Emission Color'].default_value=(1,0,0,1);bs3.inputs['Emission Strength'].default_value=1
r3=m.main()
assert r3['success'] and any('aucun shader emissif' in x for x in m.WARNINGS)
assert list(pathlib.Path(r3['folder']).glob('*_e.dds'))
assert bpy.context.object.children[0].data.materials[0].shader_properties.filename=='default.sps'
print('EMISSION SIDECAR PASS')
# Check actual operator via UI bindings (with no procedural data to bake).
o4,mat4,bs4=plane('UI Test')
s.texconv=str(root/'tests/fake_texconv_v3');s.output_dir=str(root/'tests/output/v5_ui')
s.resolution='256'; s.emission=False
assert bpy.ops.lslife_daz.analyze()=={'FINISHED'}
assert bpy.ops.lslife_daz.convert()=={'FINISHED'}
assert pathlib.Path(s.last_report).is_file()
print('UI OPERATOR PASS',s.last_status)
addon.unregister()
assert not hasattr(bpy.types.Scene,'lslife_daz_settings')
print('ALL V5 TESTS PASSED')
