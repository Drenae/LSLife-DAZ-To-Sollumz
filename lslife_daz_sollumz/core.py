# -*- coding: utf-8 -*-
"""
LS Life DAZ to Sollumz V5 | Convertisseur de props statiques GTA V Legacy / FiveM.
Blender > Scripting > Open > Run Script, avec les meshes du prop selectionnes.
Les meshes/materiaux sources et fichiers DAZ ne sont pas modifies.
Les originaux sont seulement masques si HIDE_ORIGINALS=True.
Pas de collision ni d'export auto. Props statiques uniquement.
Les shaders complexes, UDIM, mapping non UV ou poses necessitent une adaptation.
V3 : DDS BC1/BC3 + maximum 1024 px par defaut pour les petits props.
Aucun changement des meshes ou des UV. Les fichiers source restent intacts.
MAX_TEXTURE_SIZE=0 conserve la resolution native ; DDS_MODE="LOSSLESS_8BIT"
evite la compression BC, mais les cartes derivees et la quantification 8 bits
peuvent toujours modifier les pixels.
V2 : correction locale de la Diffuse selon Metallic (en espace lineaire).
Le fichier couleur DAZ reste intact ; seuls les pixels du DDS derive sont adaptes.
Specular et Normal identiques a V1 pour isoler la correction.
La reduction de resolution et la compression BC sont avec pertes.
V5 : ajoute baking, analyse Emission et sélection de shaders compatible,
DDS dédupliqués, options LOD et collision. V4.1 reste la base des voies directes.
V4 : noms courts des materiaux et DDS ; sortie et fichiers temporaires sur E:.
Les DDS restent dans E:/Blender/DAZ_Sollumz/<nom>_<date>/textures.
"""
import bpy
import numpy as np
from pathlib import Path
from datetime import datetime
import importlib
import sys
import re
import os
import shutil
import struct
import subprocess
import tempfile
import traceback
import unicodedata
import hashlib
from . import advanced, geometry, selection
from mathutils import Matrix

ENGINE_VERSION = (5, 1, 3)  # Layered surface compatibility release

# ========================= REGLAGES =========================
TEXCONV = Path(r"C:\Tools\DirectXTex\texconv.exe")
OUTPUT_ROOT = Path(r"E:\Blender\DAZ_Sollumz")
DAZ_TEXTURE_ROOTS = [
    Path(r"E:\Daz3D\Applications\Data\DAZ 3D\My DAZ 3D Library\Runtime\Textures"),
]
PROP_NAME = ""                   # vide = nom de l'objet actif
MATERIAL_PREFIX = ""             # vide = derive du nom du prop ; ex. "nami"
DDS_MODE = "BC"                   # BC1/DXT1 et BC3/DXT5 ; ou "LOSSLESS_8BIT"
MAX_TEXTURE_SIZE = 1024           # 512 / 1024 / 2048 / 4096 ; 0 = resolution source
# La limite concerne le plus grand cote. Les proportions sont conservees.
EMBED_TEXTURES = True
HIDE_ORIGINALS = True
INTERIOR_PROP = True              # Color 1 vert si absent (rouge pour exterieur)
FREEZE_MODIFIERS = False          # True = fige la geometrie evaluee (peut changer vertices)
METAL_DIFFUSE_COMPENSATION = 0.85 # 0 = rendu V1 ; 0.85 = conserve 15 % du diffus lineaire des metaux purs
METAL_BLACK_THRESHOLD = 0.02     # protege les zones non metalliques contre les artefacts JPEG
HEIGHT_WITH_NORMAL = False       # True = ajoute le relief Height a la Normal (approx.)
HEIGHT_STRENGTH = 2.0            # amplitude du gradient en pixels, ajustable
FLIP_NORMAL_GREEN = False         # precedent katana: False, ne pas inverser par defaut
ALPHA_MODE = "AUTO"               # AUTO / ALPHA / CUTOUT / OPAQUE
ALLOW_APPROX_COMPLEX = False      # garde-fou strict
AUTO_BAKE = True
BAKE_SIZE = 1024
BAKE_SAMPLES = 8
CONVERT_EMISSION = True
APPLY_AO = False
AUTO_CUTOUT = True
GLASS_APPROX = False
DEDUP_DDS = True
DEDUP_MATS = False
GEN_LODS = False
MEDIUM_RATIO = .5
LOW_RATIO = .2
GEN_COLLISION = False
# ============================================================

LOG = []
WARNINGS = []
INDEX = None
CREATED_IMAGES = []
CREATED_MATS = []
CREATED_MESHES = []
CREATED_OBJECTS = []
CREATED_COLLECTIONS = []
CACHE = {}
DDS_CACHE = {}
TEMP_IMAGES = []
TEMP_MATS = []
LAST_RESULT = {}

def reset_run():
    global INDEX
    INDEX = None
    for seq in (LOG,WARNINGS,CREATED_IMAGES,CREATED_MATS,CREATED_MESHES,
                CREATED_OBJECTS,CREATED_COLLECTIONS,TEMP_IMAGES,TEMP_MATS):
        seq.clear()
    CACHE.clear(); DDS_CACHE.clear(); LAST_RESULT.clear()

def cleanup_temporaries():
    for mat in TEMP_MATS:
        try:
            if mat.users==0: bpy.data.materials.remove(mat)
        except ReferenceError: pass
    for img in TEMP_IMAGES:
        try:
            if img.users==0: bpy.data.images.remove(img)
        except ReferenceError: pass
    TEMP_MATS.clear(); TEMP_IMAGES.clear()



def say(msg):
    s = str(msg)
    LOG.append(s)
    print("[DAZ > Sollumz]", s, flush=True)


def warn(msg):
    WARNINGS.append(str(msg))
    say("ATTENTION : " + str(msg))


def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)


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
    if s == asset:
        s = "mat"
    elif s.startswith(asset + "_"):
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
           any((name + "_" + role).casefold() in occupied_imgs for role in ("d", "n", "s", "e"))):
        name = f"{base}_{i:02}"
        i += 1
    occupied_mats.add(name.casefold())
    occupied_imgs.update((name + "_" + role).casefold() for role in ("d", "n", "s", "e"))
    return name



def find_api():
    # Deux organisations du code Sollumz (addon classique et extension recente).
    modules = [n for n in sys.modules if n.lower().endswith(
        (".ydr.gta5.shader_materials", ".ydr.shader_materials")) and "sollumz" in n.lower()]
    roots = [n.split(".ydr.")[0] for n in modules]
    roots += [n for n in bpy.context.preferences.addons.keys() if "sollumz" in n.lower()]
    for root in dict.fromkeys(roots):
        try:
            sm = None
            for suffix in (".ydr.gta5.shader_materials", ".ydr.shader_materials"):
                try:
                    sm = importlib.import_module(root + suffix)
                    if callable(getattr(sm, "create_shader", None)):
                        break
                except ImportError:
                    continue
            require(sm and callable(getattr(sm, "create_shader", None)), "create_shader introuvable")
            props = importlib.import_module(root + ".sollumz_properties")
            dh = importlib.import_module(root + ".tools.drawablehelper")
            mh = importlib.import_module(root + ".tools.meshhelper")
            require(callable(getattr(dh, "convert_obj_to_model", None)), "convert_obj_to_model introuvable")
            say("API Sollumz : " + root)
            return sm, props, dh, mh
        except Exception as exc:
            say(f"API {root} : {exc}")
    raise RuntimeError("Sollumz doit etre installe et active. API compatible introuvable.")


def resolve_file(img):
    global INDEX
    if img.packed_file:
        return None
    if img.source not in {"FILE", "GENERATED"}:
        raise RuntimeError(f"{img.name}: source {img.source} non prise en charge (UDIM, video...).")
    if img.source == "GENERATED" or img.is_dirty:
        return None
    if not img.filepath:
        return None
    path = Path(bpy.path.abspath(img.filepath, library=img.library))
    if path.is_file():
        return path
    if INDEX is None:
        INDEX = {}
        for root in DAZ_TEXTURE_ROOTS:
            if root.is_dir():
                say(f"Recherche des textures manquantes dans {root}")
                for parent, _, names in os.walk(root):
                    for name in names:
                        INDEX.setdefault(name.casefold(), []).append(Path(parent) / name)
    candidates = INDEX.get(path.name.casefold(), [])
    require(len(candidates) == 1, f"Texture introuvable ou ambigue : {path} ({len(candidates)} correspondance(s)).")
    say(f"Texture retrouvee : {candidates[0]}")
    return candidates[0]


