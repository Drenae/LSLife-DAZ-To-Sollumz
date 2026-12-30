# -*- coding: utf-8 -*-
"""
Renomme les materiaux et textures DDS de props Sollumz deja convertis.
Blender > Object Mode > selection du/des mesh(es) ou de leur Drawable
> Scripting > Open > Run Script. Sauvegarder le .blend avant.
Copies binaires des DDS sur E:, sans conversion. Aucun fichier source efface.
Les noms internes des shaders, samplers, UV, geometries, indices, embedded
et autres parametres du shader sont conserves.
Si les textures sont externes, reexporter YDR et YTD avec les nouveaux noms.
"""
import bpy
import re
import unicodedata
from pathlib import Path
from datetime import datetime
import hashlib

# ========================= REGLAGES =========================
ASSET_PREFIX = ""  # vide = derive du nom de l'objet actif (03_Nami -> nami)
OUTPUT_ROOT = Path(r"E:\Blender\DAZ_Sollumz\Renamed")
PREVIEW_ONLY = False  # True : afficher les futurs noms sans modifier le .blend
# ============================================================

def safe_name(name, maxlen=46):
    name = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return (re.sub(r"[^a-z0-9_]+", "_", name.lower()).strip("_") or "prop")[:maxlen]

def compact_asset(value):
    """Prefixe court, stable et lisible dans Blender et CodeWalker."""
    s = re.sub(r"\.\d+$", "", str(value))
    s = safe_name(s, 150)
    s = re.sub(r"^lslife_(?:prop_)?", "", s)
    s = re.sub(r"^(?:\d+_)+", "", s)
    s = re.sub(r"_(?:mesh|model|drawable)(?:_\d+)?$", "", s)
    s = re.sub(r"^xi_cws_", "", s)
    return (s[:20].rstrip("_") or "prop")


def compact_label(value, asset):
    raw = re.sub(r"\.\d+$", "", str(value))
    s = safe_name(raw, 150)
    # Anciens noms issus des V1/V2/V3 : prefixe prop + index + nom DAZ.
    old = re.match(r"^lslife_prop_.*?_\d{2,}_(.+)_mat(?:_\d+)?$", s)
    if old:
        s = old.group(1)
    # Enlever indices et versions DAZ (5_face_1_0_0_8, Blade_MAT-1).
    s = re.sub(r"(?:_\d+)+$", "", s)
    s = re.sub(r"_(?:mat|material)$", "", s)
    s = re.sub(r"^(?:\d+_)+", "", s)
    if s.startswith(asset + "_"):
        s = s[len(asset)+1:]
    # Surfaces DAZ souvent prefixees par le nom complet du produit.
    for role in ("eye_left", "eye_right", "fingernails", "toenails", "blade",
                 "handle", "hilt", "guard", "scabbard", "head", "face",
                 "body", "legs", "arms", "hair", "top", "mouth", "shadow"):
        if s == role or s.endswith("_" + role):
            s = role
            break
    return s[:18].rstrip("_") or "mat"


def used_names():
    mats = {m.name.casefold() for m in bpy.data.materials}
    imgs = set()
    for im in bpy.data.images:
        imgs.add(Path(im.name).stem.casefold())
        if im.filepath:
            imgs.add(Path(im.filepath.replace("\\", "/")).stem.casefold())
    return mats, imgs


def allocate_material_name(asset, label, occupied_mats, occupied_imgs):
    base = asset + "_" + compact_label(label, asset)
    name = base
    i = 2
    while (name.casefold() in occupied_mats or
           any((name + "_" + role).casefold() in occupied_imgs for role in ("d", "n", "s"))):
        name = f"{base}_{i:02}"
        i += 1
    occupied_mats.add(name.casefold())
    occupied_imgs.update((name + "_" + role).casefold() for role in ("d", "n", "s"))
    return name


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def object_meshes(obj):
    if obj.type != "MESH":
        return set()
    meshes = {obj.data} if obj.data else set()
    lods = getattr(obj, "sz_lods", None)
    if lods:
        for level in ("very_high", "high", "medium", "low", "very_low"):
            lod = getattr(lods, level, None)
            if lod is not None and lod.mesh is not None:
                meshes.add(lod.mesh)
    return meshes


def shader_nodes(mat):
    if mat and mat.node_tree and getattr(getattr(mat, "shader_properties", None), "filename", ""):
        return [n for n in mat.node_tree.nodes
                if n.type == "TEX_IMAGE" and n.image and hasattr(n, "texture_properties")]
    return []


def image_bytes(img):
    require(not img.is_dirty, f"{img.name}: texture modifiee en memoire. Sauvegarder d'abord en DDS.")
    require(img.source == "FILE", f"{img.name}: source non prise en charge : {img.source}.")
    packed = img.packed_file
    if packed:
        data = bytes(packed.data)
        require(data[:4] == b"DDS ", f"{img.name}: fichier integre non DDS. Aucune conversion faite.")
    else:
        path = Path(bpy.path.abspath(img.filepath, library=img.library))
        require(path.is_file() and path.suffix.casefold() == ".dds",
                f"{img.name}: fichier DDS source introuvable : {path}")
        data = path.read_bytes()
    require(len(data) >= 128 and data[:4] == b"DDS ", f"{img.name}: DDS invalide.")
    return data


def sampler_suffix(name):
    roles = {"diffusesampler":"d", "bumpsampler":"n", "specsampler":"s",
             "emissivesampler":"e", "detailsampler":"detail", "environmentsampler":"env"}
    return roles.get(name.casefold(), safe_name(re.sub("sampler", "", name, flags=re.I), 12))


