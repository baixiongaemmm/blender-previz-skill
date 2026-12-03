"""
High-precision 3D motion capture extractor (GVHMR + YOLOv8 + ViTPose-H + HMR2 + SimpleVO).

Exports per-shot 22-joint SMPL 3D axis-angle rotations (incam & global), root translations,
camera intrinsics K_fullimg, and camera rotations R_w2c to a compact .npz file for Blender previz.

Usage:
    python run_gvhmr_extract.py <video_path> <f_start_1based> <f_end_1based> <out_dir> [f_mm] [gvhmr_dir]

Environment override:
    GVHMR_DIR: Path to local GVHMR repository containing checkpoints (auto-detected if unset).
"""

import os
import sys
import cv2
import numpy as np
import torch
from pathlib import Path


def resolve_gvhmr_dir(cli_override: str = "") -> str:
    candidates = [
        cli_override,
        os.environ.get("GVHMR_DIR", ""),
        r"D:\blender-previz-pipeline\GVHMR",
        os.path.expanduser("~/GVHMR"),
    ]
    for c in candidates:
        if c and os.path.isdir(c):
            return c
    raise FileNotFoundError(
        "GVHMR directory not found. Set GVHMR_DIR environment variable or pass [gvhmr_dir] argument."
    )


def slice_video(src_video: str, f_start: int, f_end: int, dst_video: str):
    cap = cv2.VideoCapture(src_video)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    cap.set(cv2.CAP_PROP_POS_FRAMES, f_start - 1)
    os.makedirs(os.path.dirname(os.path.abspath(dst_video)), exist_ok=True)
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out = cv2.VideoWriter(dst_video, fourcc, fps, (w, h))
    count = 0
    for _ in range(f_end - f_start + 1):
        ok, frame = cap.read()
        if not ok:
            break
        out.write(frame)
        count += 1
    cap.release()
    out.release()
    return count, w, h, fps


