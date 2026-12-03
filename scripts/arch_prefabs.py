"""
Procedural architectural prefab library for Blender previz (L2/L3).

Eliminates ad-hoc add_box coordinate guessing and coplanar Z-fighting flicker:
- build_cutout_wall(): splits a wall around rectangular openings into clean non-overlapping segments.
- build_recessed_door(): recessed doorway with frame, leaf, offset glass, optional mullions, and steps.
- build_storefront(): storefront strictly clamped to [x_min, x_max] pillar bounds (prevents light bleed).
- export_layout_json() / load_layout_json(): round-trip scene_layout.json for viewport fine-tuning.
"""

import json
import math
import bpy
import bmesh
from mathutils import Vector, Euler


def _make_beveled_box(name, size, bevel_width=0.015):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel_width > 0.0 and min(size) > bevel_width * 2.5:
        bmesh.ops.bevel(
            bm,
            geom=list(bm.edges),
            offset=bevel_width,
            segments=2,
            affect="EDGES",
            clamp_overlap=True,
        )
    bm.to_mesh(mesh)
    bm.free()
    return bpy.data.objects.new(name, mesh)


def add_box(name, loc, size, mat, coll, rot_deg=(0.0, 0.0, 0.0), bevel=0.015):
    obj = _make_beveled_box(name, size, bevel_width=bevel)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot_deg], "XYZ")
    if mat is not None:
        obj.data.materials.append(mat)
    coll.objects.link(obj)
    return obj


def build_cutout_wall(
    prefix,
    x_min,
    x_max,
    y_center,
    z_min,
    z_max,
    thickness,
    openings,
    mat_wall,
    coll,
):
    """
    Build a wall along X from x_min to x_max with real non-overlapping openings.
    openings: list of dicts [{"x0": float, "x1": float, "z0": float, "z1": float}, ...]
    Never overlaps door/window panels, eliminating EEVEE Z-fighting flicker by construction.
    """
    objs = []
    sorted_ops = sorted(openings, key=lambda o: o["x0"])
    cursor_x = x_min
    idx = 0

    for op in sorted_ops:
        ox0 = max(x_min, op["x0"])
        ox1 = min(x_max, op["x1"])
        oz0 = max(z_min, op["z0"])
        oz1 = min(z_max, op["z1"])
        if ox1 <= ox0:
            continue
        # Left solid pier before opening
        if ox0 - cursor_x > 0.02:
            w = ox0 - cursor_x
            objs.append(
                add_box(
                    f"{prefix}_Pier_{idx}",
                    ((cursor_x + ox0) * 0.5, y_center, (z_min + z_max) * 0.5),
                    (w, thickness, z_max - z_min),
                    mat_wall,
                    coll,
                )
            )
            idx += 1
        # Top header above opening
        if z_max - oz1 > 0.02:
            objs.append(
                add_box(
                    f"{prefix}_Header_{idx}",
                    ((ox0 + ox1) * 0.5, y_center, (oz1 + z_max) * 0.5),
                    (ox1 - ox0, thickness, z_max - oz1),
                    mat_wall,
                    coll,
                )
            )
        # Bottom sill below opening
        if oz0 - z_min > 0.02:
            objs.append(
                add_box(
                    f"{prefix}_Sill_{idx}",
                    ((ox0 + ox1) * 0.5, y_center, (z_min + oz0) * 0.5),
                    (ox1 - ox0, thickness, oz0 - z_min),
                    mat_wall,
                    coll,
                )
            )
        cursor_x = max(cursor_x, ox1)
        idx += 1

    # Trailing solid pier
    if x_max - cursor_x > 0.02:
        objs.append(
            add_box(
                f"{prefix}_Pier_End",
                ((cursor_x + x_max) * 0.5, y_center, (z_min + z_max) * 0.5),
                (x_max - cursor_x, thickness, z_max - z_min),
                mat_wall,
                coll,
            )
        )
    return objs