def role_from_name(node):
    img = node.image
    # Tester uniquement les noms de fichier/noeud, pas les dossiers communs.
    name = " ".join((node.name, node.label, img.name, Path(img.filepath or "").name)).lower()
    tokens = set(re.findall(r"[a-z0-9]+", name))
    aliases = {
        "normal": {"normal","norm","norml","nrm","normalmap"},
        "height": {"height","hght","bump","displacement","disp"},
        "metal": {"metal","metallic","metalness","met"},
        "rough": {"rough","roughness","rgh"},
        "gloss": {"gloss","glossiness","smoothness"},
        "spec": {"spec","specular","specularity"},
        "alpha": {"alpha","opacity","opac","cutout","maskopacity","transparency"},
        "ao": {"ao","ambientocclusion","occlusion"},
        "color": {"col","color","colour","basecolor","albedo","diffuse","diff","basecolour","d"},
        "emit": {"emission","emissive","emit"},
    }
    for role, words in aliases.items():
        if tokens & words:
            return role
    return None


def source_nodes(socket, seen=None):
    """Marche en amont d'une entree du graphe, avec protection des cycles."""
    seen = set() if seen is None else seen
    out = []
    if not socket:
        return out
    for link in socket.links:
        node = link.from_node
        key = (node.as_pointer(), link.from_socket.name)
        if key in seen:
            continue
        seen.add(key)
        if node.type == "TEX_IMAGE" and node.image:
            out.append((node, link.from_socket.name))
        else:
            for inp in node.inputs:
                if inp.is_linked:
                    out.extend(source_nodes(inp, seen))
    return out


def all_image_nodes(tree, seen=None):
    seen = set() if seen is None else seen
    if not tree or tree.as_pointer() in seen:
        return []
    seen.add(tree.as_pointer())
    result = []
    for n in tree.nodes:
        if n.type == "TEX_IMAGE" and n.image:
            result.append(n)
        elif n.type == "GROUP" and n.node_tree:
            result.extend(all_image_nodes(n.node_tree, seen))
    return result


def direct(socket):
    if not socket or not socket.is_linked:
        return None
    link = socket.links[0]
    while link.from_node.type == "REROUTE":
        inp = link.from_node.inputs[0]
        if not inp.is_linked:
            return None
        link = inp.links[0]
    return (link.from_node, link.from_socket.name) if link.from_node.type == "TEX_IMAGE" and link.from_node.image else None


def uv_for_node(n, mesh):
    sock = n.inputs.get("Vector")
    active = next((u.name for u in mesh.uv_layers if u.active_render),
                  mesh.uv_layers.active.name if mesh.uv_layers.active else None)
    if not sock or not sock.is_linked:
        return active
    link = sock.links[0]
    while link.from_node.type == "REROUTE":
        if not link.from_node.inputs[0].is_linked:
            return active
        link = link.from_node.inputs[0].links[0]
    if link.from_node.type == "UVMAP":
        return link.from_node.uv_map or active
    if link.from_node.type == "TEX_COORD" and link.from_socket.name == "UV":
        return active
    msg = f"{n.image.name}: Mapping/projection non UV directe. Un baking est necessaire pour une fidelite exacte."
    if not ALLOW_APPROX_COMPLEX:
        raise RuntimeError(msg)
    warn(msg + " UV active utilisee.")
    return active


def inspect_material(mat, mesh):
    tree = mat.node_tree if mat else None
    nodes = all_image_nodes(tree)
    # Principled relie a la sortie active de preference.
    bsdfs = [n for n in tree.nodes if n.type == "BSDF_PRINCIPLED"] if tree else []
    output = next((n for n in tree.nodes if n.type=="OUTPUT_MATERIAL" and n.is_active_output), None) if tree else None
    bs = None
    if output and output.inputs["Surface"].is_linked:
        src = output.inputs["Surface"].links[0].from_node
        if src.type == "BSDF_PRINCIPLED":
            bs = src
    if bs is None and len(bsdfs) == 1:
        bs = bsdfs[0]
        if output and output.inputs["Surface"].is_linked:
            msg = f"{mat.name}: sortie shader composite; rendu GTA approximatif."
            if not ALLOW_APPROX_COMPLEX:
                raise RuntimeError(msg + " Bake ou ALLOW_APPROX_COMPLEX=True.")
            warn(msg)
    if len(bsdfs)>1 and bs is None:
        raise RuntimeError(f"{mat.name}: plusieurs BSDF melanges, baking requis.")
    def socket(k):
        return bs.inputs.get(k) if bs else None
    def val(k, default):
        s = socket(k)
        return s.default_value if s is not None else default
    chosen = {}
    def choose(role, pairs):
        uniq = {}
        for n,ch in pairs:
            uniq.setdefault(n.image.as_pointer(), (n,ch))
        if len(uniq)>1:
            raise RuntimeError(f"{mat.name}: plusieurs textures pour {role}; baking ou choix manuel requis.")
        if uniq:
            chosen[role] = next(iter(uniq.values()))
    for role,k in [("color","Base Color"),("metal","Metallic"),("rough","Roughness"),
                   ("spec","Specular IOR Level"),("alpha","Alpha")]:
        s = socket(k)
        if s and s.is_linked:
            d = direct(s)
            if d:
                choose(role,[d])
            else:
                found = source_nodes(s)
                msg = f"{mat.name}: entree {k} traitee par un graphe non direct (mix, correction ou procedural)."
                if not ALLOW_APPROX_COMPLEX:
                    raise RuntimeError(msg + " Bake requis.")
                if not found:
                    raise RuntimeError(msg + " Aucune image exploitable.")
                warn(msg + " Image source utilisee.")
                choose(role,found)
    normal_src = source_nodes(socket("Normal"))
    for role in ("normal","height"):
        choose(role, [(n,c) for n,c in normal_src if role_from_name(n)==role])
    if normal_src and not any(k in chosen for k in ("normal","height")):
        # Node type Normal Map / Bump, meme si le fichier n'a pas un nom standard.
        ns = socket("Normal")
        origin = ns.links[0].from_node if ns and ns.is_linked else None
        if origin and origin.type == "NORMAL_MAP":
            choose("normal",source_nodes(origin.inputs.get("Color")))
        elif origin and origin.type == "BUMP":
            choose("height",source_nodes(origin.inputs.get("Height")))
            upstream = source_nodes(origin.inputs.get("Normal"))
            if upstream:
                choose("normal",upstream)
        else:
            raise RuntimeError(f"{mat.name}: normal procedural non reconnu.")
    elif normal_src and len({n.image.as_pointer() for n,c in normal_src}) > len({n.image.as_pointer() for k,(n,c) in chosen.items() if k in {"normal","height"}}):
        warn(f"{mat.name}: une partie du graphe Normal n'est pas reproduite.")
    # Les shaders de sortie actuels n'ont pas de canal Emission. Ne pas imposer
    # de baking ni de compatibilite UV pour une entree qui ne sera pas exportee.
    # Les images exclusivement emissives ne doivent jamais devenir une Diffuse
    # par la detection automatique des fichiers orphelins. Une image explicitement
    # reliee a un canal pris en charge reste bien sur utilisable.
    em_color = socket("Emission Color")
    em_strength = socket("Emission Strength")
    em_sources = source_nodes(em_color) + source_nodes(em_strength)
    em_ids = {n.image.as_pointer() for n,c in em_sources}
    usable_nodes = [n for n in nodes if n.image.as_pointer() not in em_ids
                    and role_from_name(n) not in {"emit","ao"}]
    has_emission = bool(em_color and (em_color.is_linked or
                         any(abs(v)>0.001 for v in em_color.default_value[:3])))
    if has_emission and em_strength and (em_strength.is_linked or
                                          float(em_strength.default_value)>0.001):
        say(f"  {mat.name}: Emission active, analyse V5 séparée.")
    elif em_color and (em_color.is_linked or em_strength and em_strength.is_linked):
        say(f"  {mat.name}: Emission inactive/non contributive, ignoree sans baking.")
    # Complement DAZ : noms de fichiers, meme lorsque les noeuds ne sont pas relies.
    used = {n.image.as_pointer() for n,c in chosen.values()}
    for role in ("color","normal","height","metal","rough","gloss","spec","alpha"):
        if role not in chosen:
            choose(role,[(n,"Color") for n in usable_nodes if n.image.as_pointer() not in used and role_from_name(n)==role])
            if role in chosen:
                used.add(chosen[role][0].image.as_pointer())
                say(f"  {role}: detection par nom ({chosen[role][0].image.name})")
    if not chosen and len(usable_nodes)==1:
        choose("color",[(usable_nodes[0],"Color")])
    elif not bs and nodes and "color" not in chosen:
        raise RuntimeError(f"{mat.name}: aucune couleur identifiable.")
    if not bs and tree and not nodes and output and output.inputs["Surface"].is_linked:
        raise RuntimeError(f"{mat.name}: shader non Principled sans texture, baking requis.")
    if socket("Normal") and socket("Normal").is_linked and not normal_src and not any(k in chosen for k in ("normal","height")):
        raise RuntimeError(f"{mat.name}: relief procedural sans image, baking requis.")
    uv_names = {uv_for_node(n,mesh) for n,c in chosen.values()}
    if chosen:
        require(None not in uv_names, f"{mesh.name}: aucune UV map pour les images.")
        require(len(uv_names)<=1, f"{mat.name}: textures utilisant des UV maps differentes; baking requis.")
    uv = next(iter(uv_names), next((u.name for u in mesh.uv_layers if u.active_render), mesh.uv_layers.active.name if mesh.uv_layers.active else None))
    if uv:
        require(uv in mesh.uv_layers, f"{mesh.name}: UV {uv} introuvable.")
    color = tuple(val("Base Color", mat.diffuse_color if mat else (0.8,0.8,0.8,1)))
    metal = float(val("Metallic",0))
    rough = float(val("Roughness",0.5))
    spec = float(val("Specular IOR Level",0.5))
    alpha = float(val("Alpha",color[3]))
    trans = float(val("Transmission Weight",0))
    if trans > 0.001:
        warn(f"{mat.name}: transmission/verre PBR non reproductible exactement; ajuster un shader verre si necessaire.")
    if bs:
        for param in ("Coat Weight","Sheen Weight","Subsurface Weight","Anisotropic IOR Level"):
            s = socket(param)
            if s and (s.is_linked or float(s.default_value)>0.001):
                warn(f"{mat.name}: {param} non traduit en shader GTA.")
    if tree:
        for n in tree.nodes:
            if n.type=="NORMAL_MAP" and (n.space!="TANGENT" or abs(n.inputs["Strength"].default_value-1)>0.001):
                warn(f"{mat.name}: espace/strength Normal Map non standard; la texture normale est conservee, verifier le shader.")
    if "height" in chosen and "normal" in chosen and not HEIGHT_WITH_NORMAL:
        warn(f"{mat.name}: Height preservee dans la source, Normal existante prioritaire (HEIGHT_WITH_NORMAL=False).")
    # Ne pas confondre l'alpha de la texture avec une couleur reliee a Alpha.
    if "alpha" in chosen and chosen["alpha"][1]=="Color":
        say("  Opacite : canal rouge")
    return dict(maps=chosen,uv=uv,color=color,metal=metal,rough=rough,spec=spec,alpha=alpha,
                alpha_mode=ALPHA_MODE, label=mat.name if mat else "sans_materiau")


