"""Safe Cycles baking on a disposable mesh/material/scene. Never edits the source."""
import bpy
import numpy as np
from contextlib import contextmanager


def principled(mat):
    if not mat or not mat.node_tree:
        return None
    outputs = [n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output]
    if not outputs:
        return None
    surface = outputs[0].inputs.get("Surface")
    if surface and surface.is_linked and surface.links[0].from_node.type == 'BSDF_PRINCIPLED':
        return surface.links[0].from_node
    return None


def target_uv(mesh):
    return next((u.name for u in mesh.uv_layers if u.active_render),
                mesh.uv_layers.active.name if mesh.uv_layers.active else None)


@contextmanager
def bake_setup(source, mesh, mat, slot, uv, size, samples, warn):
    """Bake only selected material into target image; retain full temp mesh.
    Other faces bake into a disposable dummy image so Generated coordinates,
    bounds and corner normals are unchanged by face deletion."""
    scene = obj = me = copied = dummy_mat = dummy_img = None
    try:
        if not uv:
            raise RuntimeError("Baking impossible : aucune UV existante.")
        if not principled(mat):
            raise RuntimeError("Baking automatique exige un Principled BSDF directement relié à Material Output.")
        scene = bpy.data.scenes.new("LSLife_TMP_Bake")
        scene.render.engine = 'CYCLES'
        scene.cycles.device = 'CPU'
        scene.cycles.samples = samples
        scene.render.bake.margin = min(16, max(2, size//64))
        scene.render.bake.use_clear = True
        scene.render.bake.use_selected_to_active = False
        me = mesh.copy()
        indices=[min(p.material_index,max(len(me.materials)-1,0)) for p in me.polygons]
        if slot not in indices:
            raise RuntimeError("Baking impossible : aucun polygone utilisé par cette surface.")
        copied = mat.copy()
        copied.use_fake_user = False
        me.materials.clear()
        me.materials.append(copied)
        if any(i!=slot for i in indices):
            dummy_mat=bpy.data.materials.new("LSLife_TMP_BakeOther")
            if bpy.app.version < (5,0,0): dummy_mat.use_nodes=True
            dummy_img=bpy.data.images.new("LSLife_TMP_BakeOther",width=4,height=4,float_buffer=True)
            dummy_img.colorspace_settings.name="Non-Color"
            node=dummy_mat.node_tree.nodes.new("ShaderNodeTexImage");node.image=dummy_img
            dummy_mat.node_tree.nodes.active=node
            me.materials.append(dummy_mat)
        for p,i in zip(me.polygons,indices):
            p.material_index=0 if i==slot else 1
        me.update()
        # Active render UV retains the source mapping; explicit target uv_layer
        # on bake selects the destination.
        me.uv_layers.active = me.uv_layers[uv]
        obj = bpy.data.objects.new("LSLife_TMP_BakeMesh",me)
        scene.collection.objects.link(obj)
        obj.matrix_world = source.matrix_world.copy()
        vl = scene.view_layers[0]
        vl.objects.active = obj
        obj.select_set(True,view_layer=vl)
        vl.update()
        yield scene, obj, copied, vl
    finally:
        if obj:
            bpy.data.objects.remove(obj,do_unlink=True)
        if me and me.users==0:
            bpy.data.meshes.remove(me)
        if copied and copied.users==0:
            bpy.data.materials.remove(copied)
        if dummy_mat and dummy_mat.users==0:
            bpy.data.materials.remove(dummy_mat)
        if dummy_img and dummy_img.users==0:
            bpy.data.images.remove(dummy_img)
        if scene:
            bpy.data.scenes.remove(scene)


def bake_channel(source, mesh, mat, slot, role, size, samples, warn):
    """Return generated linear float image plus UV name. Output image owned by caller."""
    uv = target_uv(mesh)
    image = None
    try:
        with bake_setup(source,mesh,mat,slot,uv,size,samples,warn) as (scene,obj,copied,vl):
            bs = principled(copied)
            tree = copied.node_tree
            output = next(n for n in tree.nodes if n.type=='OUTPUT_MATERIAL' and n.is_active_output)
            image = bpy.data.images.new("LSLife_Baked_"+role,width=size,height=size,alpha=True,float_buffer=True)
            image.colorspace_settings.name = "Non-Color"
            image.generated_color = (0,0,0,0)
            target = tree.nodes.new("ShaderNodeTexImage")
            target.image = image
            for n in tree.nodes:
                n.select = False
            target.select = True
            tree.nodes.active = target
            if role == "normal":
                bake_type = 'NORMAL'
                scene.render.bake.normal_space = 'TANGENT'
            else:
                bake_type = 'EMIT'
                em = tree.nodes.new("ShaderNodeEmission")
                color = em.inputs["Color"]
                strength = em.inputs["Strength"]
                strength.default_value = 1.0
                names = {"color":"Base Color","metal":"Metallic","rough":"Roughness",
                         "spec":"Specular IOR Level","alpha":"Alpha","emit":"Emission Color"}
                if role not in names:
                    raise RuntimeError("Canal de baking inconnu : "+role)
                inp = bs.inputs.get(names[role])
                if inp is None:
                    raise RuntimeError("Entrée introuvable : "+names[role])
                if role in {"metal","rough","spec","alpha"}:
                    # Same implicit colour-to-value conversion as Principled.
                    scalar = tree.nodes.new("ShaderNodeMath"); scalar.operation = 'MULTIPLY'
                    scalar.inputs[1].default_value = 1
                    if inp.is_linked:
                        tree.links.new(inp.links[0].from_socket,scalar.inputs[0])
                    else:
                        scalar.inputs[0].default_value = inp.default_value
                    tree.links.new(scalar.outputs[0],color)
                elif inp.is_linked:
                    tree.links.new(inp.links[0].from_socket,color)
                else:
                    color.default_value = inp.default_value
                if role == "emit":
                    inp = bs.inputs.get("Emission Strength")
                    if inp and inp.is_linked:
                        tree.links.new(inp.links[0].from_socket,strength)
                    elif inp:
                        strength.default_value = inp.default_value
                tree.links.new(em.outputs[0],output.inputs["Surface"])
            with bpy.context.temp_override(scene=scene,view_layer=vl,active_object=obj,
                                           object=obj,selected_objects=[obj],selected_editable_objects=[obj]):
                if not bpy.ops.object.bake.poll():
                    raise RuntimeError("Cycles Bake indisponible dans ce contexte.")
                result = bpy.ops.object.bake(type=bake_type,uv_layer=uv)
                if 'FINISHED' not in result:
                    raise RuntimeError("Cycles Bake annulé.")
            px = np.empty(size*size*4,np.float32)
            image.pixels.foreach_get(px)
            if not np.all(np.isfinite(px)):
                raise RuntimeError("Baking : valeurs non finies.")
            image.update()
        return image, uv
    except Exception:
        if image and image.users==0:
            bpy.data.images.remove(image)
        raise
