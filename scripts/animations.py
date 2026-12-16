"""Animations made in Blender, to turn into moving figures with
show_config.animated_formation when the user has no animation of their own.
Runs inside Blender.

    import animations as an
    src = an.flag(["#0057B7", "#FFD700"], stripes="horizontal")
    f, info = sc.animated_formation(cfg, "Flag", src["object"], frames=src["frames"])

Each one builds an animated object in a scene of its own ("Source" by default;
the window stays on the current scene), facing -Y like Blender's front view,
with a material per color so animated_formation lights the drones the same
way. Sizes are a few metres: animated_formation scales them to the sky. The
motion is cyclic and starts already moving smoothly, with no hard start.

  flag()       a flag waving from its pole, stripes in any colors
  heartbeat()  a heart that beats ("lub-dub")
  bird()       a bird seen from the front, flapping
  wave()       a ribbon with a wave running along it
  remove()     delete what one of these made (object, mesh, materials, scene if emptied)

Each returns {"object", "frames", "scene", "made"}: pass "object" and "frames"
to animated_formation; "made" lists what to remove() later.

Presets put motion and changing colors on a model you have (one object, a
list or a collection, e.g. a car built from parts), so it becomes a moving
2.5D figure. Combine as many as you like; each is cyclic, smooth, and
starts at rest. Motion goes on a rig (an empty at the model's base that the
parts are parented to), so the model moves as one:

  turn()        turns about the vertical, side to side (shows the depth)
  sway()        rocks from side to side in the spectators' view, about its base
  bob()         floats up and down
  breathe()     grows and shrinks a little
  spin_parts()  turns parts about their own centre, round and round (wheels)
  ripple()      a wave running through the surface (needs a dense mesh)
  color_sweep() bands of colors sliding across it
  color_pulse() all of it fading between colors
  shine()       a band of light passing over its own colors (a glint)
  clip()        the frames to pass to animated_formation for a design

Each returns {"seconds", "made"}; the rig is made once and reused.

Pace: the sky version is ~25 times the size of a model a few metres long,
so every motion runs 25 times faster there, and drones move at most ~2 m/s
up or down and ~10 m/s sideways. The motion defaults are paced for that
(a wheel turns once in 40 s); animated_formation slows anything faster
(info["speed"] below 1). For a figure much bigger than 25 times its model,
lengthen `seconds` or lower the amount. Colors have no such limit.
"""

import math

import bpy
import numpy as np

import formation_points as fp

PI = math.pi


# ------------------------------------------------------------------------ helpers


def _linear(hex_or_rgb):
    """'#RRGGBB' (sRGB, as people write it) or an (r, g, b) in 0..1 linear, to RGBA linear."""
    if isinstance(hex_or_rgb, str):
        h = hex_or_rgb.lstrip("#")
        c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    else:
        c = list(hex_or_rgb)[:3]
    return (c[0], c[1], c[2], 1.0)


def _scene(name):
    scene = bpy.data.scenes.get(name)
    if scene is None:
        scene = bpy.data.scenes.new(name)
    scene.render.fps = 25
    scene.render.fps_base = 1.0
    return scene


def _material(name, color):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = _linear(color)
    try:
        mat.use_nodes = True
    except AttributeError:
        pass
    if mat.node_tree:
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is not None:
            bsdf.inputs["Base Color"].default_value = _linear(color)
    return mat


def _object(scene, name, verts, faces=(), materials=(), face_materials=None):
    """A mesh object in `scene`. face_materials gives each face's material
    index; a point cloud without faces takes its first material."""
    me = bpy.data.meshes.new(name)
    verts = [tuple(map(float, v)) for v in verts]
    me.from_pydata(verts, [], [tuple(f) for f in faces])
    me.update()
    for m in materials:
        me.materials.append(m)
    if face_materials is not None:
        me.polygons.foreach_set("material_index", [int(i) for i in face_materials])
    obj = bpy.data.objects.new(name, me)
    scene.collection.objects.link(obj)
    return obj