def src_image(pair):
    return pair[0].image


def image_shape(pair):
    img=src_image(pair)
    if img.source not in {"FILE","GENERATED"}:
        raise RuntimeError(f"{img.name}: source {img.source} non supportee.")
    path=resolve_file(img)
    if path is not None and not Path(bpy.path.abspath(img.filepath,library=img.library)).is_file():
        tmp=bpy.data.images.load(str(path),check_existing=False)
        try:
            size=tuple(tmp.size)
        finally:
            bpy.data.images.remove(tmp)
    else:
        size=tuple(img.size)
    require(min(size)>0,f"{img.name}: dimensions invalides / image non chargee.")
    return size


def get_pixels(pair):
    """Lecture en espace donnees, sans changer l'espace couleur source."""
    img=src_image(pair)
    path=resolve_file(img)
    copy=None
    if img.source=="GENERATED" or img.is_dirty:
        w,h=tuple(img.size)
        require(w and h,f"{img.name}: pixels indisponibles.")
        p=np.empty(w*h*4,dtype=np.float32)
        img.pixels.foreach_get(p)
        return p.reshape(h,w,4)
    try:
        if path is not None:
            copy=bpy.data.images.load(str(path),check_existing=False)
        else:
            # Image integree ou generee. Conserver l'original intact.
            copy=img.copy()
        copy.colorspace_settings.name="Non-Color"
        w,h=tuple(copy.size)
        require(w and h,f"{img.name}: pixels indisponibles.")
        p=np.empty(w*h*4,dtype=np.float32)
        copy.pixels.foreach_get(p)
        return p.reshape(h,w,4)
    finally:
        if copy:
            bpy.data.images.remove(copy)


def channel(pair):
    p=get_pixels(pair)
    idx=3 if pair[1]=="Alpha" else 0
    return p[:,:,idx].copy()


def resize(a, size):
    """Reechantillonnage bilineaire uniquement pour les cartes derivees."""
    w,h=size
    if a.shape[:2]==(h,w):
        return a
    warn(f"Carte derivee : reechantillonnage {a.shape[1]}x{a.shape[0]} vers {w}x{h}.")
    ys=np.linspace(0,a.shape[0]-1,h,dtype=np.float32)
    xs=np.linspace(0,a.shape[1]-1,w,dtype=np.float32)
    x0=xs.astype(np.int32); x1=np.minimum(x0+1,a.shape[1]-1)
    y0=ys.astype(np.int32); y1=np.minimum(y0+1,a.shape[0]-1)
    xf=xs-x0; yf=ys-y0
    result=np.empty((h,w),np.float32)
    for start in range(0,h,128):
        stop=min(start+128,h)
        a0=a[y0[start:stop,None],x0[None,:]]*(1-xf)+a[y0[start:stop,None],x1[None,:]]*xf
        a1=a[y1[start:stop,None],x0[None,:]]*(1-xf)+a[y1[start:stop,None],x1[None,:]]*xf
        result[start:stop]=a0*(1-yf[start:stop,None])+a1*yf[start:stop,None]
    return result


def largest(pairs, default=(4,4)):
    sizes=[image_shape(p) for p in pairs if p]
    return (max(s[0] for s in sizes),max(s[1] for s in sizes)) if sizes else default


def to_srgb(rgb):
    rgb=np.clip(np.asarray(rgb,dtype=np.float32),0,1)
    return np.where(rgb<=0.0031308,12.92*rgb,1.055*np.power(rgb,1/2.4)-0.055)


def tga(path, rgba):
    # TGA RGBA 8 bits, sans gestion de couleur ni compression intermediaire.
    h,w,_=rgba.shape
    require(w<=65535 and h<=65535,"Image trop grande pour TGA.")
    header=struct.pack("<BBBHHBHHHHBB",0,0,2,0,0,0,0,0,w,h,32,8)
    with path.open("wb") as f:
        f.write(header)
        for start in range(0,h,128):
            a=rgba[start:start+128,:, [2,1,0,3]]
            f.write(np.rint(np.clip(a,0,1)*255).astype(np.uint8).tobytes())


def capped_texture_size(size):
    """Limiter le plus grand cote sans agrandir ni deformer volontairement."""
    w,h=map(int,size)
    require(min(w,h)>0,"Dimensions texture invalides.")
    if not MAX_TEXTURE_SIZE or max(w,h)<=MAX_TEXTURE_SIZE:
        return w,h
    ratio=MAX_TEXTURE_SIZE/max(w,h)
    return max(1,round(w*ratio)),max(1,round(h*ratio))


