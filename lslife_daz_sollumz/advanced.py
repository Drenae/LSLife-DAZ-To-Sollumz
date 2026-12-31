"""Material conversion extensions; conservative fallback when fidelity is uncertain."""
import bpy
import numpy as np
from . import baking, surface


def active_emission(bs):
    if not bs:
        return False
    c=bs.inputs.get("Emission Color"); s=bs.inputs.get("Emission Strength")
    return bool(c and s and (c.is_linked or any(v>0.0001 for v in c.default_value[:3]))
                and (s.is_linked or s.default_value>0.0001))


def used_slot(mesh,slot):
    return any(min(p.material_index,max(len(mesh.materials)-1,0))==slot for p in mesh.polygons)


def bake_images_ready(core,mat):
    # Missing paths cannot silently turn pink during Cycles baking.
    for n in core.all_image_nodes(mat.node_tree):
        img=n.image
        if img.source not in {'FILE','GENERATED'}:
            raise RuntimeError(f"Baking non pris en charge pour {img.name} ({img.source}).")
        if img.source=='FILE' and not img.packed_file and not img.is_dirty:
            from pathlib import Path
            path=Path(bpy.path.abspath(img.filepath,library=img.library))
            if not path.is_file():
                raise RuntimeError(f"Relier le fichier {img.name} dans Blender avant le baking.")


def bake_map(core,source,mesh,mat,slot,role):
    core.say(f"  Baking Cycles : {mat.name} / {role} ({core.BAKE_SIZE}px).")
    bake_images_ready(core,mat)
    image,uv=baking.bake_channel(source,mesh,mat,slot,role,core.BAKE_SIZE,core.BAKE_SAMPLES,core.warn)
    core.TEMP_IMAGES.append(image)
    # Node in a temporary material acts as the normal V4.1 image pair.
    holder=bpy.data.materials.new("LSLife_TMP_"+role)
    if bpy.app.version < (5,0,0): holder.use_nodes=True
    core.TEMP_MATS.append(holder)
    node=holder.node_tree.nodes.new('ShaderNodeTexImage'); node.image=image
    uv_node=holder.node_tree.nodes.new('ShaderNodeUVMap'); uv_node.uv_map=uv
    holder.node_tree.links.new(uv_node.outputs["UV"],node.inputs["Vector"])
    return (node,"Color"),uv


def simple_baked_plan(core,mat,mesh,source,slot,bs):
    if not bs:
        raise RuntimeError("Shader non Principled ou mélange de BSDF : baking manuel requis.")
    if not used_slot(mesh,slot):
        raise RuntimeError("Matériau complexe non utilisé par des faces : retirer son slot inutilisé.")
    uv=baking.target_uv(mesh)
    if not uv:
        raise RuntimeError("Graphe complexe sans UV : dépliage UV préalable requis.")
    def value(key,default):
        s=bs.inputs.get(key); return s.default_value if s is not None else default
    plan=dict(maps={},uv=uv,color=tuple(value("Base Color",(0.8,0.8,0.8,1))),
              metal=float(value("Metallic",0)),rough=float(value("Roughness",.5)),
              spec=float(value("Specular IOR Level",.5)),alpha=float(value("Alpha",1)),
              label=mat.name,alpha_mode=core.ALPHA_MODE)
    for role, name in (("color","Base Color"),("metal","Metallic"),("rough","Roughness"),
                       ("spec","Specular IOR Level"),("alpha","Alpha"),("normal","Normal")):
        s=bs.inputs.get(name)
        if s and s.is_linked:
            # All linked channels target the same existing UV; preserves mixing and mapping.
            p,_=bake_map(core,source,mesh,mat,slot,role)
            plan["maps"][role]=p
            if role=="alpha":
                plan["alpha"]=1.0 # bake includes all opacity factors
    core.warn(f"{mat.name}: graphe évalué par baking sur {uv} ; les UV superposées/miroir peuvent produire des artefacts.")
    return plan


