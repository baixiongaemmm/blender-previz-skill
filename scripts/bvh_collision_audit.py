"""
Blender BVHTree mathematical collision & ground-contact audit utility.

Can be imported inside any Blender previz build script, or run standalone:
    blender --background scene.blend --python bvh_collision_audit.py -- \
        --actor-prefix Actor_ --env-prefix Env_ --step 5 --out audit.json
"""

import argparse
import json
import sys
import bpy
import bmesh
from mathutils.bvhtree import BVHTree


def bvh_from_object(obj, depsgraph):
    eval_obj = obj.evaluated_get(depsgraph)
    mesh = eval_obj.to_mesh()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bm.transform(eval_obj.matrix_world)
    bvh = BVHTree.FromBMesh(bm)
    min_z = min((v.co.z for v in bm.verts), default=0.0)
    bm.free()
    eval_obj.to_mesh_clear()
    return bvh, min_z


def run_bvh_audit(scene, actor_parts, env_objs, sample_frames, ignore_floor_substr="Floor"):
    """Return (clip_events, mean_foot_z_err_m, max_foot_z_err_m)."""
    clip_events = []
    foot_z_errs = []
    for fno in sample_frames:
        scene.frame_set(fno)
        bpy.context.view_layer.update()
        depsgraph = bpy.context.evaluated_depsgraph_get()
        env_bvhs = [
            (o.name, bvh_from_object(o, depsgraph)[0])
            for o in env_objs
            if o.type == "MESH" and ignore_floor_substr not in o.name
        ]
        min_actor_z = 999.0
        for p in actor_parts:
            if p.type != "MESH":
                continue
            pbvh, mz = bvh_from_object(p, depsgraph)
            if mz < min_actor_z:
                min_actor_z = mz
            for ename, ebvh in env_bvhs:
                if pbvh.overlap(ebvh):
                    clip_events.append({"frame": int(fno), "actor_part": p.name, "env_object": ename})
        if min_actor_z < 999.0:
            foot_z_errs.append(abs(min_actor_z))
    mean_err = sum(foot_z_errs) / len(foot_z_errs) if foot_z_errs else 0.0
    max_err = max(foot_z_errs) if foot_z_errs else 0.0
    return clip_events, mean_err, max_err


def main():
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser(description="Run BVHTree collision and grounding audit on current .blend.")
    ap.add_argument("--actor-prefix", default="Actor", help="Name prefix for actor mesh objects.")
    ap.add_argument("--env-prefix", default="", help="Optional name prefix for environment mesh objects.")
    ap.add_argument("--step", type=int, default=5, help="Frame sampling stride.")
    ap.add_argument("--out", default="", help="Optional JSON output path.")
    args = ap.parse_args(argv)

    scene = bpy.context.scene
    actor_parts = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(args.actor_prefix)]
    if args.env_prefix:
        env_objs = [o for o in bpy.data.objects if o.type == "MESH" and o.name.startswith(args.env_prefix)]
    else:
        actor_set = set(actor_parts)
        env_objs = [o for o in bpy.data.objects if o.type == "MESH" and o not in actor_set]

    frames = list(range(scene.frame_start, scene.frame_end + 1, max(1, args.step)))
    if scene.frame_end not in frames:
        frames.append(scene.frame_end)

    clips, mean_z, max_z = run_bvh_audit(scene, actor_parts, env_objs, frames)
    report = {
        "frames_checked": len(frames),
        "actor_meshes": len(actor_parts),
        "env_meshes": len(env_objs),
        "clip_count": len(clips),
        "mean_foot_z_err_cm": round(mean_z * 100.0, 2),
        "max_foot_z_err_cm": round(max_z * 100.0, 2),
        "clips": clips[:50],
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
