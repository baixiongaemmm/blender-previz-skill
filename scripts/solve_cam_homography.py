"""
Pure-math multi-view camera + actor 1:1 3D trajectory solver (homography decomposition).

Pipeline:
1. Mask moving people with YOLO so only static architectural background features are matched.
2. Extract SIFT keypoints on static background and solve frame-to-frame homographies H_{t->t+1}.
3. Use pure-rotation constraint H = K R K^{-1} over wide-baseline pairs to optimize the unique
   camera focal length (lens_mm, 36mm full-frame equivalent) and per-frame SO(3) camera rotation.
4. Track the target actor's foot (u, v) and head (u, v) and anchor metric scale with actor_height
   to jointly optimize camera height (cam_z) and initial pitch (pitch0_deg).
5. Intersect per-frame foot rays with Z=0 floor, apply zero-phase Savitzky-Golay smoothing,
   and save camera + actor 3D data (.npz) with quantitative 2D reprojection error metrics.

Usage:
    python solve_cam_homography.py --video input.mp4 --out out_dir --start 115 --end 169 \
        --yolo yolov8x.pt --actor-height 1.75 --init-box 0.50,0.32,0.62,0.86
"""

import argparse
import math
import os
import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.signal import savgol_filter
from ultralytics import YOLO


def ray_intersect_z0(cam_pos, cam_R_bl, lens_mm, u, v, w, h):
    sensor_w = 36.0
    sensor_h = sensor_w * (h / float(w))
    x_c = (u / float(w) - 0.5) * sensor_w
    y_c = (0.5 - v / float(h)) * sensor_h
    z_c = -lens_mm
    d_world = cam_R_bl @ np.array([x_c, y_c, z_c], dtype=float)
    if d_world[2] >= -1e-5:
        return None
    t = -cam_pos[2] / d_world[2]
    return cam_pos + t * d_world


def project_point_bl(pt_w, cam_pos, cam_R_bl, lens_mm, w, h):
    p_c = cam_R_bl.T @ (pt_w - cam_pos)
    if p_c[2] >= -1e-4:
        return None
    sensor_w = 36.0
    sensor_h = sensor_w * (h / float(w))
    x_s = (p_c[0] / (-p_c[2])) * lens_mm
    y_s = (p_c[1] / (-p_c[2])) * lens_mm
    u = (x_s / sensor_w + 0.5) * w
    v = (0.5 - y_s / sensor_h) * h
    return np.array([u, v], dtype=float)


def parse_args():
    ap = argparse.ArgumentParser(description="Solve 1:1 camera & actor trajectory from live-action clip.")
    ap.add_argument("--video", required=True, help="Path to source video.")
    ap.add_argument("--out", required=True, help="Output directory for .npz result.")
    ap.add_argument("--start", type=int, required=True, help="Start frame (1-based, inclusive).")
    ap.add_argument("--end", type=int, required=True, help="End frame (1-based, inclusive).")
    ap.add_argument("--yolo", default="yolov8x.pt", help="Path or model name for YOLO person detector.")
    ap.add_argument("--actor-height", type=float, default=1.75, help="Reference standing height in meters.")
    ap.add_argument(
        "--init-box",
        default="0.40,0.25,0.60,0.88",
        help="Normalized initial actor bbox x1,y1,x2,y2 in [0,1] on start frame.",
    )
    ap.add_argument("--cam-z-bounds", default="1.4,4.5", help="Min,max camera height in meters.")
    ap.add_argument("--pitch-bounds", default="-15.0,35.0", help="Min,max downward pitch in degrees.")
    ap.add_argument("--smooth-window", type=int, default=15, help="Odd Savitzky-Golay window size.")
    return ap.parse_args()