def emission_info(core,mat,mesh,source,slot,plan,bs):
    if not active_emission(bs):
        return None
    if not core.CONVERT_EMISSION:
        core.warn(f"{mat.name}: emission ignorée (option désactivée).")
        return None
    c=bs.inputs["Emission Color"]; strength=bs.inputs["Emission Strength"]
    try:
        # Simple texture/constant: avoid Cycles if possible and preserve pixels.
        same=False
        direct=core.direct(c)
        direct_uv=None
        if direct:
            try: direct_uv=core.uv_for_node(direct[0],mesh)
            except RuntimeError: pass
        base=core.direct(bs.inputs["Base Color"])
        # If BaseColor and emission are the same map, a full-surface emissive
        # shader can use that diffuse. Independent masks require a real sampler.
        if not c.is_linked and not strength.is_linked:
            rgb=np.array(c.default_value[:3],np.float32)*float(strength.default_value)
            a=np.broadcast_to(rgb,(4,4,3)).copy()
            same=not bs.inputs["Base Color"].is_linked and np.allclose(c.default_value[:3],plan["color"][:3],atol=1e-4)
        elif direct and not strength.is_linked and direct_uv is not None and direct_uv==plan["uv"]:
            p=core.get_pixels(direct)
            if direct[1]=="Alpha":
                a=np.repeat(p[:,:,3:4],3,axis=2)
            else:
                a=p[:,:,:3]
                img=core.src_image(direct)
                if not (img.is_float and (img.source=='GENERATED' or img.is_dirty)):
                    if img.colorspace_settings.name not in {'Non-Color','Raw','Linear','Linear Rec.709'}:
                        a=core.from_srgb(a)
            a=np.maximum(a*float(strength.default_value),0)
            same=bool(base and core.src_image(base)==core.src_image(direct) and base[1]==direct[1] and "color" in plan["maps"] and core.src_image(plan["maps"]["color"])==core.src_image(direct))
        elif core.AUTO_BAKE and used_slot(mesh,slot):
            pair,uv=bake_map(core,source,mesh,mat,slot,"emit")
            if uv!=plan["uv"]:
                raise RuntimeError("UV d'émission incompatibles avec les UV de sortie.")
            a=core.get_pixels(pair)[:,:,:3]
        else:
            raise RuntimeError("Graphe d'émission complexe : activer le baking ou vérifier les UV.")
        # Reduce before constructing other buffers. 8-bit DDS can't store HDR;
        # store a normalized map and retain the multiplier in the report.
        a=np.nan_to_num(np.maximum(a,0),nan=0,posinf=0,neginf=0)
        h,w=a.shape[:2]
        size=core.capped_texture_size((w,h))
        if size!=(w,h):
            a=np.stack([core.resize(a[:,:,i],size) for i in range(3)],axis=2)
        peak=float(np.max(a))
        if peak<0.0001:
            return None
        mult=max(1.,peak)
        # When emission is proportional to diffuse, retain actual strength
        # instead of using maximum pixel as the strength for a shared map.
        shared_mult=float(strength.default_value) if same else mult
        if "metal" in plan["maps"] or plan["metal"]>core.METAL_BLACK_THRESHOLD or "ao" in plan["maps"]:
            same=False
        return dict(rgb=a/mult,mult=mult,same_base=same,shared_mult=shared_mult)
    except Exception as e:
        core.warn(f"{mat.name}: emission non convertie ({e}). Les autres canaux sont conservés.")
        return None


def adapted_plan(core,mat,mesh,source,slot,bs):
    """Retain direct maps and constants. Bake only actual scalar/color expressions.
    Ignore disconnected images in the translated copy (e.g. coat maps).
    """
    uv=baking.target_uv(mesh)
    def value(key,default):
        sock=bs.inputs.get(key)
        return sock.default_value if sock is not None else default
    plan=dict(maps={},uv=uv,color=tuple(value("Base Color",(.8,.8,.8,1))),
              metal=float(value("Metallic",0)),rough=float(value("Roughness",.5)),
              spec=float(value("Specular IOR Level",.5)),alpha=float(value("Alpha",1)),
              label=mat.name,alpha_mode=core.ALPHA_MODE)
    def direct_map(sock):
        if sock is None or not sock.is_linked:
            return None
        pair=core.direct(sock)
        if pair:
            try:
                if core.uv_for_node(pair[0],mesh)==uv and uv:
                    return pair
            except RuntimeError:
                pass
        return None
    def bake(role):
        if not core.AUTO_BAKE:
            raise RuntimeError(f"{mat.name}: canal {role} complexe ; activer Automatic Baking.")
        return bake_map(core,source,mesh,mat,slot,role)[0]
    for role,name in (("color","Base Color"),("metal","Metallic"),("rough","Roughness"),
                      ("spec","Specular IOR Level"),("alpha","Alpha")):
        inp=bs.inputs.get(name)
        if inp is None or not inp.is_linked:
            continue
        pair=direct_map(inp)
        # One direct image is retained as-is; complex expression actually baked.
        plan["maps"][role]=pair if pair else bake(role)
        if role=="alpha":
            plan["alpha"]=1.
    normal=bs.inputs.get("Normal")
    if normal and normal.is_linked:
        n=surface.origin(normal)
        # Preserve existing normal/height maps, exactly as with ordinary props.
        # Unknown procedural / layered relief is evaluated through Cycles.
        height=normal_pair=None
        needs_normal_bake=False
        if n and n.node.type=="BUMP":
            bump=n.node
            height=direct_map(bump.inputs.get("Height"))
            if not height: needs_normal_bake=True
            n=surface.origin(bump.inputs.get("Normal"))
        if n is not None:
            if n.node.type=="NORMAL_MAP" and n.node.space=="TANGENT":
                normal_pair=direct_map(n.node.inputs.get("Color"))
                if not normal_pair: needs_normal_bake=True
                if n.node.uv_map and n.node.uv_map!=uv: needs_normal_bake=True
                strength=n.node.inputs.get("Strength")
                if strength and (strength.is_linked or abs(strength.default_value-1)>1e-6): needs_normal_bake=True
            else:
                needs_normal_bake=True
        if needs_normal_bake or not (height or normal_pair):
            plan["maps"]["normal"]=bake("normal")
        else:
            if height: plan["maps"]["height"]=height
            if normal_pair: plan["maps"]["normal"]=normal_pair
            if height and normal_pair and not core.HEIGHT_WITH_NORMAL:
                core.warn(f"{mat.name}: normal existante prioritaire ; Height conservée dans la source.")
    # Constant transparency must override any unused texture alpha.
    plan["explicit_alpha"]=True
    plan["force_spec"]=plan["spec"]>.001
    return plan


