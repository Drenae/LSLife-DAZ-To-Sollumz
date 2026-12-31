"""Public regression test: synthetic surfaces only; no DAZ models or textures."""
import pathlib, sys, types, bpy, numpy as np
root = pathlib.Path.cwd()
sys.path.insert(0,str(root))
import lslife_daz_sollumz as addon
from lslife_daz_sollumz import core as m
addon.register()
# Reuse integration-test harness (real Blender/Cycles, mocked Sollumz and texconv).
harness=(root/'tests/run_v5.py').read_text().split('# Mock only missing',1)[1].split('def plane(',1)[0]
exec(harness.replace(' Sollumz API and external Windows texconv; actual Blender and Cycles.',''))
m.HIDE_ORIGINALS=False
m.DDS_MODE='LOSSLESS_8BIT'
m.BAKE_SIZE=16

def group(name, ins, out):
    t=bpy.data.node_groups.new(name,'ShaderNodeTree')
    for key,typ in ins:t.interface.new_socket(name=key,in_out='INPUT',socket_type=typ)
    t.interface.new_socket(name='Output',in_out='OUTPUT',socket_type=out)
    return t,t.nodes.new('NodeGroupInput'),t.nodes.new('NodeGroupOutput')
F,C,V,SH='NodeSocketFloat','NodeSocketColor','NodeSocketVector','NodeSocketShader'
def link(t,a,b):t.links.new(a,b)

# Distinct synthetic node groups with recognized interfaces and node types;
# test the translator, not a reconstruction of any vendor material.
toon,gi,go=group('DAZ Toon Diffuse',[('Color',C),('Ambience',C),('Normal',V)],C)
diff=toon.nodes.new('ShaderNodeBsdfDiffuse')
rgb=toon.nodes.new('ShaderNodeShaderToRGB')
link(toon,diff.outputs[0],rgb.inputs[0]);link(toon,gi.outputs['Color'],go.inputs[0])
gloss,gi,go=group('DAZ Toon Glossy',[('Input',C),('Reflection',C),('Roughness',F),('Normal',V)],C)
g=gloss.nodes.new('ShaderNodeBsdfAnisotropic');rgb=gloss.nodes.new('ShaderNodeShaderToRGB')
link(gloss,g.outputs[0],rgb.inputs[0]);link(gloss,gi.outputs['Input'],go.inputs[0])
light,gi,go=group('DAZ Toon Light',[('Input',C)],C)
mix=light.nodes.new('ShaderNodeMix');mix.data_type='RGBA';hue=light.nodes.new('ShaderNodeHueSaturation')
tint=light.nodes.new('ShaderNodeRGB');tint.label='Light Color';tint.outputs[0].default_value=(1,1,1,1)
val=light.nodes.new('ShaderNodeValue');val.label='Light Intensity';val.outputs[0].default_value=1
link(light,gi.outputs['Input'],go.inputs[0])
coat,gi,go=group('DAZ Top Coat',[('Fac',F),('BSDF',SH),('Roughness',F),('Normal',V)],SH)
mix=coat.nodes.new('ShaderNodeMixShader');g=coat.nodes.new('ShaderNodeBsdfAnisotropic')
link(coat,gi.outputs['BSDF'],mix.inputs[1]);link(coat,g.outputs[0],mix.inputs[2])
link(coat,mix.outputs[0],go.inputs[0])
trans,gi,go=group('DAZ Transparent',[('Fac',F),('BSDF',SH),('Color',C)],SH)
mix=trans.nodes.new('ShaderNodeMixShader');tr=trans.nodes.new('ShaderNodeBsdfTransparent')
link(trans,gi.outputs['Fac'],mix.inputs[0]);link(trans,tr.outputs[0],mix.inputs[1]);link(trans,gi.outputs['BSDF'],mix.inputs[2]);link(trans,mix.outputs[0],go.inputs[0])