def main():
    args = parse_args()
    os.makedirs(args.out, exist_ok=True)

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video: {args.video}")
    vid_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    vid_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_frames = args.end - args.start + 1

    yolo = YOLO(args.yolo)
    sift = cv2.SIFT_create(nfeatures=1500)
    bf = cv2.BFMatcher(cv2.NORM_L2)

    frames_bgr, bg_masks, all_boxes = [], [], []
    for i in range(n_frames):
        gf = args.start + i
        cap.set(cv2.CAP_PROP_POS_FRAMES, gf - 1)
        ok, im = cap.read()
        if not ok:
            raise RuntimeError(f"Failed to read frame {gf} from {args.video}")
        frames_bgr.append(im)
        res = yolo(im, classes=[0], conf=0.25, verbose=False)[0]
        boxes = res.boxes.xyxy.cpu().numpy() if len(res.boxes) > 0 else np.zeros((0, 4))
        all_boxes.append(boxes)
        mask = np.full((vid_h, vid_w), 255, dtype=np.uint8)
        for b in boxes:
            x1, y1, x2, y2 = [int(v) for v in b]
            mask[max(0, y1 - 10):min(vid_h, y2 + 10), max(0, x1 - 10):min(vid_w, x2 + 10)] = 0
        bg_masks.append(mask)
    cap.release()

    kps_list, des_list = [], []
    for i in range(n_frames):
        gray = cv2.cvtColor(frames_bgr[i], cv2.COLOR_BGR2GRAY)
        kp, des = sift.detectAndCompute(gray, bg_masks[i])
        kps_list.append(kp)
        des_list.append(des)

    H_step = []
    for i in range(n_frames - 1):
        if des_list[i] is None or des_list[i + 1] is None:
            H_step.append(np.eye(3))
            continue
        matches = bf.knnMatch(des_list[i], des_list[i + 1], k=2)
        good = [m for m, n in matches if m.distance < 0.72 * n.distance]
        if len(good) >= 12:
            pts1 = np.float32([kps_list[i][m.queryIdx].pt for m in good])
            pts2 = np.float32([kps_list[i + 1][m.trainIdx].pt for m in good])
            H, _ = cv2.findHomography(pts1, pts2, cv2.RANSAC, 2.0)
            H_step.append(H if H is not None else np.eye(3))
        else:
            H_step.append(np.eye(3))

    cx, cy = vid_w * 0.5, vid_h * 0.5
    stride = max(2, min(8, n_frames // 4))
    H_wide = []
    for i in range(0, max(1, n_frames - stride), max(1, stride // 2)):
        j = min(n_frames - 1, i + stride)
        if i == j or des_list[i] is None or des_list[j] is None:
            continue
        matches = bf.knnMatch(des_list[i], des_list[j], k=2)
        good = [m for m, n in matches if m.distance < 0.72 * n.distance]
        if len(good) >= 16:
            pts1 = np.float32([kps_list[i][m.queryIdx].pt for m in good])
            pts2 = np.float32([kps_list[j][m.trainIdx].pt for m in good])
            Hw, _ = cv2.findHomography(pts1, pts2, cv2.RANSAC, 2.5)
            if Hw is not None:
                H_wide.append(Hw)

    def focal_residual(params):
        f_px = params[0]
        K = np.array([[f_px, 0.0, cx], [0.0, f_px, cy], [0.0, 0.0, 1.0]])
        Kinv = np.linalg.inv(K)
        errs = []
        for H in H_wide:
            M = Kinv @ H @ K
            det = np.linalg.det(M)
            if det <= 1e-6:
                errs.extend([10.0, 10.0])
                continue
            M = M / (det ** (1.0 / 3.0))
            s = np.linalg.svd(M, compute_uv=False)
            errs.append((s[0] - 1.0) * 10.0)
            errs.append((s[2] - 1.0) * 10.0)
        return np.array(errs) if errs else np.array([0.0])

    res_f = least_squares(focal_residual, [vid_w * 0.9], bounds=([vid_w * 0.45], [vid_w * 2.5]))
    fx_px = float(res_f.x[0])
    lens_mm = (fx_px / float(vid_w)) * 36.0

    K = np.array([[fx_px, 0.0, cx], [0.0, fx_px, cy], [0.0, 0.0, 1.0]])
    Kinv = np.linalg.inv(K)
    R_cam_cv_seq = [np.eye(3)]
    for i in range(n_frames - 1):
        M = Kinv @ H_step[i] @ K
        U, _, Vt = np.linalg.svd(M)
        R_rel = U @ Vt
        if np.linalg.det(R_rel) < 0:
            R_rel = -R_rel
        R_cam_cv_seq.append(R_rel @ R_cam_cv_seq[-1])

    bx = [float(x) for x in args.init_box.split(",")]
    prev_box = np.array([bx[0] * vid_w, bx[1] * vid_h, bx[2] * vid_w, bx[3] * vid_h], dtype=float)
    foot_uv = np.zeros((n_frames, 2), dtype=float)
    head_uv = np.zeros((n_frames, 2), dtype=float)
    valid = np.zeros(n_frames, dtype=bool)
    for i in range(n_frames):
        boxes = all_boxes[i]
        best_b, best_score = None, 1e9
        prev_c = np.array([(prev_box[0] + prev_box[2]) * 0.5, (prev_box[1] + prev_box[3]) * 0.5])
        prev_h = prev_box[3] - prev_box[1]
        for b in boxes:
            c = np.array([(b[0] + b[2]) * 0.5, (b[1] + b[3]) * 0.5])
            bh = b[3] - b[1]
            if bh < vid_h * 0.15:
                continue
            dist = np.linalg.norm(c - prev_c)
            score = dist + 0.8 * abs(bh - prev_h)
            if dist < vid_w * 0.08 and abs(bh - prev_h) < prev_h * 0.30 and score < best_score:
                best_score = score
                best_b = b
        if best_b is not None:
            prev_box = best_b
            foot_uv[i] = [(best_b[0] + best_b[2]) * 0.5, best_b[3]]
            head_uv[i] = [(best_b[0] + best_b[2]) * 0.5, best_b[1]]
            valid[i] = True

    idx_v = np.where(valid)[0]
    if len(idx_v) < 2:
        raise RuntimeError("Actor tracking failed on too many frames; adjust --init-box.")
    for k in range(2):
        foot_uv[:, k] = np.interp(np.arange(n_frames), idx_v, foot_uv[idx_v, k])
        head_uv[:, k] = np.interp(np.arange(n_frames), idx_v, head_uv[idx_v, k])

    C_CV_TO_BL = np.diag([1.0, -1.0, -1.0])

    def build_cam_R_bl_seq(pitch0_deg, roll0_deg=0.0):
        p = math.radians(90.0 - pitch0_deg)
        r = math.radians(roll0_deg)
        Rx = np.array([[1, 0, 0], [0, math.cos(p), -math.sin(p)], [0, math.sin(p), math.cos(p)]])
        Ry = np.array([[math.cos(r), 0, math.sin(r)], [0, 1, 0], [-math.sin(r), 0, math.cos(r)]])
        R_c2w_cv0 = (Rx @ Ry) @ C_CV_TO_BL
        return np.array([R_c2w_cv0 @ R_cam_cv_seq[i].T @ C_CV_TO_BL for i in range(n_frames)])

    zmin, zmax = [float(x) for x in args.cam_z_bounds.split(",")]
    pmin, pmax = [float(x) for x in args.pitch_bounds.split(",")]

    def height_residual(params):
        cam_z, pitch0_deg = params
        cam_R_seq = build_cam_R_bl_seq(pitch0_deg)
        cpos = np.array([0.0, 0.0, cam_z])
        errs = []
        for i in idx_v:
            pf = ray_intersect_z0(cpos, cam_R_seq[i], lens_mm, foot_uv[i, 0], foot_uv[i, 1], vid_w, vid_h)
            if pf is None:
                errs.append(200.0)
                continue
            uv_h = project_point_bl(pf + np.array([0.0, 0.0, args.actor_height]), cpos, cam_R_seq[i], lens_mm, vid_w, vid_h)
            errs.append(200.0 if uv_h is None else (uv_h[1] - head_uv[i, 1]))
        return np.array(errs)

    res_h = least_squares(
        height_residual,
        [(zmin + zmax) * 0.5, max(pmin + 1.0, min(pmax - 1.0, 12.0))],
        bounds=([zmin, pmin], [zmax, pmax]),
    )
    cam_z_opt, pitch0_opt = float(res_h.x[0]), float(res_h.x[1])
    cam_R_bl = build_cam_R_bl_seq(pitch0_opt)
    cam_pos = np.tile(np.array([[0.0, 0.0, cam_z_opt]]), (n_frames, 1))

    pts_3d_raw = np.zeros((n_frames, 3), dtype=float)
    for i in range(n_frames):
        p = ray_intersect_z0(cam_pos[i], cam_R_bl[i], lens_mm, foot_uv[i, 0], foot_uv[i, 1], vid_w, vid_h)
        pts_3d_raw[i] = p if p is not None else (pts_3d_raw[i - 1] if i > 0 else np.array([0.0, 6.0, 0.0]))

    win = min(args.smooth_window, n_frames if n_frames % 2 == 1 else n_frames - 1)
    win = max(5, win)
    wx_sm = savgol_filter(pts_3d_raw[:, 0], win, 2)
    wy_sm = savgol_filter(pts_3d_raw[:, 1], win, 2)
    actor_pos = np.column_stack([wx_sm, wy_sm, np.zeros(n_frames)])
    actor_yaw = savgol_filter(np.degrees(np.arctan2(np.gradient(wx_sm), -np.gradient(wy_sm))), win, 2)

    foot_errs, head_errs = [], []
    for i in idx_v:
        uf = project_point_bl(actor_pos[i], cam_pos[i], cam_R_bl[i], lens_mm, vid_w, vid_h)
        uh = project_point_bl(actor_pos[i] + np.array([0.0, 0.0, args.actor_height]), cam_pos[i], cam_R_bl[i], lens_mm, vid_w, vid_h)
        if uf is not None:
            foot_errs.append(float(np.linalg.norm(uf - foot_uv[i])))
        if uh is not None:
            head_errs.append(float(np.linalg.norm(uh - head_uv[i])))

    out_npz = os.path.join(args.out, "cam_and_actor_1to1.npz")
    np.savez_compressed(
        out_npz,
        f_start=args.start,
        f_end=args.end,
        vid_w=vid_w,
        vid_h=vid_h,
        lens_mm=lens_mm,
        cam_z=cam_z_opt,
        pitch0_deg=pitch0_opt,
        cam_pos=cam_pos,
        cam_R=cam_R_bl,
        actor_pos=actor_pos,
        actor_yaw=actor_yaw,
        foot_uv=foot_uv,
        head_uv=head_uv,
        foot_err_px=float(np.mean(foot_errs)),
        head_err_px=float(np.mean(head_errs)),
    )
    print(
        f"[OK] lens={lens_mm:.2f}mm, cam_z={cam_z_opt:.3f}m, pitch0={pitch0_opt:.2f}deg | "
        f"foot_err={np.mean(foot_errs):.2f}px, head_err={np.mean(head_errs):.2f}px -> {out_npz}"
    )


if __name__ == "__main__":
    main()
