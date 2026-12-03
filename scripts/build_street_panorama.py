"""
Build a metric-ruler architectural panorama from a lateral dolly / pan live-action shot.

Stitches static background strips using frame-to-frame affine tracking and overlays a
pixel + estimated-meter coordinate grid so doors, storefronts, pillars, and lights can be
measured directly instead of guessed by eye.

Usage:
    python build_street_panorama.py --video clip.mp4 --out panorama.jpg \
        --start 1 --end 671 --px-per-meter 230
"""

import argparse
import os
import cv2
import numpy as np


def main():
    ap = argparse.ArgumentParser(description="Build measured architectural facade panorama from video.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", type=int, default=1)
    ap.add_argument("--end", type=int, default=0, help="0 = until end of video")
    ap.add_argument("--stride", type=int, default=6, help="Frame sampling stride for stitching")
    ap.add_argument("--px-per-meter", type=float, default=230.0, help="Approximate pixels per meter on facade")
    args = ap.parse_args()

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {args.video}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    f_end = args.end if args.end > 0 else total

    orb = cv2.ORB_create(1200)
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True)
    bg_mask = np.zeros((h, w), dtype=np.uint8)
    bg_mask[: int(h * 0.40), :] = 255
    bg_mask[:, : int(w * 0.20)] = 255
    bg_mask[:, int(w * 0.80) :] = 255

    samples = []
    xs = [0.0]
    cap.set(cv2.CAP_PROP_POS_FRAMES, args.start - 1)
    ok, prev = cap.read()
    if not ok:
        raise RuntimeError("Failed to read start frame.")
    samples.append((args.start, prev))
    kp_p, des_p = orb.detectAndCompute(cv2.cvtColor(prev, cv2.COLOR_BGR2GRAY), bg_mask)

    for f in range(args.start + args.stride, f_end + 1, args.stride):
        cap.set(cv2.CAP_PROP_POS_FRAMES, f - 1)
        ok, cur = cap.read()
        if not ok:
            break
        kp_c, des_c = orb.detectAndCompute(cv2.cvtColor(cur, cv2.COLOR_BGR2GRAY), bg_mask)
        dx = 0.0
        if des_p is not None and des_c is not None and len(des_p) > 20 and len(des_c) > 20:
            ms = sorted(bf.match(des_p, des_c), key=lambda m: m.distance)[:120]
            if len(ms) >= 12:
                pts1 = np.float32([kp_p[m.queryIdx].pt for m in ms])
                pts2 = np.float32([kp_c[m.trainIdx].pt for m in ms])
                M, _ = cv2.estimateAffinePartial2D(pts1, pts2, method=cv2.RANSAC, ransacReprojThreshold=2.5)
                if M is not None:
                    dx = float(-M[0, 2])
        xs.append(xs[-1] + dx)
        samples.append((f, cur))
        kp_p, des_p = kp_c, des_c
    cap.release()

    xs = np.array(xs, dtype=float)
    min_x = float(np.min(xs))
    max_x = float(np.max(xs))
    canvas_w = int(math.ceil(max_x - min_x)) + w + 20 if False else int(np.ceil(max_x - min_x)) + w + 20
    canvas = np.zeros((h, canvas_w, 3), dtype=np.float32)
    weight = np.zeros((h, canvas_w, 1), dtype=np.float32)

    for (_, im), x_off in zip(samples, xs):
        x0 = int(round(x_off - min_x)) + 10
        canvas[:, x0 : x0 + w] += im.astype(np.float32)
        weight[:, x0 : x0 + w] += 1.0

    pano = (canvas / np.maximum(weight, 1.0)).astype(np.uint8)

    # Overlay meter ruler relative to start-frame center (X = 0m)
    origin_px = int(round(-min_x)) + 10 + w // 2
    ppm = max(10.0, args.px_per_meter)
    for m in range(-30, 31):
        px = int(round(origin_px + m * ppm))
        if 0 <= px < canvas_w:
            color = (0, 255, 255) if m == 0 else (80, 220, 80)
            cv2.line(pano, (px, 0), (px, h - 1), color, 2 if m == 0 else 1)
            cv2.putText(pano, f"{m:+d}m", (px + 4, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    cv2.imwrite(args.out, pano, [cv2.IMWRITE_JPEG_QUALITY, 90])
    print(f"[OK] Panorama saved: {args.out} ({canvas_w}x{h}), X range=[{(0-origin_px)/ppm:.2f}m, {(canvas_w-origin_px)/ppm:.2f}m]")


if __name__ == "__main__":
    main()