@torch.no_grad()
def run_gvhmr_on_clip(
    src_video: str,
    f_start: int,
    f_end: int,
    out_dir: str,
    f_mm: int = 42,
    gvhmr_dir: str = "",
):
    gvhmr_root = resolve_gvhmr_dir(gvhmr_dir)
    sys.path.insert(0, gvhmr_root)
    os.chdir(gvhmr_root)

    from hydra import initialize_config_module, compose
    from hmr4d.configs import register_store_gvhmr
    from hmr4d.utils.pylogger import Log
    from hmr4d.utils.preproc import Tracker, Extractor, VitPoseExtractor, SimpleVO
    from hmr4d.utils.geo.hmr_cam import get_bbx_xys_from_xyxy, create_camera_sensor
    from hmr4d.utils.geo_transform import compute_cam_angvel
    from hmr4d.model.gvhmr.gvhmr_pl_demo import DemoPL
    from hmr4d.utils.net_utils import detach_to_cpu

    os.makedirs(out_dir, exist_ok=True)
    clip_path = os.path.join(out_dir, f"clip_f{f_start:03d}_{f_end:03d}.mp4")
    nframes, w, h, fps = slice_video(src_video, f_start, f_end, clip_path)
    Log.info(f"[GVHMR-Extract] Sliced {nframes} frames ({w}x{h} @ {fps:.2f}fps) -> {clip_path}")

    with initialize_config_module(version_base="1.3", config_module="hmr4d.configs"):
        register_store_gvhmr()
        cfg = compose(
            config_name="demo",
            overrides=[
                f"video_name=clip_f{f_start:03d}_{f_end:03d}",
                "static_cam=False",
                "verbose=False",
                "use_dpvo=False",
                f"f_mm={f_mm}",
                f"output_root={out_dir}",
            ],
        )

    Path(cfg.output_dir).mkdir(parents=True, exist_ok=True)
    Path(cfg.preprocess_dir).mkdir(parents=True, exist_ok=True)
    paths = cfg.paths

    if not Path(paths.bbx).exists():
        Log.info("[1/5] Running YOLO Tracker...")
        tracker = Tracker()
        bbx_xyxy = tracker.get_one_track(clip_path).float()
        bbx_xys = get_bbx_xys_from_xyxy(bbx_xyxy, base_enlarge=1.2).float()
        torch.save({"bbx_xyxy": bbx_xyxy, "bbx_xys": bbx_xys}, paths.bbx)
        del tracker
        torch.cuda.empty_cache()
    else:
        bbx_xys = torch.load(paths.bbx, weights_only=False)["bbx_xys"]

    if not Path(paths.vitpose).exists():
        Log.info("[2/5] Running ViTPose-H...")
        vp = VitPoseExtractor()
        vitpose = vp.extract(clip_path, bbx_xys)
        torch.save(vitpose, paths.vitpose)
        del vp
        torch.cuda.empty_cache()

    if not Path(paths.vit_features).exists():
        Log.info("[3/5] Running HMR2 Feature Extractor...")
        ext = Extractor()
        vit_features = ext.extract_video_features(clip_path, bbx_xys)
        torch.save(vit_features, paths.vit_features)
        del ext
        torch.cuda.empty_cache()

    if not Path(paths.slam).exists():
        Log.info("[4/5] Running SimpleVO camera tracking...")
        simple_vo = SimpleVO(clip_path, scale=0.5, step=8, method="sift", f_mm=f_mm)
        vo_results = simple_vo.compute()
        torch.save(vo_results, paths.slam)

    Log.info("[5/5] Running GVHMR 3D Motion Recovery on GPU...")
    traj = torch.load(paths.slam, weights_only=False)
    R_w2c = torch.from_numpy(traj[:, :3, :3])
    K_fullimg = create_camera_sensor(w, h, f_mm)[2].repeat(nframes, 1, 1)

    data = {
        "length": torch.tensor(nframes),
        "bbx_xys": torch.load(paths.bbx, weights_only=False)["bbx_xys"],
        "kp2d": torch.load(paths.vitpose, weights_only=False),
        "K_fullimg": K_fullimg,
        "cam_angvel": compute_cam_angvel(R_w2c),
        "f_imgseq": torch.load(paths.vit_features, weights_only=False),
    }

    model: DemoPL = hydra.utils.instantiate(cfg.model, _recursive_=False)
    model.load_pretrained_model(cfg.ckpt_path)
    model = model.eval().cuda()
    pred = model.predict(data, static_cam=False)
    pred = detach_to_cpu(pred)

    out_npz = os.path.join(out_dir, f"gvhmr_f{f_start:03d}_{f_end:03d}.npz")
    incam = pred["smpl_params_incam"]
    glob = pred["smpl_params_global"]
    np.savez(
        out_npz,
        video=src_video,
        f_start=f_start,
        f_end=f_end,
        width=w,
        height=h,
        fps=fps,
        f_mm=f_mm,
        incam_global_orient=incam["global_orient"].numpy(),
        incam_body_pose=incam["body_pose"].numpy(),
        incam_transl=incam["transl"].numpy(),
        global_orient=glob["global_orient"].numpy(),
        global_body_pose=glob["body_pose"].numpy(),
        global_transl=glob["transl"].numpy(),
        R_w2c=R_w2c.numpy(),
        K_fullimg=K_fullimg[0].numpy(),
    )
    print("GVHMR_EXTRACT_DONE:", out_npz)


if __name__ == "__main__":
    vid = sys.argv[1]
    fs = int(sys.argv[2])
    fe = int(sys.argv[3])
    od = sys.argv[4]
    fmm = int(sys.argv[5]) if len(sys.argv) > 5 else 42
    gdir = sys.argv[6] if len(sys.argv) > 6 else ""
    run_gvhmr_on_clip(vid, fs, fe, od, f_mm=fmm, gvhmr_dir=gdir)
