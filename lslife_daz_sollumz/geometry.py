"""Optional generated LOD meshes / simple bounding box collisions."""
import bpy
import importlib


def make_lods(core,model,props,col):
    lods=getattr(model,"sz_lods",None)
    level=getattr(props,"LODLevel",None)
    if not lods or not level:
        raise RuntimeError("API LOD Sollumz indisponible.")
    high=model.data
    if len(high.polygons)<8:
        core.say(f"  {model.name}: LOD ignorés (maillage très simple).")
        return
    for name,ratio in (("MEDIUM",core.MEDIUM_RATIO),("LOW",core.LOW_RATIO)):
        if not hasattr(level,name):
            raise RuntimeError(f"LOD {name} absent de cette version Sollumz.")
        tmp=bpy.data.objects.new("LSLife_TMP_Decimate",high)
        col.objects.link(tmp)
        try:
            mod=tmp.modifiers.new("LSLife_Decimate","DECIMATE")
            mod.decimate_type='COLLAPSE';mod.ratio=ratio
            bpy.context.view_layer.update()
            deps=bpy.context.evaluated_depsgraph_get()
            mesh=bpy.data.meshes.new_from_object(tmp.evaluated_get(deps),preserve_all_data_layers=True,depsgraph=deps)
            core.CREATED_MESHES.append(mesh)
            if not len(mesh.polygons) or not len(mesh.vertices):
                raise RuntimeError("Décimation vide : "+model.name)
            mesh.name=model.name+"_"+name.lower()
            lod=lods.get_lod(getattr(level,name))
            lod.mesh=mesh
            core.say(f"  LOD {name}: {len(mesh.polygons)} faces (High {len(high.polygons)}).")
        finally:
            bpy.data.objects.remove(tmp,do_unlink=True)
    if model.data!=high:
        raise RuntimeError("LOD High a changé, conversion annulée.")


def make_collision(core,parent,models,props,dh,col):
    """Use installed Sollumz helper to convert simple boxes, never visual mesh."""
    root=dh.__name__.split(".tools.")[0]
    bh=importlib.import_module(root+".tools.boundhelper")
    build=getattr(bh,"convert_objs_to_single_composite",None)
    bound_type=getattr(props.SollumType,"BOUND_GEOMETRYBVH",None)
    preset=getattr(bpy.context.scene,"sz_default_flag_preset_name",None)
    if not callable(build) or not bound_type or preset is None:
        raise RuntimeError("API collision Sollumz compatible introuvable (désactiver Collision).")
    # Keep snapshots: helper can create or replace objects internally.
    old_objects={o.as_pointer() for o in bpy.data.objects}
    old_meshes={m.as_pointer() for m in bpy.data.meshes}
    old_mats={m.as_pointer() for m in bpy.data.materials}
    boxes=[]
    try:
        for i,model in enumerate(models,1):
            # Use local axis-aligned bounds with minimum thickness on flat props.
            bb=list(model.bound_box)
            low=[min(v[a] for v in bb) for a in range(3)]
            high=[max(v[a] for v in bb) for a in range(3)]
            for a in range(3):
                if high[a]-low[a]<.01:
                    mid=(high[a]+low[a])*.5;low[a]=mid-.005;high[a]=mid+.005
            x,y,z=low; X,Y,Z=high
            verts=[(x,y,z),(X,y,z),(X,Y,z),(x,Y,z),(x,y,Z),(X,y,Z),(X,Y,Z),(x,Y,Z)]
            faces=[(3,2,1,0),(4,5,6,7),(0,1,5,4),(1,2,6,5),(2,3,7,6),(3,0,4,7)]
            mesh=bpy.data.meshes.new(parent.name+f"_box_{i}");mesh.from_pydata(verts,[],faces);mesh.update()
            box=bpy.data.objects.new(mesh.name,mesh);col.objects.link(box)
            box.matrix_world=model.matrix_world.copy()
            boxes.append(box)
        bpy.context.view_layer.update()
        with bpy.context.temp_override(collection=col):
            composite=build(boxes,bound_type,preset)
        if not composite:
            raise RuntimeError("Sollumz n'a pas créé de Bound Composite.")
        world=composite.matrix_world.copy()
        composite.parent=parent;composite.matrix_world=world
        composite.name=parent.name+".col"
        core.warn("Collision : boîtes simplifiées englobantes ; vérifier le matériau, les flags et l'encombrement dans CodeWalker.")
    finally:
        core.CREATED_OBJECTS.extend(o for o in bpy.data.objects if o.as_pointer() not in old_objects)
        core.CREATED_MESHES.extend(m for m in bpy.data.meshes if m.as_pointer() not in old_meshes)
        core.CREATED_MATS.extend(m for m in bpy.data.materials if m.as_pointer() not in old_mats)