def inspect(core,mat,mesh,source,slot):
    original=mat
    mat,adapted=surface.normalize(core,mat)
    bs=baking.principled(mat)
    if adapted and not bs:
        raise RuntimeError(f"{original.name}: traduction de surface incomplète.")
    if bs and core.AUTO_BAKE and used_slot(mesh,slot):
        # V4.1 takes normal/bump images directly; detect truly procedural
        # branches without forcing a bake of every ordinary DAZ material.
        normal=bs.inputs.get("Normal")
        need_bake=bool(normal and normal.is_linked and normal.links[0].from_node.type not in {'NORMAL_MAP','BUMP','TEX_IMAGE'})
    else:
        need_bake=False
    try:
        if adapted:
            plan=adapted_plan(core,mat,mesh,source,slot,bs)
        elif need_bake:
            raise RuntimeError("Normal complexe : baking requis.")
        else:
            plan=core.inspect_material(mat,mesh)
    except RuntimeError as err:
        if adapted or not (core.AUTO_BAKE and bs and ("bak" in str(err).lower() or "procedural" in str(err).lower())):
            raise
        core.say(f"  {mat.name}: {err} -> baking automatique.")
        plan=simple_baked_plan(core,mat,mesh,source,slot,bs)
    if original:
        plan["label"]=original.name
    if mat and core.APPLY_AO and mat.node_tree:
        matches=[n for n in core.all_image_nodes(mat.node_tree)
                 if core.role_from_name(n)=="ao"]
        unique={n.image.as_pointer():n for n in matches}
        if len(unique)==1:
            n=next(iter(unique.values()))
            try:
                if core.uv_for_node(n,mesh)==plan["uv"]:
                    plan["maps"]["ao"]=(n,"Color")
                    core.warn(f"{mat.name}: AO multipliée dans la diffuse (option activée).")
                else:
                    core.warn(f"{mat.name}: AO ignorée : UV différentes.")
            except RuntimeError as e:
                core.warn(str(e))
        elif len(unique)>1:
            core.warn(f"{mat.name}: plusieurs cartes AO, aucune combinaison automatique.")
    # Transmission is a BSDF effect; only offer a conservative alpha approximation.
    if bs:
        trans=bs.inputs.get("Transmission Weight")
        if core.GLASS_APPROX and trans and not trans.is_linked and trans.default_value>.001:
            plan["alpha"]=min(plan["alpha"],max(.05,1-float(trans.default_value)*.75))
            if plan["alpha_mode"]=="AUTO":
                plan["alpha_mode"]="ALPHA"
            core.warn(f"{mat.name}: verre approché par transparence alpha, pas de réfraction physique.")
        elif core.GLASS_APPROX and trans and trans.is_linked:
            core.warn(f"{mat.name}: transmission texturée non traduite ; la transparence existante reste inchangée.")
    if plan["alpha_mode"]=="AUTO" and "alpha" in plan["maps"] and core.AUTO_CUTOUT:
        values=core.channel(plan["maps"]["alpha"])
        if np.any(values<.04) and np.any(values>.96) and np.mean((values<.04)|(values>.96))>.98:
            plan["alpha_mode"]="CUTOUT"
            plan["auto_cutout"]=True
            core.say(f"  {plan['label']}: masque quasi binaire -> CUTOUT.")
    plan["emission"]=emission_info(core,mat,mesh,source,slot,plan,bs)
    return plan
