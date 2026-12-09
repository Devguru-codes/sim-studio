"""The camera of a render3 shot, outside Blender. render3 places its camera with path(); compose.py uses the same
path and project() to draw things (sound rings) where they happen in the world. Plain numpy: importable anywhere."""
import math
import numpy as np

ANGLE = (58.0, -40.0)                    # render3's default --angle: tilt from vertical, azimuth (deg)


def path(center, size, push, frames, xy, ticks_per_frame, follow=None):
    """(cx, cy, ortho_scale) per frame: a slow drift, or a smoothed follow of one person, with an optional push-in."""
    out, (cx, cy) = [], center
    for f in range(frames):
        if follow is not None:
            tf = min(f * ticks_per_frame, len(xy) - 1.001)
            k0 = int(tf); u = tf - k0
            p = xy[k0] * (1 - u) + xy[k0 + 1] * u
            tx, ty = float(p[follow, 0]), float(p[follow, 1])
            cx, cy = (tx, ty) if f == 0 else (cx + (tx - cx) * 0.08, cy + (ty - cy) * 0.08)
        else:
            cx, cy = center[0] + f * 0.01, center[1] + f * 0.006
        prog = f / max(1, frames - 1)
        out.append((cx, cy, size * (1 + (push - 1) * (prog * prog * (3 - 2 * prog)))))
    return out


def rotation(angle=ANGLE):
    """Blender's XYZ euler (tilt, 0, azimuth) as a matrix: camera axes in world space."""
    ax, az = math.radians(angle[0]), math.radians(angle[1])
    rx = np.array([[1, 0, 0], [0, math.cos(ax), -math.sin(ax)], [0, math.sin(ax), math.cos(ax)]])
    rz = np.array([[math.cos(az), -math.sin(az), 0], [math.sin(az), math.cos(az), 0], [0, 0, 1]])
    return rz @ rx


def project(x, y, z, cam, res, angle=ANGLE):
    """World point -> (u, v) in 0..1 from the top-left, like world_to_camera_view with v flipped (ortho camera)."""
    R = rotation(angle)
    cx, cy, scale = cam
    view = R @ np.array([0.0, 0.0, -1.0])
    q = R.T @ (np.array([x, y, z], float) - (np.array([cx, cy, 0.0]) - view * 300))
    W, H = res
    sx, sy = (scale, scale * H / W) if W >= H else (scale * W / H, scale)    # ortho_scale spans the longer side
    return q[0] / sx + 0.5, 0.5 - q[1] / sy