def _fill(paths, step):
    """Points on a square grid `step` apart inside closed outlines (even-odd),
    plus points every `step` along the outlines, so edges stay sharp."""
    loops = [list(p) for p in paths if len(p) > 2]
    E = []
    for p in loops:
        q = p if math.dist(p[0], p[-1]) < 1e-9 else p + [p[0]]
        E += [(a[0], a[1], b[0], b[1]) for a, b in zip(q, q[1:])]
    E = np.array(E, dtype=float)
    x1, y1, x2, y2 = E.T
    us = np.arange(min(x1.min(), x2.min()), max(x1.max(), x2.max()), step)
    vs = np.arange(min(y1.min(), y2.min()), max(y1.max(), y2.max()), step)
    U, V = np.meshgrid(us, vs)
    P = np.stack([U.ravel(), V.ravel()], axis=1)
    x, y = P[:, :1], P[:, 1:]
    cross = (y1 > y) != (y2 > y)
    with np.errstate(divide="ignore", invalid="ignore"):
        xi = (x2 - x1) * (y - y1) / (y2 - y1) + x1
    inside = (np.sum(cross & (x < xi), axis=1) % 2) == 1
    pts = [tuple(p) for p in P[inside]]
    for p in loops:
        q = p if math.dist(p[0], p[-1]) < 1e-9 else p + [p[0]]
        for a, b in zip(q, q[1:]):
            k = max(1, int(math.dist(a, b) / step))
            pts += [(a[0] + (b[0] - a[0]) * i / k, a[1] + (b[1] - a[1]) * i / k) for i in range(k)]
    return pts


def _sine_nodes(obj, name, axis, amplitude, wavelength, period, x0=None, width=None):
    """A Geometry Nodes modifier moving every vertex along `axis` ("Y" or "Z")
    by amplitude x sin(2 pi (x / wavelength - t / period)): a wave running
    along +X, one wavelength every `period` seconds. With x0 and width the
    amplitude grows from 0 at x = x0 to full at x0 + width (a flag's pole).
    Smooth in space and time, cyclic, already running at the first frame.
    Returns the node group."""
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gin, gout = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    setpos = N.new("GeometryNodeSetPosition")
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(N.new("GeometryNodeInputPosition").outputs[0], sep.inputs[0])
    time = N.new("GeometryNodeInputSceneTime")

    def op(kind, a, b=None):
        m = N.new("ShaderNodeMath")
        m.operation = kind
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = float(v)
            else:
                L.new(v, m.inputs[i])
        return m.outputs[0]

    x = sep.outputs["X"]
    phase = op("SUBTRACT", op("DIVIDE", x, wavelength), op("DIVIDE", time.outputs["Seconds"], period))
    disp = op("MULTIPLY", op("SINE", op("MULTIPLY", phase, 2 * PI)), amplitude)
    if x0 is not None:
        grow = op("POWER", op("MAXIMUM", op("DIVIDE", op("SUBTRACT", x, x0), width), 0.0), 1.2)
        disp = op("MULTIPLY", disp, grow)
    comb = N.new("ShaderNodeCombineXYZ")
    L.new(disp, comb.inputs[axis])
    L.new(gin.outputs[0], setpos.inputs["Geometry"])
    L.new(comb.outputs[0], setpos.inputs["Offset"])
    L.new(setpos.outputs[0], gout.inputs[0])
    obj.modifiers.new(name, "NODES").node_group = ng
    return ng


def _cyclic(obj):
    """Make every keyframed channel of an object repeat."""
    ad = obj.animation_data
    if not ad or not ad.action:
        return
    from show_config import _fcurves
    for fc in _fcurves(ad.action):
        fc.modifiers.new("CYCLES")


def _result(obj, scene, seconds, made):
    return {"object": obj, "frames": (1, 1 + int(round(seconds * scene.render.fps))),
            "scene": scene.name, "made": made}


# --------------------------------------------------------------------- animations