def check_dds(path, size, fmt):
    with path.open("rb") as f:
        h=f.read(148)
    require(len(h)>=128 and h[:4]==b"DDS ",f"DDS invalide : {path.name}")
    height,width=struct.unpack_from("<II",h,12)
    require((width,height)==size,f"Taille DDS inattendue : {width}x{height}, attendu {size}.")
    bits=struct.unpack_from("<I",h,88)[0]
    fourcc=h[84:88]
    if fourcc==b"DX10":
        require(len(h)>=148,f"En-tete DDS DX10 incomplet : {path.name}")
        dxgi=struct.unpack_from("<I",h,128)[0]
        expected={"B8G8R8A8_UNORM":87,"BC1_UNORM":71,"BC3_UNORM":77}[fmt]
        require(dxgi==expected,f"Format DXGI incompatible ({dxgi}, attendu {expected}) : {path.name}")
    elif fmt=="B8G8R8A8_UNORM":
        require(bits==32,f"DDS non 32 bits : {path.name}")
    else:
        expected={"BC1_UNORM":b"DXT1","BC3_UNORM":b"DXT5"}[fmt]
        require(fourcc==expected,f"Compression DDS inattendue ({fourcc!r}, attendu {expected!r}) : {path.name}")


def convert_file(src, name, size, out, *, opaque=False, color=False):
    fmt="B8G8R8A8_UNORM" if DDS_MODE=="LOSSLESS_8BIT" else ("BC1_UNORM" if opaque and color else "BC3_UNORM")
    dest=out/(name+".dds")
    target=capped_texture_size(size)
    if any(n & (n-1) for n in target):
        warn(f"{name}: dimensions finales non puissance de 2 {target}; verifier compatibilite GTA.")
    if target!=size:
        say(f"  Optimisation {size[0]} x {size[1]} -> {target[0]} x {target[1]} (proportions conservees).")
    with tempfile.TemporaryDirectory(prefix="daz_sollumz_", dir=out.parent) as folder:
        source=Path(folder)/(name+src.suffix.lower())
        shutil.copyfile(src,source)
        cmd=[str(TEXCONV),"-y","-m","0","-f",fmt]
        if target!=size:
            # FANT = filtre moyenne/aire pour les reductions de taille.
            cmd+=["-w",str(target[0]),"-h",str(target[1]),"-if","FANT"]
        # Pas de conversion gamma globale : garder l'interpretation habituelle
        # des textures GTA Legacy (couleur sRGB dans Blender, data Non-Color).
        cmd+=["-o",str(out),str(source)]
        say(f"  DDS {name}: {target[0]} x {target[1]} | {fmt}")
        p=subprocess.run(cmd,capture_output=True,text=True,errors="replace")
        require(p.returncode==0 and dest.is_file(),f"texconv a echoue ({name}):\n{p.stdout}\n{p.stderr}")
    check_dds(dest,target,fmt)
    digest=(hashlib.sha256(dest.read_bytes()).digest(),bool(color))
    if DEDUP_DDS and digest in DDS_CACHE:
        existing=DDS_CACHE[digest]
        dest.unlink()
        say(f"  DDS identique : {name} -> {existing.name} (réutilisé)")
        return existing
    img=bpy.data.images.load(str(dest),check_existing=False)
    CREATED_IMAGES.append(img)
    img.name=dest.name
    require(img.name==dest.name, f"Nom de texture en conflit : {dest.name}")
    img.colorspace_settings.name="sRGB" if color else "Non-Color"
    require(tuple(img.size)==target,f"Blender ne peut pas lire {dest.name}.")
    DDS_CACHE[digest]=img
    return img


def direct_dds(pair,name,out,*,color=False,opaque=False):
    img=src_image(pair)
    key=(img.as_pointer(),pair[1],color,opaque,DDS_MODE,MAX_TEXTURE_SIZE)
    if key in CACHE:
        return CACHE[key]
    size=image_shape(pair)
    if pair[1]=="Alpha":
        val=channel(pair)
        rgba=np.ones((val.shape[0],val.shape[1],4),np.float32)
        rgba[:,:,:3]=val[...,None]
        result=generated_dds(rgba,name,out,color=color,opaque=opaque)
        CACHE[key]=result
        return result
    path=resolve_file(img)
    with tempfile.TemporaryDirectory(prefix="daz_src_", dir=out.parent) as folder:
        if img.packed_file and not img.is_dirty:
            suffix=Path(img.filepath).suffix
            if suffix.lower() in {".jpg",".jpeg",".png",".tga",".bmp",".dds",".tif",".tiff"}:
                path=Path(folder)/("packed"+suffix)
                path.write_bytes(img.packed_file.data)
        if path is None or path.suffix.lower() not in {".jpg",".jpeg",".png",".tga",".bmp",".dds",".tif",".tiff"}:
            path=Path(folder)/"pixels.tga"
            p=get_pixels(pair)
            # Les images float generees sont en lineaire, les textures couleur
            # GTA sont en sRGB. Les fichiers ordinaires sont copies sans conversion.
            if color and img.is_float and (img.source=="GENERATED" or img.is_dirty):
                p=p.copy()
                p[:,:,:3]=to_srgb(p[:,:,:3])
            tga(path,p)
        if img.is_float:
            warn(f"{img.name}: source flottante, quantification 8 bits pour GTA.")
        result=convert_file(path,name,size,out,opaque=opaque,color=color)
    CACHE[key]=result
    return result


def generated_dds(rgba,name,out,*,color=False,opaque=False):
    h,w,_=rgba.shape
    with tempfile.TemporaryDirectory(prefix="daz_generated_", dir=out.parent) as folder:
        src=Path(folder)/"map.tga"
        tga(src,rgba)
        return convert_file(src,name,(w,h),out,color=color,opaque=opaque)


def from_srgb(rgb):
    rgb=np.clip(np.asarray(rgb,dtype=np.float32),0,1)
    return np.where(rgb<=0.04045,rgb/12.92,np.power((rgb+0.055)/1.055,2.4))


def metal_mask(plan):
    """Metallique DAZ de 0 a 1. Pas d'assombrissement hors du masque."""
    maps=plan["maps"]
    m=channel(maps["metal"]) if maps.get("metal") else np.float32(plan["metal"])
    # Le seuil evite de traiter les petites valeurs de bruit JPEG comme du metal.
    m=np.asarray(m,dtype=np.float32)
    return np.clip((m-METAL_BLACK_THRESHOLD)/(1-METAL_BLACK_THRESHOLD),0,1)


def apply_metal_compensation(p, mask, strength):
    """Correction en lumiere lineaire, alpha inchange, pixels sans metal inchanges."""
    require(0<=strength<=1,"METAL_DIFFUSE_COMPENSATION doit etre entre 0 et 1.")
    if strength==0:
        return p
    if np.ndim(mask)==0:
        if float(mask)<=0:
            return p
    else:
        require(p.shape[:2]==mask.shape,"Taille du masque Metallic incorrecte.")
    # Travailler par bandes pour limiter la RAM avec les textures 4K/8K.
    for y in range(0,p.shape[0],128):
        stop=min(y+128,p.shape[0])
        m=mask if np.ndim(mask)==0 else mask[y:stop]
        rgb=p[y:stop,:,:3]
        f=1-np.asarray(m,dtype=np.float32)*strength
        if np.ndim(f):
            f=f[...,None]
        # Le PBR retire la contribution diffuse des metaux. Le shader GTA
        # normal_spec ne le fait pas ; garder un plancher empirique pour
        # que les surfaces restent lisibles en l'absence de vrais reflets PBR.
        corrected=to_srgb(from_srgb(rgb)*f)
        rgb[:]=np.where(np.asarray(f)==1,rgb,corrected)
    return p