bpy.ops.object.armature_add()
rig=bpy.context.object;rig.name='Material Test Rig'
objects=[]
def piece(name, kind):
    bpy.ops.mesh.primitive_plane_add()
    ob=bpy.context.object;ob.name=name;ob.parent=rig
    mat=bpy.data.materials.new(name);mat.use_nodes=True;ob.data.materials.append(mat)
    t=mat.node_tree;out=t.nodes.get('Material Output')
    bs=t.nodes.get('Principled BSDF')
    bs.inputs['Base Color'].default_value=(.2,.4,.6,1)
    def instance(gr):
        n=t.nodes.new('ShaderNodeGroup');n.node_tree=gr;return n
    if kind=='coat':
        n=instance(coat);link(t,bs.outputs[0],n.inputs['BSDF']);link(t,n.outputs[0],out.inputs['Surface'])
        v=t.nodes.new('ShaderNodeValue');v.outputs[0].default_value=.3
        mul=t.nodes.new('ShaderNodeMath');mul.operation='MULTIPLY';mul.inputs[1].default_value=.5
        link(t,v.outputs[0],mul.inputs[0]);link(t,mul.outputs[0],bs.inputs['Specular IOR Level'])
    elif kind=='toon' or kind=='shadow':
        d=instance(toon);d.inputs['Color'].default_value=(.2,.4,.6,1)
        g=instance(gloss);g.inputs['Reflection'].default_value=(.3,.3,.3,1)
        link(t,d.outputs[0],g.inputs['Input'])
        l=instance(light);link(t,g.outputs[0],l.inputs['Input'])
        if kind=='shadow':
            n=instance(trans);link(t,l.outputs[0],n.inputs['BSDF'])
            img=bpy.data.images.new('TestMask',16,16,alpha=True,float_buffer=True);img.colorspace_settings.name='Non-Color'
            pixels=np.ones((16,16,4),np.float32);pixels[:,:,:3]=np.linspace(0,1,16)[None,:,None]
            img.pixels.foreach_set(pixels.ravel());img.update()
            tx=t.nodes.new('ShaderNodeTexImage');tx.image=img
            link(t,tx.outputs['Color'],n.inputs['Fac']);link(t,n.outputs[0],out.inputs['Surface'])
        else:link(t,l.outputs[0],out.inputs['Surface'])
    elif kind=='transparent':
        tr=t.nodes.new('ShaderNodeBsdfTransparent');link(t,tr.outputs[0],out.inputs['Surface'])
    elif kind=='mix':
        tr=t.nodes.new('ShaderNodeBsdfTransparent');mix=t.nodes.new('ShaderNodeMixShader')
        mix.inputs[0].default_value=.25
        link(t,bs.outputs[0],mix.inputs[1]);link(t,tr.outputs[0],mix.inputs[2]);link(t,mix.outputs[0],out.inputs['Surface'])
    objects.append(ob);return ob
for i in range(15):
    kind=['coat','toon','shadow','transparent','mix'][i%5]
    piece(f'part{i:02}_{kind}',kind)
before={o.name:(o.data.materials[0].as_pointer(),len(o.data.materials[0].node_tree.nodes),len(o.data.materials[0].node_tree.links)) for o in objects}
m.select_only([rig],rig)
result=m.main()
assert result['success'] and result['mesh_count']==15 and result['materials']==15,result
assert before=={o.name:(o.data.materials[0].as_pointer(),len(o.data.materials[0].node_tree.nodes),len(o.data.materials[0].node_tree.links)) for o in objects}
for child in bpy.context.object.children:
    mat=child.data.materials[0];a=np.array(mat.node_tree.nodes['DiffuseSampler'].image.pixels[:])[3::4]
    if child.name.endswith('_transparent'):assert a.max()<.01
    if child.name.endswith('_shadow'):assert a.min()<.1 and a.max()>.9
    if child.name.endswith('_mix'):assert np.allclose(a,.75,atol=.02)
assert not any(x.name.startswith('LSLife_TMP_') for x in bpy.data.materials)
print('SYNTHETIC SURFACES PASS')
# Unsupported surfaces must be reported together, without leftover objects.
bad=[]
for kind in ['ShaderNodeBsdfDiffuse','ShaderNodeBsdfGlass']:
    o=piece('bad_'+kind,'direct');bad.append(o)
    t=o.data.materials[0].node_tree;link(t,t.nodes.new(kind).outputs[0],t.nodes.get('Material Output').inputs['Surface'])
m.select_only(bad,bad[0]);old=set(bpy.data.objects.keys())
try:m.main()
except RuntimeError as err:assert '2 matériaux en erreur' in str(err),err
else:raise AssertionError('Expected strict failure')
report=pathlib.Path(m.LAST_RESULT['report']).read_text()
assert report.count('ERREUR MATERIAU :')==2
assert set(bpy.data.objects.keys())==old
print('ALL MATERIAL ERRORS / ROLLBACK PASS')