def run():
    require(bpy.context.mode == "OBJECT", "Passer en Object Mode.")
    selected = list(bpy.context.selected_objects)
    active = bpy.context.active_object
    require(selected and active, "Selectionner un prop Sollumz.")
    candidates = set(selected)
    for o in selected:
        candidates.update(o.children_recursive)
    objs = sorted([o for o in candidates if o.type == "MESH" and
                   any(shader_nodes(m) for mesh in object_meshes(o) for m in mesh.materials)],
                  key=lambda o: o.name)
    require(objs, "Aucun mesh avec materiaux Sollumz contenant des textures.")
    require(all(o.library is None for o in objs), "Objet lie a une bibliotheque : rendre local d'abord.")
    # Garde-fou : ne pas toucher les meshes d'objets hors selection.
    meshes = set().union(*(object_meshes(o) for o in objs))
    for other in bpy.data.objects:
        if other not in objs and meshes.intersection(object_meshes(other)):
            raise RuntimeError(f"Mesh partage avec {other.name}. Selectionner aussi cet objet, "
                               "ou rendre les meshes independants d'abord.")
    for o in objs:
        require(all(s.link == "DATA" for s in o.material_slots),
                f"{o.name}: slots lies a l'objet, pas au mesh. Renommage annule par securite.")
    require(all(mesh.library is None for mesh in meshes), "Mesh lie a une bibliotheque : rendre local.")
    asset = compact_asset(ASSET_PREFIX or active.name)
    occupied_mats, occupied_imgs = used_names()
    materials = list(dict.fromkeys(m for mesh in sorted(meshes, key=lambda me: me.name)
                                   for m in mesh.materials if shader_nodes(m)))
    renames = {}
    planned_images = {}
    # Preparer TOUS les noms, sans toucher a la scene.
    for old in materials:
        new_name = allocate_material_name(asset, old.name, occupied_mats, occupied_imgs)
        renames[old] = new_name
        print(f"[Sollumz] {old.name} -> {new_name}")
        for n in shader_nodes(old):
            img = n.image
            if img in planned_images:
                continue
            base = new_name + "_" + sampler_suffix(n.name)
            stem = base
            i = 2
            # d/n/s sont deja reserves par allocate_material_name pour ce materiau.
            role = sampler_suffix(n.name)
            if role in {"d","n","s"}:
                occupied_imgs.discard(base.casefold())
            while stem.casefold() in occupied_imgs:
                stem = f"{base}_{i:02}"; i += 1
            occupied_imgs.add(stem.casefold())
            planned_images[img] = stem + ".dds"
            print(f"    {img.name} -> {stem}.dds")
    if PREVIEW_ONLY:
        print("[Sollumz] Previsualisation uniquement, aucune modification.")
        return
    out = OUTPUT_ROOT / (asset + "_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    out.mkdir(parents=True, exist_ok=False)
    images = {}
    replacements = {}
    changes = []
    external = False
    try:
        # Copier les DDS octet pour octet et charger les nouveaux datablocks.
        for old, filename in planned_images.items():
            dest = out / filename
            data = image_bytes(old)
            dest.write_bytes(data)
            require(hashlib.sha256(dest.read_bytes()).digest() == hashlib.sha256(data).digest(),
                    f"Copie DDS differente : {filename}")
            new = bpy.data.images.load(str(dest), check_existing=False)
            images[old] = new
            new.name = filename
            require(new.name == filename, f"Nom en conflit : {filename}")
            new.colorspace_settings.name = old.colorspace_settings.name
            new.alpha_mode = old.alpha_mode
            # Conserver les ID properties et options Sollumz si presentes.
            for k in old.keys():
                new[k] = old[k]
            for k in ("sz_is_hd", "sz_hd_size"):
                if hasattr(old, k) and hasattr(new, k):
                    setattr(new, k, getattr(old, k))
            require(tuple(new.size) == tuple(old.size), f"Resolution differente : {filename}")
            # Un fichier source packe doit rester disponible dans le .blend.
            if old.packed_file:
                new.pack()
        # Copier les materiaux : les objets hors selection continuent d'utiliser
        # leurs materiaux et images originaux, meme s'ils etaient partages.
        for old, name in renames.items():
            new = old.copy()
            replacements[old] = new
            new.name = name
            require(new.name == name, f"Nom de materiau en conflit : {name}")
            require(new.shader_properties.filename == old.shader_properties.filename,
                    f"Shader modifie : {name}")
            for n in shader_nodes(old):
                nn = new.node_tree.nodes.get(n.name)
                require(nn is not None, f"Sampler introuvable : {n.name}")
                nn.image = images[n.image]
                require(nn.texture_properties.embedded == n.texture_properties.embedded,
                        f"Option Embedded modifiee : {name}/{n.name}")
                external |= not n.texture_properties.embedded
        # Changer uniquement les references des slots, sans les reordonner.
        for mesh in meshes:
            for i, old in enumerate(mesh.materials):
                if old in replacements:
                    changes.append((mesh, i, old))
                    mesh.materials[i] = replacements[old]
    except Exception:
        for mesh, i, old in reversed(changes):
            mesh.materials[i] = old
        for mat in replacements.values():
            if mat.users == 0:
                bpy.data.materials.remove(mat)
        for img in images.values():
            if img.users == 0:
                bpy.data.images.remove(img)
        print("[Sollumz] Renommage annule. Les textures d'origine sont intactes.")
        raise
    print(f"[Sollumz] OK : {len(replacements)} materiaux, {len(images)} DDS, {len(objs)} mesh(es).")
    print(f"[Sollumz] Textures : {out}")
    if external:
        print("[Sollumz] Textures externes : reexporter les YDR et recreer/exporter les YTD correspondants.")
    print("[Sollumz] Aucun ancien DDS supprime. Aucun export automatique.")


if __name__ == "__main__":
    run()