def diffuse_map(plan,name,out):
    maps=plan["maps"]
    base=maps.get("color")
    alpha=maps.get("alpha")
    mode=plan["alpha_mode"]
    transparent=bool(alpha or plan["alpha"]<0.999)
    if mode=="OPAQUE":
        transparent=False
    elif mode in {"ALPHA","CUTOUT"}:
        transparent=True

    metal=maps.get("metal")
    mask=metal_mask(plan) if METAL_DIFFUSE_COMPENSATION>0 and (metal or plan["metal"]>METAL_BLACK_THRESHOLD) else np.float32(0)
    compensate=bool(np.max(mask)>0) and METAL_DIFFUSE_COMPENSATION>0
    # Materiau non metallique : on conserve le chemin V1 (conversion directe
    # de la couleur, sans modifier les pixels ni la resolution).
    ao=maps.get("ao")
    if not compensate and not ao and base and (not transparent or (alpha and src_image(alpha)==src_image(base) and alpha[1]=="Alpha" and plan["alpha"]>=0.999)):
        return direct_dds(base,name,out,color=True,opaque=not transparent),transparent

    size=largest([base,alpha,metal if compensate else None,ao])
    w,h=size
    if base:
        raw=get_pixels(base)
        # Reutiliser le buffer si ses dimensions conviennent.
        if raw.shape[:2]==(h,w):
            p=raw
        else:
            p=np.empty((h,w,4),np.float32)
            for i in range(4):
                p[:,:,i]=resize(raw[:,:,i],size)
            del raw
        img=src_image(base)
        if img.is_float and (img.source=="GENERATED" or img.is_dirty):
            for y in range(0,h,128):
                p[y:y+128,:,:3]=to_srgb(p[y:y+128,:,:3])
    else:
        p=np.ones((h,w,4),np.float32)
        p[:,:,:3]=to_srgb(plan["color"][:3])

    if transparent:
        if alpha:
            if not (base and src_image(alpha)==src_image(base) and alpha[1]=="Alpha"):
                p[:,:,3]=resize(channel(alpha),size)
        elif not base or plan.get("explicit_alpha"):
            p[:,:,3]=1
        p[:,:,3]*=plan["alpha"]
    else:
        p[:,:,3]=1

    if compensate:
        if np.ndim(mask):
            mask=resize(mask,size)
        affected=float(np.mean(mask>0))*100
        say(f"  Metallic V2 : correction {METAL_DIFFUSE_COMPENSATION:.2f} | masque min={float(np.min(mask)):.3f}, max={float(np.max(mask)):.3f}, moyenne={float(np.mean(mask)):.3f}, surface texture affectee={affected:.1f}%")
        apply_metal_compensation(p,mask,METAL_DIFFUSE_COMPENSATION)
        warn(f"{plan['label']}: Diffuse derivee pour simuler le metal dans normal_spec ; pixels non metalliques et alpha preserves. Texture source intacte.")
    if ao:
        occlusion=np.clip(resize(channel(ao),size),0,1)
        p[:,:,:3]=to_srgb(from_srgb(p[:,:,:3])*occlusion[...,None])
    return generated_dds(p,name,out,color=True,opaque=not transparent),transparent

def normal_map(plan,name,out,force=False):
    maps=plan["maps"]
    normal=maps.get("normal"); height=maps.get("height")
    if normal and not FLIP_NORMAL_GREEN and (not height or not HEIGHT_WITH_NORMAL):
        return direct_dds(normal,name,out)
    if not normal and not height and not force:
        return None
    size=largest([normal,height] if not normal or HEIGHT_WITH_NORMAL else [normal])
    w,h=size
    p=np.ones((h,w,4),np.float32)
    n=np.zeros((h,w,3),np.float32); n[:,:,2]=1
    if normal:
        raw=get_pixels(normal)
        for i in range(3):
            n[:,:,i]=resize(raw[:,:,i],size)*2-1
    if height and (not normal or HEIGHT_WITH_NORMAL):
        z=resize(channel(height),size)
        gy=np.gradient(z,axis=0) if h>1 else np.zeros_like(z)
        gx=np.gradient(z,axis=1) if w>1 else np.zeros_like(z)
        n[:,:,0]-=gx*HEIGHT_STRENGTH
        n[:,:,1]-=gy*HEIGHT_STRENGTH
        warn(f"{plan['label']}: Height convertie en normal tangentielle (approximation).")
    if FLIP_NORMAL_GREEN:
        n[:,:,1]*=-1
    n/=np.maximum(np.linalg.norm(n,axis=2,keepdims=True),1e-8)
    p[:,:,:3]=n*0.5+0.5
    return generated_dds(p,name,out)


def spec_map(plan,name,out,force=False):
    maps=plan["maps"]
    if "spec" in maps:
        return direct_dds(maps["spec"],name,out)
    metal=maps.get("metal"); rough=maps.get("rough"); gloss=maps.get("gloss")
    if not force and not any((metal,rough,gloss)) and plan["metal"]<0.001:
        return None
    size=largest([metal,rough,gloss]); w,h=size
    m=resize(channel(metal),size) if metal else plan["metal"]
    r=resize(channel(rough),size) if rough else (1-resize(channel(gloss),size) if gloss else plan["rough"])
    # Meme formule que le katana valide pour metal/rough, niveau IOR pour constante.
    s=np.clip((0.08*min(2,plan["spec"]*2)+0.72*m)*(1-0.65*r),0,1)
    p=np.ones((h,w,4),np.float32)
    p[:,:,:3]=np.asarray(s)[...,None]
    warn(f"{plan['label']}: Specular derivee de Metallic/Roughness (approximation PBR -> GTA).")
    return generated_dds(p,name,out)


def sampler(mat,name):
    return next((n for n in mat.node_tree.nodes if n.type=="TEX_IMAGE" and n.name.casefold()==name.casefold()),None)


def shader_meta(sm,filename):
    manager=getattr(sm,"ShaderManager",None)
    if manager and hasattr(manager,"find_shader"):
        try: return manager.find_shader(filename)
        except Exception: return None
    return None


def render_kind_ok(sm,filename,trans,mode):
    meta=shader_meta(sm,filename)
    if meta is not None:
        cut=bool(getattr(meta,"is_cutout",False))
        alpha=bool(getattr(meta,"is_alpha",False))
        decal=bool(getattr(meta,"is_decal",False))
        return (cut if mode=="CUTOUT" else (alpha and not cut)) if trans else not (cut or alpha or decal)
    # Older/mock APIs: use explicit known suffixes only.
    key=filename.casefold()
    return ("cutout" in key if mode=="CUTOUT" else "_alpha" in key or key=="alpha.sps") if trans else not ("_alpha" in key or "cutout" in key or key=="alpha.sps")


def set_multiplier(mat,value):
    node=mat.node_tree.nodes.get("emissiveMultiplier")
    if not node:
        return abs(value-1)<.001
    try:
        if callable(getattr(node,"set",None)):
            node.set("X",float(value))
        elif node.type=="VALUE":
            node.outputs[0].default_value=float(value)
        else:
            return False
        return True
    except Exception:
        return False


def emission_candidates(sm):
    # The installed addon is the authority for shader availability.
    manager=getattr(sm,"ShaderManager",None)
    names=set(str(n) for n in getattr(manager,"em_shaders",()) if isinstance(n,str))
    for entry in getattr(sm,"shadermats",()):
        n=getattr(entry,"value","")
        if isinstance(n,str) and "emissive" in n:
            names.add(n)
    # Generic emissives only, no vehicle, terrain, signage special behaviour.
    allowed=[n for n in names if re.fullmatch(r"(?:normal_spec_|normal_)?emissive(?:_normal_spec|_normal|_spec|_alpha|_cutout)*\.sps",n)]
    return sorted(allowed,key=lambda n:("normal_spec" not in n,"normal" not in n,len(n),n))


def tracked_shader(sm,filename):
    # Some addon versions create a material before reporting an incompatible
    # shader; don't leave an orphan behind when probing a candidate.
    existing={m.as_pointer() for m in bpy.data.materials}
    try:
        mat=sm.create_shader(filename)
        if mat.as_pointer() in existing:
            raise RuntimeError("API shader a retourné un matériau préexistant (refus par sécurité).")
        CREATED_MATS.append(mat)
        return mat
    except Exception:
        for new in list(bpy.data.materials):
            if new.as_pointer() not in existing and new.users==0:
                bpy.data.materials.remove(new)
        raise


def discard_shader(mat):
    if mat and mat.users==0:
        if mat in CREATED_MATS:
            CREATED_MATS.remove(mat)
        bpy.data.materials.remove(mat)


