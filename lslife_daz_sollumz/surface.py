"""Translate supported DAZ surface wrappers on a disposable material.
Never modify group definitions, source material, images, or object.
GTA Legacy has no Shader-to-RGB lighting or DAZ layered BRDF.
"""
import bpy
import re


def origin(socket):
    if socket is None or not socket.is_linked:
        return None
    link = socket.links[0]
    seen = set()
    while link.from_node.type == 'REROUTE':
        node = link.from_node
        if node.as_pointer() in seen or not node.inputs[0].is_linked:
            return None
        seen.add(node.as_pointer())
        link = node.inputs[0].links[0]
    return link.from_socket


def group_kind(node):
    if node.type != 'GROUP' or not node.node_tree:
        return ''
    # Diffeomorphic can duplicate a group with Blender's numeric suffix.
    name = re.sub(r'\.\d+$', '', node.node_tree.name).casefold()
    names = {
        'daz top coat': ('coat', {'Fac','BSDF','Roughness','Normal'}, {'MIX_SHADER','BSDF_GLOSSY'}),
        'daz toon diffuse': ('toon_diffuse', {'Color','Ambience','Normal'}, {'SHADERTORGB','BSDF_DIFFUSE'}),
        'daz toon glossy': ('toon_glossy', {'Input','Reflection','Roughness','Normal'}, {'SHADERTORGB','BSDF_GLOSSY'}),
        'daz toon light': ('toon_light', {'Input'}, {'MIX','HUE_SAT'}),
        'daz transparent': ('transparent', {'Fac','BSDF','Color'}, {'MIX_SHADER','BSDF_TRANSPARENT'}),
        'daz translucent': ('translucent', {'Fac','BSDF','Color','Normal'}, {'MIX_SHADER','BSDF_TRANSLUCENT'}),
        'daz flakes': ('flakes', {'Fac','BSDF','Color','Roughness','Strength','Distance','Scale','From Min','Normal'}, {'MIX_SHADER','BSDF_GLOSSY','TEX_NOISE','BUMP'}),
        'daz ray clip': ('ray_clip', {'Shader','Color'}, {'MIX_SHADER','BSDF_TRANSPARENT','LIGHT_PATH'}),
    }
    entry = names.get(name)
    if entry:
        kind, inputs, types = entry
        actual = {n.type for n in node.node_tree.nodes}
        if inputs <= {s.name for s in node.inputs} and types <= actual:
            return kind
    return ''


def assign(tree, target, source):
    """Copy an input value or its explicit link, retaining socket conversion."""
    link = origin(source)
    if link is not None:
        tree.links.new(link, target)
    else:
        target.default_value = source.default_value


def active_output(mat):
    return next((n for n in mat.node_tree.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output), None)