def build_recessed_door(
    prefix,
    x_center,
    y_wall,
    width,
    height,
    mats,
    coll,
    steps=2,
    glass_ratio=0.52,
    mullions=(2, 2),
):
    """
    Build a recessed door with pillars, steps, door leaf, non-coplanar glass panel, and mullions.
    mats: dict with keys {"trim", "door", "light"}
    """
    objs = []
    step_h = 0.14
    base_z = steps * step_h
    for s in range(steps):
        depth = 0.56 - s * 0.18
        objs.append(
            add_box(
                f"{prefix}_Step{s+1}",
                (x_center, y_wall - depth * 0.5, step_h * (s + 0.5)),
                (width + 0.24, depth, step_h),
                mats["trim"],
                coll,
            )
        )

    leaf_h = max(1.8, height - base_z)
    objs.append(
        add_box(
            f"{prefix}_Leaf",
            (x_center, y_wall + 0.12, base_z + leaf_h * 0.5),
            (width, 0.08, leaf_h),
            mats["door"],
            coll,
        )
    )

    if glass_ratio > 0.0:
        gw = width * 0.72
        gh = leaf_h * glass_ratio
        gz = base_z + leaf_h * 0.62
        # Offset 0.08m in front of leaf to guarantee zero Z-fighting
        objs.append(
            add_box(
                f"{prefix}_Glass",
                (x_center, y_wall + 0.04, gz),
                (gw, 0.04, gh),
                mats["light"],
                coll,
                bevel=0.01,
            )
        )
        cols, rows = mullions
        for c in range(1, cols):
            mx = x_center - gw * 0.5 + gw * (c / float(cols))
            objs.append(
                add_box(
                    f"{prefix}_MullV_{c}",
                    (mx, y_wall + 0.01, gz),
                    (0.04, 0.04, gh + 0.02),
                    mats["trim"],
                    coll,
                    bevel=0.005,
                )
            )
        for r in range(1, rows):
            mz = gz - gh * 0.5 + gh * (r / float(rows))
            objs.append(
                add_box(
                    f"{prefix}_MullH_{r}",
                    (x_center, y_wall + 0.01, mz),
                    (gw + 0.02, 0.04, 0.04),
                    mats["trim"],
                    coll,
                    bevel=0.005,
                )
            )
    return objs


def build_storefront(
    prefix,
    x_min,
    x_max,
    y_wall,
    mats,
    coll,
    base_h=0.84,
    window_h=1.92,
    bays=2,
    light_fill=0.94,
    shelf_h=0.44,
):
    """
    Build a storefront strictly clamped to [x_min, x_max] so light panels can never bleed past pillars.
    mats: dict with keys {"wall", "trim", "recess", "light"}
    """
    objs = []
    total_w = max(0.4, x_max - x_min)
    cx = (x_min + x_max) * 0.5
    win_z = base_h + window_h * 0.5

    objs.append(add_box(f"{prefix}_Base", (cx, y_wall - 0.02, base_h * 0.5), (total_w, 0.32, base_h), mats["trim"], coll))
    objs.append(add_box(f"{prefix}_Recess", (cx, y_wall + 0.16, win_z), (total_w - 0.06, 0.16, window_h), mats["recess"], coll))
    objs.append(
        add_box(
            f"{prefix}_Top",
            (cx, y_wall - 0.02, base_h + window_h + 0.45),
            (total_w, 0.34, 0.90),
            mats["wall"],
            coll,
        )
    )

    bay_w = (total_w - 0.10) / float(max(1, bays))
    for b in range(bays):
        bx = x_min + 0.05 + bay_w * (b + 0.5)
        lw = max(0.1, (bay_w - 0.08) * light_fill)
        lh = max(0.1, (window_h - 0.10) * light_fill)
        objs.append(add_box(f"{prefix}_Light_{b+1}", (bx, y_wall + 0.09, win_z), (lw, 0.05, lh), mats["light"], coll, bevel=0.01))
        if shelf_h > 0.0:
            objs.append(
                add_box(
                    f"{prefix}_Shelf_{b+1}",
                    (bx, y_wall + 0.02, base_h + shelf_h * 0.5 + 0.04),
                    (max(0.1, bay_w - 0.14), 0.22, shelf_h),
                    mats["trim"],
                    coll,
                )
            )
    return objs


def export_layout_json(collection_name, out_json):
    """Export all mesh object transforms in a collection to scene_layout.json after viewport tweaks."""
    coll = bpy.data.collections.get(collection_name)
    if coll is None:
        raise KeyError(f"Collection not found: {collection_name}")
    items = []
    for o in coll.objects:
        if o.type != "MESH":
            continue
        items.append(
            {
                "name": o.name,
                "location": [round(float(v), 4) for v in o.location],
                "dimensions": [round(float(v), 4) for v in o.dimensions],
                "rotation_deg": [round(math.degrees(float(a)), 2) for a in o.rotation_euler],
            }
        )
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump({"collection": collection_name, "objects": items}, f, ensure_ascii=False, indent=2)
    return out_json


def load_layout_json(in_json):
    with open(in_json, "r", encoding="utf-8") as f:
        return json.load(f)
