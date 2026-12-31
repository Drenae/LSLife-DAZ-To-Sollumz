# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a selection into static mesh parts, without modifying Blender data."""
from dataclasses import dataclass


@dataclass
class SourceSelection:
    meshes: list
    grouped_meshes: set
    roots: list
    skipped: list
    anchor: object

    @property
    def statue(self):
        return bool(self.grouped_meshes)


def is_drawable(obj):
    # A generated Drawable is also an Empty. Never expand it as a DAZ group.
    return str(getattr(obj, "sollum_type", "")).lower().endswith(("drawable", "drawable_model"))


def collect(context):
    """Meshes explicitly selected, or visible descendants/skins of selected groups.

    Armature modifiers also locate detached clothing, hair, etc. Recursion stays
    within the active view layer; unrelated meshes and automatic rig widgets
    are never included. Selecting an individual mesh retains V5.0 behaviour.
    """
    selected = list(context.selected_objects)
    roots = [o for o in selected if o.type in {"ARMATURE", "EMPTY"} and not is_drawable(o)]
    explicit = {o for o in selected if o.type == "MESH"}
    grouped = set()
    skipped = []
    rigs = set()
    if roots:
        root_set = set(roots)
        layer = context.view_layer
        objects = list(layer.objects)
        def descendant(obj, parents):
            p = obj
            while p:
                if p in parents:
                    return True
                # Do not walk into an existing Sollumz Drawable.
                if is_drawable(p):
                    return False
                p = p.parent
            return False
        rigs = {o for o in objects if o.type == "ARMATURE" and descendant(o, root_set)}
        widgets = {
            bone.custom_shape
            for rig in rigs
            for bone in rig.pose.bones
            if bone.custom_shape
        }
        viewport = getattr(context, "space_data", None)
        if getattr(viewport, "type", None) != "VIEW_3D":
            viewport = None
        for o in objects:
            if o.type != "MESH" or is_drawable(o):
                continue
            related = descendant(o, root_set) or any(
                mod.type == "ARMATURE" and mod.object in rigs
                for mod in o.modifiers
            )
            if not related:
                continue
            if o not in explicit:
                if o in widgets:
                    skipped.append((o.name, "rig widget"))
                    continue
                if not o.visible_get(view_layer=layer, viewport=viewport):
                    skipped.append((o.name, "hidden in viewport"))
                    continue
            grouped.add(o)
    # Stable order, with the actively selected mesh first for single-mesh workflow.
    active = context.view_layer.objects.active
    meshes = sorted(explicit | grouped, key=lambda o: (o != active, o.name.casefold(), o.name))
    # Hide only source groups that really contributed parts; normally the selected
    # armature and not any unrelated selected Empty. Never hide individual bones.
    contributing_roots = []
    if grouped:
        for root in roots:
            root_rigs = {r for r in rigs if descendant(r, {root})}
            if any(descendant(o, {root}) or any(
                mod.type == "ARMATURE" and mod.object in root_rigs for mod in o.modifiers
            ) for o in grouped):
                contributing_roots.append(root)
        # Also hide nested armatures when using Hide Original Objects.
        contributing_roots.extend(r for r in sorted(rigs, key=lambda x:x.name)
                                  if r not in contributing_roots)
    # A contributing selected armature/Empty gives the combined asset its name
    # and origin, even when other unrelated empties were selected.
    anchor = active if active in meshes or active in contributing_roots else (
        contributing_roots[0] if contributing_roots else (meshes[0] if meshes else None)
    )
    return SourceSelection(meshes, grouped, contributing_roots, sorted(skipped), anchor)