def normalize(core, mat):
    """Return original for direct Principled; otherwise translated temporary copy.
    Reject arbitrary unsupported closure graphs, rather than losing materials silently.
    """
    if not mat or not mat.node_tree:
        return mat, False
    output = active_output(mat)
    s = origin(output.inputs.get('Surface')) if output else None
    if s is None or s.node.type == 'BSDF_PRINCIPLED':
        return mat, False
    copy = mat.copy()
    copy.name = 'LSLife_TMP_Surface_' + mat.name[:32]
    copy.use_fake_user = False
    core.TEMP_MATS.append(copy)
    tree = copy.node_tree
    output = active_output(copy)
    s = origin(output.inputs['Surface'])
    visited = set()

    def principled():
        bs = tree.nodes.new('ShaderNodeBsdfPrincipled')
        bs.inputs['Base Color'].default_value = (.8,.8,.8,1)
        bs.inputs['Roughness'].default_value = .65
        bs.inputs['Metallic'].default_value = 0
        bs.inputs['Alpha'].default_value = 1
        return bs

    def transparent():
        bs = principled()
        bs.inputs['Alpha'].default_value = 0
        bs.inputs['Specular IOR Level'].default_value = 0
        bs.inputs['Base Color'].default_value = (1,1,1,1)
        return bs

    def opacity(bs, fac, invert=False):
        a = bs.inputs['Alpha']
        # The Mix Shader clamps its factor. Match that before multiplying.
        link = origin(fac)
        if link is None:
            value = max(0., min(1., float(fac.default_value)))
            value = 1-value if invert else value
            if not a.is_linked:
                a.default_value *= value
                return bs
            factor = None
        else:
            clamp = tree.nodes.new('ShaderNodeClamp')
            tree.links.new(link, clamp.inputs['Value'])
            factor = clamp.outputs[0]
            if invert:
                sub = tree.nodes.new('ShaderNodeMath'); sub.operation = 'SUBTRACT'
                sub.inputs[0].default_value = 1
                tree.links.new(factor, sub.inputs[1]); factor = sub.outputs[0]
        if factor is not None and not a.is_linked and a.default_value == 1:
            tree.links.new(factor, a)
            return bs
        mul = tree.nodes.new('ShaderNodeMath'); mul.operation = 'MULTIPLY'
        assign(tree, mul.inputs[0], a)
        if factor is not None: tree.links.new(factor, mul.inputs[1])
        else: mul.inputs[1].default_value = value
        tree.links.new(mul.outputs[0], a)
        return bs

    def convert(sock, depth=0):
        if sock is None or depth>32:
            raise RuntimeError(f'{mat.name}: branche shader absente ou trop profonde.')
        node = sock.node
        key = node.as_pointer()
        if key in visited:
            raise RuntimeError(f'{mat.name}: graphe shader cyclique.')
        visited.add(key)
        kind = group_kind(node)
        if node.type == 'BSDF_PRINCIPLED':
            return node
        if node.type == 'BSDF_TRANSPARENT':
            core.warn(f'{mat.name}: surface transparente intégrale, alpha 0 (slot conservé).')
            return transparent()
        if kind == 'coat':
            bs = convert(origin(node.inputs['BSDF']),depth+1)
            core.warn(f'{mat.name}: DAZ Top Coat -> diffuse, specular et relief du BSDF de base ; couche Fresnel séparée non reproductible dans GTA Legacy.')
            return bs
        if kind in {'translucent', 'flakes'}:
            # These are layered scattering/reflection lobes, not cutout masks.
            # Preserve the underlying surface and all of its maps. In particular,
            # do not confuse translucency on cloth/skin/hair with transparency.
            bs = convert(origin(node.inputs['BSDF']),depth+1)
            effect = ('diffusion de la lumière à travers la matière'
                      if kind == 'translucent' else 'micro-reflets procéduraux des paillettes')
            core.warn(f'{mat.name}: {node.node_tree.name} -> BSDF de base conservé ; {effect} non reproductible dans GTA Legacy.')
            return bs
        if kind == 'ray_clip':
            bs = convert(origin(node.inputs['Shader']),depth+1)
            trans = bs.inputs.get('Transmission Weight')
            if trans is not None and not trans.is_linked and trans.default_value >= .999:
                # A fully transmissive lens/moisture film must not become an
                # opaque white overlay. Keep its slot and geometry, alpha 0.
                alpha = bs.inputs['Alpha']
                for link in list(alpha.links):
                    tree.links.remove(link)
                alpha.default_value = 0
                trans.default_value = 0
                core.warn(f'{mat.name}: DAZ Ray Clip avec transmission totale -> alpha 0 ; géométrie conservée, réfraction et reflet de la pellicule non reproduits.')
            else:
                core.warn(f'{mat.name}: DAZ Ray Clip -> BSDF de base conservé ; visibilité selon les rayons non reproductible dans GTA Legacy.')
            return bs
        if kind == 'toon_diffuse':
            bs = principled()
            assign(tree,bs.inputs['Base Color'],node.inputs['Color'])
            if node.inputs['Normal'].is_linked:
                assign(tree,bs.inputs['Normal'],node.inputs['Normal'])
            bs.inputs['Specular IOR Level'].default_value = 0
            core.warn(f'{mat.name}: DAZ Toon Diffuse -> couleur originale et relief ; ombrage toon dynamique remplacé par éclairage GTA.')
            return bs
        if kind == 'toon_glossy':
            bs = convert(origin(node.inputs['Input']),depth+1)
            # Specular reflection is a scalar in Legacy, not Eevee Shader-to-RGB.
            refl = node.inputs['Reflection']
            if refl.is_linked:
                assign(tree,bs.inputs['Specular IOR Level'],refl)
            else:
                bs.inputs['Specular IOR Level'].default_value = max(0., min(1., sum(refl.default_value[:3])/3))
            assign(tree,bs.inputs['Roughness'],node.inputs['Roughness'])
            if node.inputs['Normal'].is_linked:
                assign(tree,bs.inputs['Normal'],node.inputs['Normal'])
            core.warn(f'{mat.name}: DAZ Toon Glossy -> reflet GTA approximatif.')
            return bs
        if kind == 'toon_light':
            bs = convert(origin(node.inputs['Input']),depth+1)
            # Preserve the static light tint/intensity; do not bake scene light/shadows.
            rgb = next((n for n in node.node_tree.nodes if n.type=='RGB' and n.label=='Light Color'),None)
            val = next((n for n in node.node_tree.nodes if n.type=='VALUE' and n.label=='Light Intensity'),None)
            if rgb is None or val is None:
                core.warn(f'{mat.name}: paramètres DAZ Toon Light non identifiés ; couleur de base conservée.')
            else:
                tint = list(rgb.outputs[0].default_value[:3])
                strength = float(val.outputs[0].default_value)
                if any(abs(x-1)>1e-6 for x in tint) or abs(strength-1)>1e-6:
                    base=bs.inputs['Base Color']
                    mix=tree.nodes.new('ShaderNodeMixRGB'); mix.blend_type='MULTIPLY'
                    mix.inputs[0].default_value=1
                    assign(tree,mix.inputs[1],base)
                    mix.inputs[2].default_value=(*[max(0., x*strength) for x in tint],1)
                    tree.links.new(mix.outputs[0],base)
            return bs
        if kind == 'transparent':
            bs = convert(origin(node.inputs['BSDF']),depth+1)
            core.say(f'  {mat.name}: masque DAZ Transparent conservé (Fac = opacité).')
            return opacity(bs,node.inputs['Fac'])
        if node.type == 'MIX_SHADER':
            a,b = origin(node.inputs[1]),origin(node.inputs[2])
            if a is not None and b is not None:
                # Diffeomorphic can mix a translucent wrapper with its *own*
                # underlying opaque BSDF using metallic as the mixer. Both
                # reduce to the same closure once the scattering lobe is omitted.
                # Only collapse when the actual linked output is identical.
                for wrapped, other in ((a,b),(b,a)):
                    if group_kind(wrapped.node) in {'translucent', 'flakes', 'coat'}:
                        base = origin(wrapped.node.inputs['BSDF'])
                        if base is not None and base.as_pointer() == other.as_pointer():
                            core.warn(f'{mat.name}: Mix Shader avec deux branches du même BSDF -> conservation des textures du BSDF de base.')
                            return convert(wrapped,depth+1)
                at,bt=a.node.type=='BSDF_TRANSPARENT',b.node.type=='BSDF_TRANSPARENT'
                if at and bt:
                    return transparent()
                if at != bt:
                    core.warn(f'{mat.name}: Mix Shader avec Transparent -> masque alpha.')
                    return opacity(convert(b if at else a,depth+1),node.inputs[0],invert=bt)
        raise RuntimeError(f'{mat.name}: shader de surface {node.name} ({node.type}) non pris en charge ; aucune approximation silencieuse.')

    bs = convert(s)
    tree.links.new(bs.outputs[0],output.inputs['Surface'])
    displacement = output.inputs.get('Displacement')
    if displacement and displacement.is_linked:
        core.warn(f'{mat.name}: déplacement shader non exporté ; géométrie évaluée et relief du BSDF conservés.')

    return copy, True