def build_material(plan,prefix,out,sm):
    maps=plan["maps"]
    diffuse,trans=diffuse_map(plan,prefix+"_d",out)
    need_normal=bool("normal" in maps or "height" in maps)
    need_spec=bool(any(k in maps for k in ("spec","metal","rough","gloss")) or plan["metal"]>0.001 or plan.get("force_spec"))
    base="normal_spec" if need_spec else ("normal" if need_normal else "default")
    if trans:
        suffix="_cutout" if plan["alpha_mode"]=="CUTOUT" else "_alpha"
        choices=[base+suffix+".sps","normal_spec"+suffix+".sps"]
        if not need_spec and not need_normal:
            choices+=["cutout.sps" if suffix=="_cutout" else "alpha.sps"]
        if plan.get("auto_cutout"):
            choices += [base+"_alpha.sps","normal_spec_alpha.sps"]
            if not need_normal and not need_spec: choices += ["alpha.sps"]
    else:
        choices=[base+".sps","normal_spec.sps"]
    mat=None; errors=[]
    emission=plan.get("emission")
    emit_image=None
    em_sampler=None
    if emission:
        rgb=emission["rgb"]
        rgba=np.ones((*rgb.shape[:2],4),np.float32)
        rgba[:,:,:3]=to_srgb(rgb)
        emit_image=generated_dds(rgba,prefix+"_e",out,color=True,opaque=True)
        say(f"  Emission : {emit_image.name} | intensité normalisée = {emission['mult']:.4g}")
        # A separate mask is only assigned to a real emissive texture parameter
        # of an installed generic shader. Ordinary emissive uses DiffuseSampler
        # for BOTH base and glow: do not replace the original diffuse with a mask.
        candidates=emission_candidates(sm)
        if not need_normal and not need_spec:
            candidates=sorted(candidates,key=lambda n:("normal" in n,"spec" in n,len(n)))
        for filename in candidates:
            candidate=None
            try:
                if not render_kind_ok(sm,filename,trans,plan["alpha_mode"]):
                    continue
                candidate=tracked_shader(sm,filename)
                if not sampler(candidate,"DiffuseSampler") or (need_normal and not sampler(candidate,"BumpSampler")) or (need_spec and not sampler(candidate,"SpecSampler")):
                    discard_shader(candidate); continue
                separate=next((n.name for n in candidate.node_tree.nodes if n.type=="TEX_IMAGE" and n.name.casefold() in
                               {"emissivesampler","emissionsampler","glowsampler"}),None)
                if not separate and not emission["same_base"]:
                    discard_shader(candidate); continue
                known={"DiffuseSampler","BumpSampler","SpecSampler"}
                if separate: known.add(separate)
                if any(n.type=="TEX_IMAGE" and n.name not in known for n in candidate.node_tree.nodes):
                    discard_shader(candidate); continue
                strength=emission["mult"] if separate else emission["shared_mult"]
                if not set_multiplier(candidate,strength):
                    discard_shader(candidate); continue
                mat=candidate; em_sampler=separate
                say(f"  Shader emissif : {filename} | intensité {strength:.4g}")
                break
            except Exception as e:
                if candidate: discard_shader(candidate)
                say(f"  Shader emissif {filename} non retenu : {e}")
        if mat is None:
            warn(f"{plan['label']}: aucun shader emissif compatible avec les cartes/alpha actuels. "
                 f"Diffuse préservée ; {emit_image.name} et multiplier {emission['mult']:.4g} fournis séparément. "
                 "Effet lumineux à finaliser dans Sollumz.")
    if mat is None:
        for shader in dict.fromkeys(choices):
            candidate=None
            try:
                compatible=render_kind_ok(sm,shader,trans,plan["alpha_mode"])
                alpha_fallback=not compatible and plan.get("auto_cutout") and render_kind_ok(sm,shader,trans,"ALPHA")
                if not (compatible or alpha_fallback):
                    continue
                candidate=tracked_shader(sm,shader)
                if not sampler(candidate,"DiffuseSampler"):
                    raise RuntimeError("DiffuseSampler absent.")
                if need_normal and not sampler(candidate,"BumpSampler"):
                    raise RuntimeError("BumpSampler absent.")
                if need_spec and not sampler(candidate,"SpecSampler"):
                    raise RuntimeError("SpecSampler absent.")
                mat=candidate
                if alpha_fallback:
                    warn(f"{plan['label']}: shader cutout automatique indisponible ; alpha blend utilisé.")
                break
            except Exception as e:
                if candidate: discard_shader(candidate)
                errors.append(f"{shader}: {e}")
        require(mat is not None, f"Shader compatible introuvable : {'; '.join(errors)}")
    mat.name=prefix
    require(mat.name==prefix, f"Nom de materiau en conflit : {prefix}")
    texs={"DiffuseSampler":diffuse}
    if sampler(mat,"BumpSampler"):
        texs["BumpSampler"]=normal_map(plan,prefix+"_n",out,force=True)
    if sampler(mat,"SpecSampler"):
        texs["SpecSampler"]=spec_map(plan,prefix+"_s",out,force=True)
    if em_sampler:
        texs[em_sampler]=emit_image
    for key,img in texs.items():
        node=sampler(mat,key)
        node.image=img
        require(hasattr(node,"texture_properties"),f"{key}: Sollumz Texture Properties indisponibles.")
        node.texture_properties.embedded=EMBED_TEXTURES
    say(f"  Shader {mat.shader_properties.filename} | Embedded={EMBED_TEXTURES}")
    return mat


def uv_get(layer, arr):
    uv = getattr(layer,"uv",None)
    if uv is not None:
        uv.foreach_get("vector",arr)
    else:
        layer.data.foreach_get("uv",arr)


def uv_set(layer, arr):
    uv = getattr(layer,"uv",None)
    if uv is not None:
        uv.foreach_set("vector",arr)
    else:
        layer.data.foreach_set("uv",arr)


def mesh_fingerprint(mesh):
    coords=np.empty(len(mesh.vertices)*3,np.float32)
    mesh.vertices.foreach_get("co",coords)
    loops=np.empty(len(mesh.loops),np.int32)
    mesh.loops.foreach_get("vertex_index",loops)
    sizes=np.empty(len(mesh.polygons),np.int32)
    mesh.polygons.foreach_get("loop_total",sizes)
    uv={}
    for layer in mesh.uv_layers:
        arr=np.empty(len(mesh.loops)*2,np.float32)
        uv_get(layer,arr)
        uv[layer.name]=arr.copy()
    return coords,loops,sizes,uv


def same_geometry(before,after):
    return all(np.array_equal(a,b) for a,b in zip(before[:3],after[:3]))


def prepare_uv(mesh,plans):
    # Ne change pas les coordonnees existantes : UVMap 0 utilise les UV source
    # de chaque face, les anciennes UV restent disponibles sur la copie.
    render=next((u.name for u in mesh.uv_layers if u.active_render),None)
    uv_names={p["uv"] for p in plans if p["uv"]}
    if not uv_names:
        layer=mesh.uv_layers.new(name="UVMap 0",do_init=False)
        layer.active_render=True
        warn(f"{mesh.name}: aucune UV originale, UV neutre creee (materiau uni).")
        return
    if len(uv_names)==1:
        name=next(iter(uv_names))
        if name!="UVMap 0":
            old=mesh.uv_layers.get("UVMap 0")
            if old:
                old.name="DAZ_UV_original"
            mesh.uv_layers[name].name="UVMap 0"
        mesh.uv_layers["UVMap 0"].active_render=True
        mesh.uv_layers.active=mesh.uv_layers["UVMap 0"]
        return
    arr=np.zeros((len(mesh.loops),2),np.float32)
    sources={}
    for name in uv_names:
        a=np.empty(len(mesh.loops)*2,np.float32)
        uv_get(mesh.uv_layers[name],a)
        sources[name]=a.reshape(-1,2)
    for face in mesh.polygons:
        index=min(face.material_index,len(plans)-1)
        name=plans[index]["uv"] or render
        if name in sources:
            start=face.loop_start
            stop=start+face.loop_total
            arr[start:stop]=sources[name][start:stop]
    old=mesh.uv_layers.get("UVMap 0")
    if old:
        old.name="DAZ_UV_original"
    layer=mesh.uv_layers.new(name="UVMap 0",do_init=False)
    uv_set(layer,arr.ravel())
    layer.active_render=True
    mesh.uv_layers.active=layer
    say(f"{mesh.name}: UVMap 0 composite, UV source conservees.")


