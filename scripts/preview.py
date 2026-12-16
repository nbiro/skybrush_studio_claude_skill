"""Pictures and videos of a built show as the spectators will see it: lit
drones glowing against a night sky, from the middle of the front row at eye
height. For judging a show without Blender's viewport, and for showing it to
people. Runs inside Blender (also in the background, without a window).

    import preview as pv
    pv.still(cfg, frame, r"<folder>/heart.png")            # one moment
    r = pv.sheet(cfg, r"<folder>/show.png")                # every hold and flight on one sheet
    pv.video(cfg, r"<folder>/show.mp4", audio=r"<folder>/music.mp3")

The camera stays where the spectators are and takes in every figure of the
show, the way a phone on a tripod in the front row would. Dark drones are
invisible, as they are at night.

  still()   one frame to a PNG
  sheet()   key moments of the whole show on one PNG, in show order
  video()   the show (or part of it) to an MP4, with the music if given
  moments() the frames sheet() shows, and what happens at each
"""

import math
import os
import tempfile

import bpy
import numpy as np


def _spec(cfg):
    s = {"distance": None, "eye_height": 1.7}
    s.update(cfg.get("spectators") or {})
    return s


def _cloud(cfg):
    pts = []
    for f in cfg["formations"]:
        if f.get("track"):
            tr = f["track"]
            pts += [p for fr in tr[:: max(1, len(tr) // 30)] for p in fr]
        else:
            pts += f["points"]
    return np.asarray(pts, dtype=float) if pts else np.zeros((1, 3))


def camera(cfg, width=1280, height=720):
    """The spectators' camera: eye point, its right / up / forward axes, and
    the focal length in pixels that takes in every figure, and the ground
    beneath them (takeoff and landing), with a margin."""
    toward = {"+X": (1.0, 0.0), "-X": (-1.0, 0.0), "+Y": (0.0, 1.0), "-Y": (0.0, -1.0)}.get(cfg["audience"])
    P = _cloud(cfg)
    lo, hi = P.min(axis=0), P.max(axis=0)
    if toward is not None:                                   # the ground under the figures is in the picture
        P = np.vstack([P, [[(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, 0.0]]])
        lo = P.min(axis=0)
    centre = (lo + hi) / 2
    size = float(max(np.ptp(P[:, 0]), np.ptp(P[:, 1]), np.ptp(P[:, 2]), 10.0))
    s = _spec(cfg)
    if toward is None:                                       # seen from above
        eye = np.array([centre[0], centre[1], hi[2] + 1.6 * size])
        fwd = np.array([0.0, 0.0, -1.0])
        up = np.array([0.0, 1.0, 0.0])
    else:
        t = np.array([toward[0], toward[1], 0.0])
        dist = float(s["distance"]) if s["distance"] is not None else 1.6 * size + float(centre @ t)
        eye = t * dist + np.array([0.0, 0.0, float(s["eye_height"])])
        look = np.array([centre[0], centre[1], centre[2]])
        fwd = look - eye
        fwd /= np.linalg.norm(fwd)
        up = np.array([0.0, 0.0, 1.0])
    right = np.cross(fwd, up)
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    d = P - eye
    z = d @ fwd
    z = np.where(z < 1.0, 1.0, z)
    x, y = np.abs(d @ right / z), np.abs(d @ up / z)
    f = min(0.45 * width / max(float(x.max()), 1e-3), 0.42 * height / max(float(y.max()), 1e-3))
    return {"eye": eye, "right": right, "up": up, "forward": fwd, "focal": f, "width": width, "height": height}


def _kernel(scale):
    r = int(math.ceil(9 * scale))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    d2 = (xx * xx + yy * yy).astype(float)
    k = (np.exp(-d2 / (2 * (0.9 * scale) ** 2)) + 0.22 * np.exp(-d2 / (2 * (2.6 * scale) ** 2))
         + 0.05 * np.exp(-d2 / (2 * (7.0 * scale) ** 2)))
    return k, r


def _background(cam):
    W, H = cam["width"], cam["height"]
    # where the horizon is: a direction straight ahead, level
    fwd = cam["forward"]
    level = np.array([fwd[0], fwd[1], 0.0])
    if np.linalg.norm(level) < 1e-6:
        horizon = H * 2.0                                  # looking straight down: no horizon
    else:
        level /= np.linalg.norm(level)
        z = level @ fwd
        horizon = H / 2 - cam["focal"] * (level @ cam["up"]) / max(z, 1e-6)
    rows = np.arange(H)[:, None]
    sky_top, sky_low = np.array([0.0015, 0.002, 0.006]), np.array([0.012, 0.018, 0.045])
    f = np.clip(rows / max(horizon, 1.0), 0, 1)[..., None]
    img = sky_top * (1 - f) + sky_low * f
    img = np.broadcast_to(img, (H, W, 3)).copy()
    img[int(max(0, min(H, horizon))):] = np.array([0.003, 0.003, 0.004])
    return img


def render(cam, positions, colors, kernel=None):
    """Linear-light picture (H x W x 3) of drones at positions (N x 3) with
    linear colors (N x 3)."""
    W, H = cam["width"], cam["height"]
    img = _background(cam)
    k, r = kernel or _kernel(H / 720.0)
    d = np.asarray(positions, dtype=float) - cam["eye"]
    z = d @ cam["forward"]
    xs = W / 2 + cam["focal"] * (d @ cam["right"]) / np.maximum(z, 1e-3)
    ys = H / 2 - cam["focal"] * (d @ cam["up"]) / np.maximum(z, 1e-3)
    cols = np.asarray(colors, dtype=float)[:, :3] * 1.6
    for x, y, zz, c in zip(xs, ys, z, cols):
        if zz <= 1.0 or c.max() < 1e-4:
            continue
        ix, iy = int(round(x)), int(round(y))
        x0, x1, y0, y1 = ix - r, ix + r + 1, iy - r, iy + r + 1
        if x1 <= 0 or y1 <= 0 or x0 >= W or y0 >= H:
            continue
        kx0, ky0 = max(0, -x0), max(0, -y0)
        kx1, ky1 = k.shape[1] - max(0, x1 - W), k.shape[0] - max(0, y1 - H)
        img[max(0, y0):min(H, y1), max(0, x0):min(W, x1)] += k[ky0:ky1, kx0:kx1, None] * c
    return img


def _to_srgb(img):
    x = 1.0 - np.exp(-1.25 * np.clip(img, 0, None))          # soft shoulder: bright cores stay white, not clipped
    return np.where(x <= 0.0031308, 12.92 * x, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def _save_png(rgb, path):
    H, W = rgb.shape[:2]
    rgba = np.ones((H, W, 4), dtype=np.float32)
    rgba[..., :3] = np.clip(rgb, 0, 1)[::-1]                 # Blender images start at the bottom row
    name = "_preview_png"
    old = bpy.data.images.get(name)
    if old is not None:
        bpy.data.images.remove(old)
    image = bpy.data.images.new(name, W, H, alpha=False)
    image.colorspace_settings.name = "sRGB"
    image.pixels.foreach_set(rgba.ravel())
    image.filepath_raw = path
    image.file_format = "PNG"
    image.save()
    bpy.data.images.remove(image)
    return path


def _drones():
    import show_tools as st
    return st.drones()


def _state(frame, drones):
    scene = bpy.context.scene
    scene.frame_set(int(frame))
    pos = np.array([d.matrix_world.translation[:] for d in drones], dtype=float)
    col = np.array([d.color[:3] for d in drones], dtype=float)
    return pos, col


def still(cfg, frame, path, width=1280, height=720):
    """One moment of the show, from the spectators, to a PNG. Returns the path."""
    cam = camera(cfg, width, height)
    scene = bpy.context.scene
    now = scene.frame_current
    pos, col = _state(frame, _drones())
    scene.frame_set(now)
    return _save_png(_to_srgb(render(cam, pos, col)), path)


def moments(cfg=None):
    """Frames worth looking at, in show order: the middle of every hold and of
    every flight (the climb is "Takeoff", the flight home "Return to home",
    the descent "Landing"): [[frame, what], ...]."""
    scene = bpy.context.scene
    entries = list(scene.skybrush.storyboard.entries)
    own = ("Takeoff", "Return to home", "Landing")
    out = []
    for a, b in zip(entries, entries[1:] + [None]):
        if a.duration > 1 and a.name not in own:
            out.append([a.frame_start + a.duration // 2, a.name])
        if b is not None and b.frame_start > a.frame_end + 1:
            out.append([(a.frame_end + b.frame_start) // 2, b.name if b.name in own else f"{a.name} -> {b.name}"])
    return out


def sheet(cfg, path, frames=None, columns=3, width=1920):
    """Key moments of the show side by side, in show order, on one PNG: the
    middle of every hold and flight (moments()), or the given frames (or
    [frame, what] pairs). Returns [[cell, frame, what], ...], cells counted
    left to right, top to bottom from 1."""
    marks = moments(cfg) if frames is None else [m if isinstance(m, (list, tuple)) else [m, ""] for m in frames]
    columns = max(1, min(columns, len(marks)))
    cw = width // columns
    ch = int(cw * 9 / 16)
    rows = int(math.ceil(len(marks) / columns))
    cam = camera(cfg, cw, ch)
    kernel = _kernel(ch / 720.0 * 1.4)
    drones = _drones()
    scene = bpy.context.scene
    now = scene.frame_current
    big = np.zeros((rows * ch + (rows - 1) * 4, columns * cw + (columns - 1) * 4, 3))
    big[:] = 0.35
    for i, (frame, _what) in enumerate(marks):
        pos, col = _state(frame, drones)
        r, c = divmod(i, columns)
        big[r * (ch + 4):r * (ch + 4) + ch, c * (cw + 4):c * (cw + 4) + cw] = _to_srgb(render(cam, pos, col, kernel))
    scene.frame_set(now)
    _save_png(big, path)
    return [[i + 1, int(f), w] for i, (f, w) in enumerate(marks)]


def video(cfg, path, fps=None, every=1, width=1280, height=720, start=None, end=None, audio=None):
    """The show, or frames start..end of it, as an MP4 seen from the spectators.
    every=2 draws every other frame (half the work, smooth enough to judge).
    audio: a sound file to put under it, starting with the show (frame 0).
    Takes a while: about a minute for every 1000 frames drawn. Returns the path."""
    scene = bpy.context.scene
    fps = fps or scene.render.fps
    sb = scene.skybrush.storyboard
    first = int(start if start is not None else min(e.frame_start for e in sb.entries))
    last = int(end if end is not None else sb.frame_end)
    cam = camera(cfg, width, height)
    kernel = _kernel(height / 720.0)
    drones = _drones()
    now = scene.frame_current
    folder = tempfile.mkdtemp(prefix="show_preview_")
    names = []
    checking = scene.skybrush.safety_check.enabled     # Skybrush's live check only slows every frame here
    try:
        scene.skybrush.safety_check.enabled = False
        for i, frame in enumerate(range(first, last + 1, max(1, int(every)))):
            pos, col = _state(frame, drones)
            name = f"f{i:06d}.png"
            _save_png(_to_srgb(render(cam, pos, col, kernel)), os.path.join(folder, name))
            names.append(name)
        scene.frame_set(now)
        _encode(folder, names, path, fps / max(1, int(every)), width, height, audio,
                first / fps if audio else 0.0)
    finally:
        scene.skybrush.safety_check.enabled = checking
        for nm in names:
            try:
                os.remove(os.path.join(folder, nm))
            except OSError:
                pass
        try:
            os.rmdir(folder)
        except OSError:
            pass
    return path


def _encode(folder, names, path, fps, width, height, audio, audio_offset_s):
    """Image sequence (and sound) to an H.264 MP4 through Blender's sequencer,
    in a scene of its own that is removed afterwards."""
    sc_ = bpy.data.scenes.new("_preview_video")
    try:
        r = sc_.render
        base = 1.0
        while abs(fps * base - round(fps * base)) > 1e-6 and base < 1000:
            base *= 2
        r.fps, r.fps_base = int(round(fps * base)), base
        r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
        se = sc_.sequence_editor_create()
        strips = getattr(se, "strips", None)
        if strips is None:
            strips = se.sequences
        s = strips.new_image("frames", os.path.join(folder, names[0]), 1, 1)
        for nm in names[1:]:
            s.elements.append(nm)
        sc_.frame_start, sc_.frame_end = 1, len(names)
        if audio:
            snd = strips.new_sound("music", audio, 2, 1)
            if audio_offset_s:
                snd.frame_offset_start = int(round(audio_offset_s * fps))
        im = r.image_settings
        if hasattr(im, "media_type"):
            im.media_type = "VIDEO"
        im.file_format = "FFMPEG"
        r.ffmpeg.format = "MPEG4"
        r.ffmpeg.codec = "H264"
        r.ffmpeg.constant_rate_factor = "HIGH"
        r.ffmpeg.audio_codec = "AAC" if audio else "NONE"
        r.filepath = path
        r.use_file_extension = False
        bpy.ops.render.render(animation=True, scene=sc_.name)
    finally:
        bpy.data.scenes.remove(sc_)
