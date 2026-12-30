import sys,pathlib,bpy,numpy as np
sys.path.insert(0,str(pathlib.Path.cwd()))
from lslife_daz_sollumz import baking
bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False)
bpy.ops.mesh.primitive_plane_add()
o=bpy.context.object
mat=bpy.data.materials.new('complex');mat.use_nodes=True;o.data.materials.append(mat)
bs=next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
rgb=mat.node_tree.nodes.new('ShaderNodeRGB');rgb.outputs[0].default_value=(0.2,0.4,0.6,1)
mat.node_tree.links.new(rgb.outputs[0],bs.inputs['Base Color'])
mat.node_tree.links.new(rgb.outputs[0],bs.inputs['Emission Color'])
bs.inputs['Emission Strength'].default_value=2
for role in ('color','emit','normal'):
    img,uv=baking.bake_channel(o,o.data,mat,0,role,16,1,print)
    a=np.array(img.pixels[:]).reshape(16,16,4)
    print('BAKE RESULT',role,uv,a[8,8,:])
    assert np.max(a[:,:,:3])>0.1
    if role=='color': assert np.allclose(a[8,8,:3],[.2,.4,.6],atol=.03)
    if role=='emit': assert np.allclose(a[8,8,:3],[.4,.8,1.2],atol=.03)
    bpy.data.images.remove(img)
assert len(bpy.data.scenes)==1
assert len(bpy.data.objects)==1
print('BAKE PROBE PASS')
bpy.ops.mesh.primitive_cube_add()
obj=bpy.context.object
obj.data.materials.append(mat)
mat_other=bpy.data.materials.new("other");mat_other.use_nodes=True
obj.data.materials.append(mat_other)
obj.data.polygons[0].material_index=1
image,uv=baking.bake_channel(obj,obj.data,mat,0,"color",32,1,print)
arr=np.array(image.pixels[:]).reshape(32,32,4)
assert np.any(np.isclose(arr[:,:,0],.2,atol=.03))
assert obj.data.polygons[0].material_index==1 and len(obj.data.polygons)==6
assert not any("TMP_BakeOther" in i.name for i in bpy.data.images)
bpy.data.images.remove(image)
print("MULTI-SLOT BAKE PASS")