def prepare_attributes(mesh,mh):
    old_attrs={a.as_pointer() for a in mesh.color_attributes}
    for fn in ("mesh_rename_color_attrs_by_order","mesh_add_missing_color_attrs","mesh_add_missing_uv_maps"):
        func=getattr(mh,fn,None)
        if callable(func):
            func(mesh)
    if not mesh.color_attributes.get("Color 1"):
        mesh.color_attributes.new(name="Color 1",type="BYTE_COLOR",domain="CORNER")
    # Les attributs DAZ deja normes sont preserves. Pour les nouvelles couleurs,
    # code vert interieur / rouge exterieur et alpha 1.
    for attr in mesh.color_attributes:
        if attr.name.startswith("Color ") and attr.as_pointer() not in old_attrs:
            # Ne pas ecraser un attribut renomme par Sollumz : seulement s'il est vide.
            a=np.empty(len(attr.data)*4,np.float32)
            attr.data.foreach_get("color",a)
            if not np.any(a.reshape(-1,4)[:,:3]):
                c=(0,1,0,1) if INTERIOR_PROP and attr.name=="Color 1" else ((1,0,0,1) if attr.name=="Color 1" else (1,1,1,1))
                attr.data.foreach_set("color",np.tile(np.array(c,np.float32),len(attr.data)))
    mesh.update()


def choose_mesh(source,depsgraph,freeze_group=False):
    """Snapshot geometry, evaluated material slots and world transform.
    Group/armature selections intentionally freeze the current evaluated pose;
    standalone meshes still use the strict V5.0 guard for changed geometry.
    """
    before=mesh_fingerprint(source.data)
    evaluated=source.evaluated_get(depsgraph)
    world=evaluated.matrix_world.copy()
    needs_eval=freeze_group or bool(source.modifiers or source.data.shape_keys)
    if needs_eval:
        mesh=bpy.data.meshes.new_from_object(evaluated,preserve_all_data_layers=True,depsgraph=depsgraph)
        CREATED_MESHES.append(mesh)
        after=mesh_fingerprint(mesh)
        changed=not same_geometry(before,after) or before[3].keys()!=after[3].keys() or any(
            not np.array_equal(a,after[3][k]) for k,a in before[3].items())
        if freeze_group or changed:
            require(freeze_group or FREEZE_MODIFIERS,
                    f"{source.name}: modifiers/pose modifient le mesh. Active Freeze Evaluated Mesh ou sélectionne l'armature.")
            require(len(mesh.vertices)>0 and len(mesh.polygons)>0,
                    f"{source.name}: le mesh évalué est vide ; vérifier les modifiers/visibilité.")
            if freeze_group:
                say(f"  {source.name}: instantané évalué (pose/morphs/modifiers), "
                    f"{len(source.data.vertices)} -> {len(mesh.vertices)} vertices, "
                    f"{len(source.data.polygons)} -> {len(mesh.polygons)} faces.")
                if not all(np.array_equal(a,b) for a,b in zip(before[1:3],after[1:3])) or len(before[0])!=len(after[0]):
                    warn(f"{source.name}: topologie évaluée différente de la base (modifiers actifs) ; High conserve le résultat visible.")
            else:
                warn(f"{source.name}: geometrie evaluee figee.")
            materials=[s.material for s in evaluated.material_slots] or [None]
            return mesh,materials,world
        CREATED_MESHES.remove(mesh)
        bpy.data.meshes.remove(mesh)
    mesh=source.data.copy()
    CREATED_MESHES.append(mesh)
    return mesh,[s.material for s in source.material_slots] or [None],world


def select_only(objs,active):
    for ob in bpy.context.selected_objects:
        ob.select_set(False)
    for ob in objs:
        ob.select_set(True)
    bpy.context.view_layer.objects.active=active