def flag(colors=("#FF0000", "#FFFFFF"), stripes="vertical", aspect=1.6, waves=1.5, amplitude=0.12,
         seconds=4.0, scene="Source", name="Flag"):
    """A flag waving from its pole (the left edge, as the spectators see it):
    the cloth ripples more the further it is from the pole.

    colors: stripes from left to right (vertical) or top to bottom (horizontal),
        as '#RRGGBB'; one color makes a plain flag.
    aspect: width / height. waves: ripples across the flag at once.
    amplitude: ripple height as a share of the flag's height.
    seconds: length of the clip; it waves once a second."""
    sc_ = _scene(scene)
    h, w = 1.0, float(aspect)
    nx, nz = 48, max(8, int(48 / aspect))
    xs, zs = np.linspace(0, w, nx), np.linspace(0, h, nz)
    verts = [(x - w / 2, 0.0, z) for z in zs for x in xs]
    faces, mats = [], []
    for j in range(nz - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
            cx, cz = (xs[i] + xs[i + 1]) / 2 / w, (zs[j] + zs[j + 1]) / 2 / h
            k = int((cx if stripes == "vertical" else 1 - cz) * len(colors))
            mats.append(min(k, len(colors) - 1))
    materials = [_material(f"{name} {c}", c) for c in colors]
    obj = _object(sc_, name, verts, faces, materials, mats)
    obj.location = (0, 0, 1)
    ng = _sine_nodes(obj, f"{name} ripple", "Y", amplitude * h, w / max(waves, 0.1), 1.0, x0=-w / 2, width=w)
    return _result(obj, sc_, seconds, [obj, ng] + materials)


def heartbeat(color="#FF0000", beats_per_minute=60, seconds=4.0, swell=0.15, scene="Source", name="Heart"):
    """A heart that beats: a quick swell and a smaller second one ("lub-dub"),
    then rest. swell: how much bigger it gets on the first beat (0.15 = 15%)."""
    sc_ = _scene(scene)
    pts = _fill(fp.heart(), step=0.4)
    P = np.array(pts) / 32.0 * 2.0                       # about 2 m wide
    verts = [(u, 0.0, v) for u, v in P]
    mat = _material(f"{name} {color}", color)
    obj = _object(sc_, name, verts, materials=[mat])
    obj.location = (0, 0, 1.2)
    fps = sc_.render.fps
    period = 60.0 / beats_per_minute
    keys = [(0.0, 1.0), (0.12, 1.0 + swell), (0.27, 1.0), (0.38, 1.0 + swell * 0.6), (0.55, 1.0), (1.0, 1.0)]
    for t, s in keys:
        obj.scale = (s, s, s)
        obj.keyframe_insert("scale", frame=1 + t * period * fps)
    _cyclic(obj)
    return _result(obj, sc_, seconds, [obj, mat])


def bird(color="#FFFFFF", flaps_per_second=0.75, angle=20.0, seconds=None, scene="Source", name="Bird"):
    """A bird seen from the front: a body with two wings that flap up and down
    about the shoulders. angle: how far the wings swing either way (degrees).
    seconds: default two flaps. Wingtips sweep far on a big figure, so a bird
    100 m wide flaps slowly, tens of seconds a flap: a small angle and few
    flaps keep it watchable."""
    sc_ = _scene(scene)
    if seconds is None:
        seconds = 2.0 / flaps_per_second
    mat = _material(f"{name} {color}", color)
    body = [(0.25 * math.cos(t), 0.35 * math.sin(t) - 0.05) for t in np.linspace(0, 2 * math.pi, 40)]
    head = [(0.14 * math.cos(t), 0.14 * math.sin(t) + 0.42) for t in np.linspace(0, 2 * math.pi, 30)]
    wing = [(0.15, 0.1), (0.9, 0.35), (1.7, 0.5), (2.2, 0.45), (1.6, 0.15), (0.9, -0.05), (0.15, -0.1), (0.15, 0.1)]
    made = [mat]
    root = bpy.data.objects.new(name, None)
    sc_.collection.objects.link(root)
    root.location = (0, 0, 1.5)
    made.append(root)
    body_pts = _fill([body + [body[0]], head + [head[0]]], step=0.06)
    b = _object(sc_, f"{name} body", [(u, 0.0, v) for u, v in body_pts], materials=[mat])
    b.parent = root
    made.append(b)
    period = 1.0 / flaps_per_second
    fps = sc_.render.fps
    for side in (1, -1):
        pts = _fill([[(side * u, v) for u, v in wing]], step=0.06)
        # wing points relative to its shoulder, so it turns about it
        sh = (side * 0.15, 0.0)
        wobj = _object(sc_, f"{name} wing {'R' if side > 0 else 'L'}",
                       [(u - sh[0], 0.0, v - sh[1]) for u, v in pts], materials=[mat])
        wobj.parent = root
        wobj.location = (sh[0], 0.0, sh[1])
        wobj.rotation_mode = "XYZ"
        for t, a in ((0.0, angle), (0.5, -angle), (1.0, angle)):
            # turning about Y in the plane the spectators see: up is -Y rotation on the right wing
            wobj.rotation_euler = (0.0, -side * math.radians(a), 0.0)
            wobj.keyframe_insert("rotation_euler", frame=1 + t * period * fps)
        _cyclic(wobj)
        made.append(wobj)
    coll = bpy.data.collections.new(name)
    sc_.collection.children.link(coll)
    for o in made[2:]:
        coll.objects.link(o)
    made.append(coll)
    return {"object": [o for o in made if isinstance(o, bpy.types.Object) and o.type == "MESH"],
            "frames": (1, 1 + int(round(seconds * fps))), "scene": sc_.name, "made": made}


def wave(colors=("#00FFFF",), length=6.0, height=0.6, waves=1.5, seconds=4.0, scene="Source", name="Wave"):
    """A ribbon standing up, facing the spectators, with a wave running along
    it from left to right, like a stadium wave. colors: bands along it."""
    sc_ = _scene(scene)
    nx, nz = 80, 6
    xs, zs = np.linspace(0, length, nx), np.linspace(0, 0.15 * length / waves, nz)
    verts = [(x - length / 2, 0.0, z) for z in zs for x in xs]
    faces, mats = [], []
    for j in range(nz - 1):
        for i in range(nx - 1):
            a = j * nx + i
            faces.append((a, a + 1, a + nx + 1, a + nx))
            mats.append(min(int((xs[i] + xs[i + 1]) / 2 / length * len(colors)), len(colors) - 1))
    materials = [_material(f"{name} {c}", c) for c in colors]
    obj = _object(sc_, name, verts, faces, materials, mats)
    obj.location = (0, 0, 1)
    ng = _sine_nodes(obj, f"{name} wave", "Z", height / 2, length / max(waves, 0.1), 1.0)
    return _result(obj, sc_, seconds, [obj, ng] + materials)


# ------------------------------------------------------------------ motion presets


def _objects(model):
    if isinstance(model, bpy.types.Collection):
        return sorted(model.all_objects, key=lambda o: o.name)
    if isinstance(model, (list, tuple)):
        return list(model)
    return [model]


def _fps(obj):
    scene = next((s for s in bpy.data.scenes if obj.name in s.objects), bpy.context.scene)
    return scene.render.fps / scene.render.fps_base, scene


def rig(model):
    """The empty that moves a model as one: at the middle of its base, the
    model's top-level objects parented to it (keeping where they are). Made
    once; later calls return the same one. Returns (rig, made)."""
    objs = _objects(model)
    for o in objs:
        if o.parent is not None and o.parent.get("skybrush_rig"):
            return o.parent, []
    fps, scene = _fps(objs[0])
    from mathutils import Vector
    pts = [o.matrix_world @ Vector(c) for o in objs if o.type == "MESH" for c in o.bound_box] or \
          [o.matrix_world.translation for o in objs]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    r = bpy.data.objects.new("Rig", None)
    r["skybrush_rig"] = True
    r.location = ((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z)
    r.empty_display_size = max((hi - lo).length / 4, 0.1)
    for c in {c for o in objs for c in o.users_collection}:
        c.objects.link(r)
        break
    bpy.context.view_layer.update()
    for o in objs:
        if o.parent is None or o.parent not in objs:
            mw = o.matrix_world.copy()
            o.parent = r
            o.matrix_parent_inverse = r.matrix_world.inverted()
            o.matrix_world = mw
    return r, [r]


def _wave_keys(obj, path, index, rest, amplitude, seconds):
    """Keyframes making obj.path[index] swing as rest + amplitude x sin, one
    swing every `seconds`, repeating: extremes keyed with sine easing so it
    moves like a pendulum. It starts at an extreme, at rest, as drones do."""
    fps, _scene = _fps(obj)
    T = seconds * fps
    for k, sign in ((0, -1), (0.5, 1), (1, -1)):
        getattr(obj, path)[index] = rest + sign * amplitude
        obj.keyframe_insert(path, index=index, frame=1 + k * T)
    _ease_and_cycle(obj, path, index)


def _ease_and_cycle(obj, path, index, linear=False, offset=False):
    from show_config import _fcurves
    for fc in _fcurves(obj.animation_data.action):
        if fc.data_path == path and fc.array_index == index:
            for kp in fc.keyframe_points:
                kp.interpolation = "LINEAR" if linear else "SINE"
                kp.easing = "EASE_IN_OUT"
            if not any(m.type == "CYCLES" for m in fc.modifiers):
                m = fc.modifiers.new("CYCLES")
                if offset:
                    m.mode_before = m.mode_after = "REPEAT_OFFSET"


def turn(model, degrees=10.0, seconds=12.0):
    """Turn the model about the vertical, degrees each way from facing front.
    Shows its depth: the spectators see the front from changing angles. Keep
    it under ~30 degrees so the front stays the front."""
    r, made = rig(model)
    _wave_keys(r, "rotation_euler", 2, r.rotation_euler[2], math.radians(degrees), seconds)
    return {"seconds": seconds, "made": made}


def sway(model, degrees=4.0, seconds=14.0, facing="-Y"):
    """Rock the model from side to side as the spectators see it, about the
    middle of its base (a boat, a bell, a character keeping time)."""
    r, made = rig(model)
    axis = 1 if facing in ("-Y", "+Y") else 0      # in the plane the spectators see
    _wave_keys(r, "rotation_euler", axis, r.rotation_euler[axis], math.radians(degrees), seconds)
    return {"seconds": seconds, "made": made}


def bob(model, height=None, seconds=8.0):
    """Float up and down by `height` (default 5% of the model's height) each way."""
    r, made = rig(model)
    if height is None:
        from mathutils import Vector
        objs = _objects(model)
        zs = [(o.matrix_world @ Vector(c)).z for o in objs if o.type == "MESH" for c in o.bound_box] or [0.0, 1.0]
        height = 0.05 * (max(zs) - min(zs))
    _wave_keys(r, "location", 2, r.location[2], height, seconds)
    return {"seconds": seconds, "made": made}


def breathe(model, amount=0.05, seconds=10.0):
    """Grow and shrink by `amount` (a share of its size) each way, from its base."""
    r, made = rig(model)
    for i in range(3):
        _wave_keys(r, "scale", i, r.scale[i], amount * r.scale[i], seconds)
    return {"seconds": seconds, "made": made}


_FIRST_AXIS = {"X": "XYZ", "Y": "YXZ", "Z": "ZYX"}    # Euler orders that turn about the local axis first


def spin_parts(parts, axis="Z", turns_per_second=0.025):
    """Turn each part round and round about its own origin and its own local
    `axis` (a wheel made from a cylinder turns about its local Z). Drones on
    a spinning wheel run round it, which reads as motion even though the
    wheel's outline stays. Keep it slow: the drones on the rim move fastest."""
    seconds = 1.0 / turns_per_second
    for o in _objects(parts):
        fps, _scene = _fps(o)
        o.rotation_mode = _FIRST_AXIS[axis]
        i = "XYZ".index(axis)
        rest = o.rotation_euler[i]
        o.rotation_euler[i] = rest
        o.keyframe_insert("rotation_euler", index=i, frame=1)
        o.rotation_euler[i] = rest + 2 * PI
        o.keyframe_insert("rotation_euler", index=i, frame=1 + seconds * fps)
        _ease_and_cycle(o, "rotation_euler", i, linear=True, offset=True)
    return {"seconds": seconds, "made": []}


def ripple(obj, amplitude=0.05, wavelength=1.0, seconds=3.0, axis="Y"):
    """A wave running along the object's local X, moving its surface along
    `axis` (toward the spectators for "Y" on a model facing -Y). Needs a
    dense mesh (subdivide it): the surface moves only where it has vertices."""
    ng = _sine_nodes(obj, "Ripple", axis, amplitude, wavelength, seconds)
    return {"seconds": seconds, "made": [ng]}


# ------------------------------------------------------------------- color presets


def _color_nodes(obj, name):
    """A Geometry Nodes modifier on obj that writes a color attribute per face
    corner (which the drones read). Returns (nodes, links, input, store, helpers)."""
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    N, L = ng.nodes, ng.links
    gin, gout = N.new("NodeGroupInput"), N.new("NodeGroupOutput")
    store = N.new("GeometryNodeStoreNamedAttribute")
    store.data_type = "FLOAT_COLOR"
    store.domain = "CORNER"
    store.inputs["Name"].default_value = "show_color"
    L.new(gin.outputs[0], store.inputs["Geometry"])
    L.new(store.outputs[0], gout.inputs[0])

    def op(kind, a, b=None):
        m = N.new("ShaderNodeMath")
        m.operation = kind
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                m.inputs[i].default_value = float(v)
            else:
                L.new(v, m.inputs[i])
        return m.outputs[0]

    obj.modifiers.new(name, "NODES").node_group = ng
    return ng, N, L, gin, store, op


def _along(N, L, gin, op, axis):
    """0..1 across the object's own bounding box along a local axis."""
    sep = N.new("ShaderNodeSeparateXYZ")
    L.new(N.new("GeometryNodeInputPosition").outputs[0], sep.inputs[0])
    stat = N.new("GeometryNodeAttributeStatistic")
    stat.data_type = "FLOAT"
    L.new(gin.outputs[0], stat.inputs["Geometry"])
    L.new(sep.outputs[axis], stat.inputs["Attribute"])
    span = op("MAXIMUM", op("SUBTRACT", stat.outputs["Max"], stat.outputs["Min"]), 1e-6)
    return op("DIVIDE", op("SUBTRACT", sep.outputs[axis], stat.outputs["Min"]), span)


def _ramp(N, L, value, colors, cyclic=False):
    node = N.new("ShaderNodeValToRGB")
    cols = [_linear(c) for c in colors] + ([_linear(colors[0])] if cyclic else [])
    els = node.color_ramp.elements
    els[0].position, els[0].color = 0.0, cols[0]
    els[1].position, els[1].color = 1.0, cols[-1]
    for i, c in enumerate(cols[1:-1], start=1):
        els.new(i / (len(cols) - 1)).color = c
    L.new(value, node.inputs["Fac"])
    return node.outputs["Color"]


def _base_colors(obj, N, L, op):
    """The object's own colors per face, from its materials' Base Color (or
    viewport color), as a color field."""
    color = None
    for i, slot in enumerate(obj.material_slots):
        mat = slot.material
        rgb = fp._material_color(mat, None, {}) or (1.0, 1.0, 1.0)
        sel = N.new("GeometryNodeMaterialSelection")
        sel.inputs["Material"].default_value = mat
        mix = N.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.inputs[6].default_value = (0.0, 0.0, 0.0, 1.0)
        if color is not None:
            L.new(color, mix.inputs[6])
        mix.inputs[7].default_value = tuple(rgb) + (1.0,)
        L.new(sel.outputs[0], mix.inputs[0])
        color = mix.outputs[2]
    if color is None:
        rgb = tuple(obj.color[:3])
        c = N.new("FunctionNodeInputColor")
        c.value = rgb + (1.0,)
        color = c.outputs[0]
    return color


def color_sweep(model, colors=("#FF0000", "#FFC000", "#00A0FF"), axis="X", seconds=4.0, bands=1.0):
    """Bands of colors sliding across the model along its local `axis`, one
    full round of the colors every `seconds`. Replaces the model's own colors."""
    made = []
    for o in _objects(model):
        if o.type != "MESH":
            continue
        ng, N, L, gin, store, op = _color_nodes(o, "Color sweep")
        t = N.new("GeometryNodeInputSceneTime").outputs["Seconds"]
        u = op("FRACT", op("SUBTRACT", op("MULTIPLY", _along(N, L, gin, op, axis), bands), op("DIVIDE", t, seconds)))
        L.new(_ramp(N, L, u, list(colors), cyclic=True), store.inputs["Value"])
        made.append(ng)
    return {"seconds": seconds, "made": made}


def color_pulse(model, colors=("#FF0000", "#FFFFFF"), seconds=2.0):
    """All of the model fading through the colors and back, one round every
    `seconds`. Replaces the model's own colors."""
    made = []
    for o in _objects(model):
        if o.type != "MESH":
            continue
        ng, N, L, gin, store, op = _color_nodes(o, "Color pulse")
        t = N.new("GeometryNodeInputSceneTime").outputs["Seconds"]
        u = op("MULTIPLY", op("ADD", op("SINE", op("MULTIPLY", op("DIVIDE", t, seconds), 2 * PI)), 1.0), 0.5)
        L.new(_ramp(N, L, u, list(colors)), store.inputs["Value"])
        made.append(ng)
    return {"seconds": seconds, "made": made}


def shine(model, color="#FFFFFF", axis="X", seconds=4.0, width=0.15, pause=0.5):
    """A band of light passing over the model's own colors along its local
    `axis`, once every `seconds` (a glint running along a car). `width` is
    the band's share of the model; `pause` the share of the time it is gone."""
    made = []
    for o in _objects(model):
        if o.type != "MESH":
            continue
        ng, N, L, gin, store, op = _color_nodes(o, "Shine")
        t = N.new("GeometryNodeInputSceneTime").outputs["Seconds"]
        # the band's centre runs from -width to 1 + width over (1 - pause) of the cycle
        phase = op("DIVIDE", op("FRACT", op("DIVIDE", t, seconds)), max(1.0 - pause, 1e-3))
        centre = op("SUBTRACT", op("MULTIPLY", phase, 1.0 + 2 * width), width)
        dist = op("ABSOLUTE", op("SUBTRACT", _along(N, L, gin, op, axis), centre))
        k = op("MAXIMUM", op("SUBTRACT", 1.0, op("DIVIDE", dist, width)), 0.0)
        k = op("MULTIPLY", k, k)                      # soft edges
        mix = N.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        L.new(k, mix.inputs[0])
        L.new(_base_colors(o, N, L, op), mix.inputs[6])
        mix.inputs[7].default_value = _linear(color)
        L.new(mix.outputs[2], store.inputs["Value"])
        made.append(ng)
    return {"seconds": seconds, "made": made}


def clip(model, seconds):
    """The frames of a design `seconds` long, for animated_formation(frames=):
    pick seconds as a whole number of each preset's cycle (turn 8 s, wheels
    1 s a turn and a 4 s shine all fit in 8 s), so the clip ends where it began."""
    fps, _scene = _fps(_objects(model)[0])
    return (1, 1 + int(round(seconds * fps)))


def remove(made):
    """Delete what one of the functions above made (its "made" list), and its
    scene if nothing else is left in it."""
    scenes = set()
    for d in made:
        if isinstance(d, bpy.types.Object):
            scenes.update(s for s in bpy.data.scenes if d.name in s.objects)
            data = d.data
            bpy.data.objects.remove(d, do_unlink=True)
            if isinstance(data, bpy.types.Mesh) and data.users == 0:
                bpy.data.meshes.remove(data)
    for d in made:
        if isinstance(d, bpy.types.Material) and d.name in bpy.data.materials and d.users == 0:
            bpy.data.materials.remove(d)
        elif isinstance(d, bpy.types.Collection) and d.name in bpy.data.collections:
            bpy.data.collections.remove(d)
        elif isinstance(d, bpy.types.NodeTree) and d.name in bpy.data.node_groups and d.users == 0:
            bpy.data.node_groups.remove(d)
    for s in scenes:
        if not s.objects and len(bpy.data.scenes) > 1:
            win = bpy.context.window
            if win and win.scene == s:
                continue
            bpy.data.scenes.remove(s)
