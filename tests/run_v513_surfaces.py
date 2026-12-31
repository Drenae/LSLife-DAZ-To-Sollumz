"""Regression cases for layered DAZ surfaces. Only synthetic groups and pixels."""
import pathlib
root=pathlib.Path.cwd()
# Reuse the synthetic helpers, mock APIs and scene setup from the earlier test.
exec((root/'tests/run_v512_materials.py').read_text().split('for i in range(15):',1)[0])
m.DDS_MODE='BC'

def layer(name, inputs, shader, extra=()):
    t,gi,go=group(name,inputs,SH)
    mix=t.nodes.new('ShaderNodeMixShader')
    effect=t.nodes.new(shader)
    link(t,gi.outputs['BSDF'],mix.inputs[1]);link(t,effect.outputs[0],mix.inputs[2])
    link(t,mix.outputs[0],go.inputs[0])
    for typ in extra:t.nodes.new(typ)
    return t

translucent=layer('DAZ Translucent',[('Fac',F),('BSDF',SH),('Color',C),('Normal',V)],'ShaderNodeBsdfTranslucent')
flakes=layer('DAZ Flakes',[('Fac',F),('BSDF',SH),('Color',C),('Roughness',F),('Strength',F),('Distance',F),('Scale',F),('From Min',F),('Normal',V)],'ShaderNodeBsdfAnisotropic',('ShaderNodeTexNoise','ShaderNodeBump'))
ray,gi,go=group('DAZ Ray Clip',[('Shader',SH),('Color',C)],SH)
mix=ray.nodes.new('ShaderNodeMixShader')
tr=ray.nodes.new('ShaderNodeBsdfTransparent')
ray.nodes.new('ShaderNodeLightPath')
link(ray,gi.outputs['Shader'],mix.inputs[1]);link(ray,tr.outputs[0],mix.inputs[2]);link(ray,mix.outputs[0],go.inputs[0])

def fixture(kind):
    ob=piece(kind,'direct')
    t=ob.data.materials[0].node_tree
    bs=t.nodes.get('Principled BSDF')
    output=t.nodes.get('Material Output')
    def wrap(tree,socket,base):
        n=t.nodes.new('ShaderNodeGroup');n.node_tree=tree
        link(t,base,n.inputs[socket]);return n
    base=bs.outputs[0]
    if kind.startswith('mixed'):
        n=wrap(translucent,'BSDF',base)
        mix=t.nodes.new('ShaderNodeMixShader')
        a,b=(base,n.outputs[0]) if kind.endswith('forward') else (n.outputs[0],base)
        link(t,a,mix.inputs[1]);link(t,b,mix.inputs[2]);base=mix.outputs[0]
    elif kind=='flakes':
        base=wrap(flakes,'BSDF',base).outputs[0]
    elif kind=='layered_alpha':
        base=wrap(translucent,'BSDF',base).outputs[0]
        alpha=wrap(trans,'BSDF',base)
        im=bpy.data.images.new('SyntheticOpacity',16,16,alpha=True,float_buffer=True)
        im.colorspace_settings.name='Non-Color'
        pixels=np.ones((16,16,4),np.float32)
        pixels[:,:,:3]=np.linspace(0,1,16)[None,:,None]
        im.pixels.foreach_set(pixels.ravel());im.update()
        tx=t.nodes.new('ShaderNodeTexImage');tx.image=im
        link(t,tx.outputs['Color'],alpha.inputs['Fac']);base=alpha.outputs[0]
    elif kind.startswith('ray'):
        bs.inputs['Transmission Weight'].default_value=1 if kind=='ray_full' else .2
        base=wrap(ray,'Shader',base).outputs[0]
    link(t,base,output.inputs['Surface'])
    return ob

kinds=['mixed_forward','mixed_reverse','flakes','layered_alpha','ray_full','ray_partial']
parts=[fixture(k) for k in kinds]
def state(o):
    mat=o.data.materials[0];t=mat.node_tree
    return (len(t.nodes),len(t.links),mat.as_pointer(),
            t.nodes.get('Principled BSDF').inputs['Transmission Weight'].default_value,
            t.nodes.get('Principled BSDF').inputs['Alpha'].default_value)
before={o.name:state(o) for o in parts}
m.select_only([rig],rig)
result=m.main()
assert result['success'] and result['mesh_count']==len(kinds) and result['materials']==len(kinds),result
assert before=={o.name:state(o) for o in parts}
for child in bpy.context.object.children:
    mat=child.data.materials[0]
    a=np.array(mat.node_tree.nodes['DiffuseSampler'].image.pixels[:])[3::4]
    if child.name.endswith('_ray_full'):assert a.max()<.01
    elif child.name.endswith('_layered_alpha'):assert a.min()<.1 and a.max()>.9
    else:assert a.min()>.99
assert not any(x.name.startswith('LSLife_TMP_') for x in bpy.data.materials)
print('V5.1.3 LAYERED SURFACES / BC ALPHA / SOURCE INTEGRITY PASS')

# Unrelated closures cannot be collapsed as if they shared a base.
bad=piece('unrelated_mix','direct')
t=bad.data.materials[0].node_tree
a=t.nodes.get('Principled BSDF');b=t.nodes.new('ShaderNodeBsdfPrincipled')
n=t.nodes.new('ShaderNodeGroup');n.node_tree=translucent
link(t,a.outputs[0],n.inputs['BSDF'])
mix=t.nodes.new('ShaderNodeMixShader')
link(t,b.outputs[0],mix.inputs[1]);link(t,n.outputs[0],mix.inputs[2])
link(t,mix.outputs[0],t.nodes.get('Material Output').inputs['Surface'])
m.select_only([bad],bad);old=set(bpy.data.objects.keys())
try:m.main()
except RuntimeError as err:assert 'Mix Shader' in str(err),err
else:raise AssertionError('Expected strict failure for unrelated branches')
assert old==set(bpy.data.objects.keys())
print('UNRELATED MIX REJECTION / ROLLBACK PASS')