def main():
    reset_run()
    require(bpy.context.mode=="OBJECT","Passe en Object Mode avant de lancer.")
    require(DDS_MODE in {"LOSSLESS_8BIT","BC"},"DDS_MODE invalide.")
    require(isinstance(MAX_TEXTURE_SIZE,int) and (MAX_TEXTURE_SIZE==0 or (MAX_TEXTURE_SIZE>=4 and not MAX_TEXTURE_SIZE & (MAX_TEXTURE_SIZE-1))),"MAX_TEXTURE_SIZE : 0 ou puissance de 2 >= 4.")
    require(0<=METAL_DIFFUSE_COMPENSATION<=1,"METAL_DIFFUSE_COMPENSATION invalide.")
    require(0<=METAL_BLACK_THRESHOLD<1,"METAL_BLACK_THRESHOLD invalide.")
    require(ALPHA_MODE in {"AUTO","ALPHA","CUTOUT","OPAQUE"},"ALPHA_MODE invalide.")
    require(BAKE_SIZE>=4 and (not MAX_TEXTURE_SIZE or BAKE_SIZE<=MAX_TEXTURE_SIZE),"BAKE_SIZE invalide.")
    require(1<=BAKE_SAMPLES<=128,"BAKE_SAMPLES invalide.")
    require(not GEN_LODS or 0<LOW_RATIO<MEDIUM_RATIO<1,"Ratios LOD invalides.")
    require(TEXCONV.is_file(),f"texconv.exe introuvable : {TEXCONV}")
    selected=list(bpy.context.selected_objects)
    original_active=bpy.context.view_layer.objects.active
    sources=selection.collect(bpy.context)
    meshes=sources.meshes
    require(meshes,"Sélectionne un mesh, une armature ou un groupe DAZ en Object Mode.")
    active=sources.anchor
    sm,props,dh,mh=find_api()
    for ob in meshes:
        require(not str(getattr(ob,"sollum_type","")).lower().endswith(("drawable","drawable_model")),
                f"{ob.name}: deja un objet Sollumz, selectionne la source DAZ.")
    name=safe_name(PROP_NAME or active.name)
    if not name.startswith("lslife_"):
        name="lslife_prop_"+name
    # Noms uniques et pas d'ecrasement de DDS existants.
    base=name
    i=2
    while bpy.data.objects.get(name):
        name=f"{base}_{i}";i+=1
    run_dir=OUTPUT_ROOT/(name+"_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
    out=run_dir/"textures"
    out.mkdir(parents=True,exist_ok=False)
    LAST_RESULT.update(folder=str(out),report=str(run_dir/"conversion_log.txt"),success=False)
    originals_visible={o:o.hide_get() for o in set(meshes)|set(sources.roots)}
    depsgraph=bpy.context.evaluated_depsgraph_get()
    parent=None
    try:
        say(f"DAZ vers Sollumz V5.1.3 | Prop : {name} | {len(meshes)} mesh(es) | {DDS_MODE} | taille max = {MAX_TEXTURE_SIZE or 'native'}")
        if sources.statue:
            say("Mode Statue/Groupe : pose actuelle figée, meshes distincts, aucun rig ni animation exportés.")
            for skipped,reason in sources.skipped:
                say(f"  Ignoré : {skipped} ({reason})")
        # Snapshot all parts in the same evaluated scene before any baking.
        bpy.context.view_layer.update()
        depsgraph=bpy.context.evaluated_depsgraph_get()
        anchor_world=active.evaluated_get(depsgraph).matrix_world.copy()
        snapshots=[]
        for source in meshes:
            mesh,materials,world=choose_mesh(source,depsgraph,source in sources.grouped_meshes)
            snapshots.append((source,mesh,materials,world))
        tasks=[]
        material_errors=[]
        # Check ALL materials, even if an earlier surface fails. No Drawable until
        # every material is ready; full failure list remains in conversion_log.txt.
        for source,mesh,materials,world in snapshots:
            plans=[]
            for i,mat in enumerate(materials):
                try:
                    plan=advanced.inspect(sys.modules[__name__],mat,mesh,source,i)
                    say(f"{source.name} / {plan['label']}: " + ", ".join(f"{r}={src_image(p).name}" for r,p in plan["maps"].items()))
                    for pair in plan["maps"].values():
                        image_shape(pair)
                    plans.append(plan)
                except Exception as exc:
                    message=f"{source.name} / {mat.name if mat else 'sans matériau'} (slot {i}): {exc}"
                    material_errors.append(message)
                    say("ERREUR MATERIAU : "+message)
            if len(plans)==len(materials):
                tasks.append((source,mesh,plans,mesh_fingerprint(mesh),world))
        if material_errors:
            # Keep original error details in message for single-material callers.
            if len(material_errors)==1:
                raise RuntimeError(material_errors[0])
            raise RuntimeError(f"{len(material_errors)} matériaux en erreur. Consulter Report pour la liste complète. Premier : {material_errors[0]}")
        col=bpy.data.collections.new(name+"_SOLLUMZ")
        CREATED_COLLECTIONS.append(col)
        bpy.context.scene.collection.children.link(col)
        parent=bpy.data.objects.new(name,None)
        CREATED_OBJECTS.append(parent)
        col.objects.link(parent)
        parent.sollum_type=props.SollumType.DRAWABLE
        parent.empty_display_type="PLAIN_AXES"
        # Origine du prop = origine du mesh actif ; pas de translation de la scene.
        parent.matrix_world=Matrix.Translation(anchor_world.translation)
        bpy.context.view_layer.update()
        name_asset=compact_asset(MATERIAL_PREFIX or name)
        occupied_mats, occupied_imgs=used_names()
        model_cache={}
        generated_models=[]
        for index,(source,mesh,plans,before,world) in enumerate(tasks,1):
            model_name=f"{name}.model" + (f"_{index:02}" if len(tasks)>1 else "")
            if sources.statue:
                model_name=f"{name[:30]}.model_{index:02}_{safe_name(source.name,20)}"
            model=bpy.data.objects.new(model_name,mesh)
            CREATED_OBJECTS.append(model)
            generated_models.append(model)
            col.objects.link(model)
            model.parent=parent
            model.matrix_world=world
            # Some bone-parented objects have affine shear. Preserve the full
            # world matrix on the copy, rather than silently decomposing it.
            bpy.context.view_layer.update()
            if sources.statue and not np.allclose(np.array(model.matrix_world),np.array(world),atol=1e-5):
                model.matrix_basis=Matrix.Identity(4)
                model.matrix_parent_inverse=parent.matrix_world.inverted() @ world
                bpy.context.view_layer.update()
                warn(f"{model.name}: transformation affine conservée ; vérifier à l'export.")
            # Retenir les index de materiaux, meme si plusieurs slots utilisent la meme map.
            face_ids=np.array([p.material_index for p in mesh.polygons],dtype=np.int32)
            # Supprimer le rig/shape keys inactifs sur la copie uniquement.
            if mesh.shape_keys:
                model.shape_key_clear()
            gmods=[]
            for plan in plans:
                signature=(None if DEDUP_MATS else plan["label"],tuple((k,src_image(v).as_pointer(),v[1]) for k,v in sorted(plan["maps"].items())),
                           plan["color"],plan["metal"],plan["rough"],plan["spec"],plan["alpha"],plan["alpha_mode"],bool(plan.get("auto_cutout")),bool(plan.get("explicit_alpha")),bool(plan.get("force_spec")),plan["uv"],
                           (hashlib.sha256(plan["emission"]["rgb"].tobytes()).digest(),plan["emission"]["mult"],plan["emission"]["same_base"],plan["emission"]["shared_mult"]) if plan.get("emission") else None)
                if signature not in model_cache:
                    prefix=allocate_material_name(name_asset,plan["label"],occupied_mats,occupied_imgs)
                    say(f"  Nom court : {plan['label']} -> {prefix}")
                    model_cache[signature]=build_material(plan,prefix,out,sm)
                gmods.append(model_cache[signature])
            mesh.materials.clear()
            for mat in gmods:
                mesh.materials.append(mat)
            if len(face_ids):
                mesh.polygons.foreach_set("material_index",np.minimum(face_ids,len(gmods)-1))
            prepare_uv(mesh,plans)
            prepare_attributes(mesh,mh)
            dh.convert_obj_to_model(model)
            if hasattr(model,"sz_lods") and hasattr(props,"LODLevel"):
                require(model.sz_lods.get_lod(props.LODLevel.HIGH).mesh==model.data,
                        f"{model.name}: le mesh n'est pas assigne au LOD High.")
            after=mesh_fingerprint(model.data)
            require(same_geometry(before,after),f"{model.name}: modification inattendue de la geometrie.")
            require(all(any(np.array_equal(a,b) for b in after[3].values()) for a in before[3].values()),
                    f"{model.name}: UV originale modifiee.")
            require(np.array_equal(np.minimum(face_ids,len(gmods)-1),np.array([p.material_index for p in model.data.polygons])),
                    f"{model.name}: index de materiaux modifie.")
            bpy.context.view_layer.update()
            require(np.allclose(np.array(model.matrix_world),np.array(world),atol=1e-5),f"{model.name}: transformation inattendue.")
            say(f"  OK {model.name}: {len(mesh.vertices)} vertices, {len(mesh.polygons)} faces, UV preservees.")
            if any(abs(s-1)>1e-5 for s in model.scale) or any(abs(v)>1e-5 for v in model.rotation_euler):
                warn(f"{model.name}: rotation/echelle conservees; verifier Apply Transforms a l'export.")
        require(len(parent.children)==len(meshes),"Hierarchie Drawable incomplete.")
        if GEN_LODS:
            for model in generated_models:
                geometry.make_lods(sys.modules[__name__],model,props,col)
        if GEN_COLLISION:
            geometry.make_collision(sys.modules[__name__],parent,generated_models,props,dh,col)
        dds_mib=sum(p.stat().st_size for p in out.glob("*.dds"))/(1024**2)
        say(f"Taille totale DDS : {dds_mib:.1f} Mio")
        if dds_mib>64 and EMBED_TEXTURES:
            warn("DDS volumineux : YDR potentiellement trop lourd pour le streaming. "
                 "Tester dans CodeWalker/FiveM ; DDS_MODE='BC' ou EMBED_TEXTURES=False + YTD si necessaire. "
                 "Reduire MAX_TEXTURE_SIZE pour des props decoratifs si necessaire.")
        if HIDE_ORIGINALS:
            for source in originals_visible:
                source.hide_set(True)
        select_only([parent],parent)
        say("CONVERSION TERMINEE. Drawable High selectionne, pret pour verification/export Gen8.")
        say(f"Textures : {out}")
        if not EMBED_TEXTURES:
            warn("Textures externes : créer un YTD dans Sollumz/CodeWalker puis associer au YTYP.")
        for model in generated_models:
            model.data.calc_loop_triangles()
            tri=len(model.data.loop_triangles)
            if tri>30000:
                warn(f"{model.name}: {tri:,} triangles High ; vérifier coût de streaming/LOD.")
        LAST_RESULT.update(success=True,drawable=parent.name,mesh_count=len(generated_models),statue=sources.statue,materials=len(model_cache),dds_count=len(list(out.glob("*.dds"))),
                           dds_mib=round(dds_mib,2),warnings=len(WARNINGS))
        say(f"Avertissements : {len(WARNINGS)}")
    except Exception:
        say(traceback.format_exc())
        # Nettoyage uniquement des nouvelles donnees (les DDS sont gardes pour diagnostic).
        for ob in reversed(CREATED_OBJECTS):
            if bpy.data.objects.get(ob.name)==ob:
                bpy.data.objects.remove(ob,do_unlink=True)
        for mesh in CREATED_MESHES:
            try:
                if mesh.users==0:
                    bpy.data.meshes.remove(mesh)
            except ReferenceError:
                pass
        for mat in CREATED_MATS:
            if mat.users==0:
                bpy.data.materials.remove(mat)
        for img in CREATED_IMAGES:
            if img.users==0:
                bpy.data.images.remove(img)
        for col in CREATED_COLLECTIONS:
            bpy.data.collections.remove(col)
        for ob,hidden in originals_visible.items():
            ob.hide_set(hidden)
        select_only(selected,original_active)
        raise
    finally:
        cleanup_temporaries()
        report=run_dir/"conversion_log.txt"
        report.write_text("\n".join(LOG)+"\n",encoding="utf-8")
        print(f"Rapport : {report}",flush=True)
    return dict(LAST_RESULT)


if __name__=="__main__":
    try:
        main()
    except Exception as exc:
        print("[DAZ > Sollumz] ECHEC :",exc,flush=True)
        raise
