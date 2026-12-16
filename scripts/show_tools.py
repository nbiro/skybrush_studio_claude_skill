"""Small helpers for building a Skybrush Studio show from a script. Runs inside Blender.

    import sys
    sys.path.append(r"<this skill's folder>/scripts")
    import show_tools as st

Each one wraps a step that is easy to get subtly wrong when typed out again:
preflight()      what is in the file and what the server allows
server()         which Skybrush server the add-on talks to, and whether it is the
                 bundled local test server
drones()         the drone objects, in Skybrush's order
new_scene()      a fresh scene, made current, at 25 fps from frame 0
remove_show()    delete a show completely (deleting the scene is not enough)
set_limits()     safety limits, and the spacing and speed that follow from them
step()           run an operator and stop if it did not finish
remove_entries() take storyboard entries out again (redo return-to-home, clean up)
base_color()     one color for every drone from the start (normally black)
light_effect()   a light effect tied to a storyboard entry or transition
select_where()   select drones by where they are at the current frame
export_skyc()    export with the retry the community server needs
read_skyc()      what an exported .skyc contains (location, limits, duration)
colors_at()      which colors the drones show at a frame
drone_group()    a Skybrush drone group from drone objects
look_from()      point the 3D viewport at the show from the audience's side;
                 restore_view() puts it back
look_from_point() the view from a spectator's eye, in perspective
"""

import math
import os

import bpy
from mathutils import Quaternion, Vector

ADDON = "ui_skybrush_studio"
COMMUNITY_MAX_DRONES = 64
TEST_SERVER_TAG = "+local-test"         # version suffix of the bundled local test server (../local_server)
CONFIG_KEY = "skybrush_show_config"     # scene property holding the parameters a show was built from
RAMP_STOPS = 32                         # most color stops a Blender color ramp (a light effect) can hold


def drones():
    """The drone objects, in Skybrush's order."""
    scene = bpy.context.scene
    coll = scene.skybrush.settings.drone_collection or bpy.data.collections.get("Drones")
    return list(coll.objects) if coll else []


def preflight():
    """Facts to read before building anything."""
    scene = bpy.context.scene
    addon = bpy.context.preferences.addons.get(ADDON)
    if addon is None or not hasattr(scene, "skybrush"):
        return {"addon_enabled": False}
    sk, sc = scene.skybrush, scene.skybrush.safety_check
    srv = server()
    mode = srv["mode"]
    return {
        "addon_enabled": True,
        "server_mode": mode,
        "server": srv,
        "max_drones": COMMUNITY_MAX_DRONES if mode == "COMMUNITY" else None,   # None: the licence or the test server decides
        "online_access": bpy.app.online_access,
        "fps": scene.render.fps,
        "frame_start": scene.frame_start,
        "drones": len(drones()),
        "storyboard": [(e.name, e.frame_start, e.duration) for e in sk.storyboard.entries],
        "light_effects": len(sk.light_effects.entries),
        "scenes": [s.name for s in bpy.data.scenes],
        "file": bpy.data.filepath or None,
        "file_is_autosave_or_unsaved": (not bpy.data.filepath) or "autosave" in os.path.basename(bpy.data.filepath).lower()
                                       or "quit.blend" in bpy.data.filepath.lower(),
        "note": "fps / frame_start here are the current scene's; build_show sets cfg['fps'] from frame 0",
        "limits": {
            "safety_distance": sc.proximity_warning_threshold,
            "max_velocity_xy": sc.velocity_xy_warning_threshold,
            "max_velocity_z": sc.velocity_z_warning_threshold,
            "max_acceleration": sc.acceleration_warning_threshold,
            "max_altitude": sc.altitude_warning_threshold,
            "min_nav_altitude": sc.min_navigation_altitude,
        },
    }


def server(timeout=2.0):
    """The Skybrush server the add-on sends planning and export to.

    mode         the add-on's operation_mode: COMMUNITY (free, 64 drones), LOCAL
                 (a server on this machine at the add-on's default address), CLOUD,
                 ADVANCED (the URL set in the add-on's preferences)
    url          where requests go; None for the community and cloud servers
    version      what the server reports, None if it did not answer (not running,
                 or it wants a key); the community and cloud servers are not asked
    test_server  True when it is the unofficial local test server bundled with this
                 skill (local_server/): its shows are for on-screen preview only
    """
    import json
    import urllib.request
    prefs = bpy.context.preferences.addons[ADDON].preferences
    mode = prefs.operation_mode
    url = None
    if mode == "LOCAL":
        from sbstudio.plugin.constants import DEFAULT_SERVER_URL
        url = DEFAULT_SERVER_URL
    elif mode == "ADVANCED":
        url = str(prefs.server_url).strip() or None
    version = None
    if url and bpy.app.online_access:
        try:
            with urllib.request.urlopen(url.rstrip("/") + "/queries/version", timeout=timeout) as r:
                version = json.loads(r.read().decode("utf-8")).get("version")
        except Exception:
            version = None
    return {"mode": mode, "url": url, "version": version,
            "test_server": bool(version and TEST_SERVER_TAG in str(version))}


def set_limits(safety_distance=3.0, max_velocity_xy=10.0, max_velocity_z=2.0,
               max_acceleration=4.0, max_altitude=150.0):
    """Set the safety limits and return the numbers that follow from them.

    Do this before building: Skybrush times every transition from these limits
    when a formation is appended, and writes them into the exported show.

    SPACING  marker spacing that keeps drones `safety_distance` apart during
             transitions. The planner only guarantees about 0.7 x the marker
             spacing, hence 1.45 x.
    V_AVG    average speed to give takeoff / return-to-home / landing. With the
             SMOOTH profile the peak is 1.5 x the average.
    """
    scene = bpy.context.scene
    sc = scene.skybrush.safety_check
    sc.proximity_warning_threshold = safety_distance
    sc.velocity_xy_warning_threshold = max_velocity_xy
    sc.velocity_z_warning_threshold = max_velocity_z
    sc.acceleration_warning_threshold = max_acceleration
    sc.altitude_warning_threshold = max_altitude
    scene.skybrush.settings.max_acceleration = max_acceleration
    return {"SAFE": safety_distance,
            "SPACING": math.ceil(safety_distance * 1.45 * 100 - 1e-9) / 100,
            "V_AVG": round(0.9 * max_velocity_z / 1.5, 3)}


def new_scene(name="Show"):
    """Make a new scene, switch the window to it and set Skybrush's preferred
    timing (frame 0 = show time 0, 25 fps). Everything in this module acts on
    bpy.context.scene, so call this before set_limits(). Returns the scene."""
    scene = bpy.data.scenes.new(name)
    bpy.context.window.scene = scene
    scene.frame_start = 0
    scene.render.fps = 25
    scene.render.fps_base = 1.0
    return scene


_SB_COLLECTIONS = ("Drones", "Formations", "Templates", "Drone Groups")


def remove_show(scene_name=None):
    """Delete a Skybrush show completely: drones, formation markers, templates,
    their meshes, materials, color animation, light effects, the storyboard and
    the parameters stored for it (a draft that was never built is kept).
    Deleting the scene alone leaves all of that in the file (the collections
    are file-level). Destructive: only with the user's OK.

    scene_name: also delete this scene afterwards (the window moves to another
    scene first). Only things Skybrush made are removed; the user's other data
    and other orphans in the file are left alone."""
    data = bpy.data
    colls = []
    for name in _SB_COLLECTIONS:
        c = data.collections.get(name)
        if c:
            colls.append(c)
            colls.extend(c.children_recursive)
    objs = set()
    for c in colls:
        objs.update(c.all_objects)
    meshes, mats, actions = set(), set(), set()
    for o in objs:
        if o.data is not None and isinstance(o.data, bpy.types.Mesh):
            meshes.add(o.data)
        for slot in o.material_slots:
            if slot.material:
                mats.add(slot.material)
        if o.animation_data and o.animation_data.action:
            actions.add(o.animation_data.action)
    for o in objs:
        data.objects.remove(o, do_unlink=True)
    for c in colls:
        if c.name in data.collections:
            data.collections.remove(c)
    for pool, items in ((data.meshes, meshes), (data.materials, mats), (data.actions, actions)):
        for item in items:
            if item.name in pool and item.users == 0:
                pool.remove(item)
    textures = 0
    for scene in data.scenes:
        sk = getattr(scene, "skybrush", None)
        if sk is None:
            continue
        for e in list(sk.light_effects.entries):
            tex = e.texture
            if tex is not None:
                e.texture = None
                if tex.users == 0:
                    data.textures.remove(tex)
                    textures += 1
        sk.light_effects.entries.clear()
        sk.storyboard.entries.clear()
    for scene in data.scenes:
        if CONFIG_KEY in scene.keys():
            del scene[CONFIG_KEY]
    for tex in [t for t in data.textures if t.name.startswith("Texture for light effect") and t.users == 0]:
        data.textures.remove(tex)
        textures += 1
    for img in [i for i in data.images if (i.name.startswith("Look ") or i.name.endswith(" colors"))
                and i.users == 0]:
        data.images.remove(img)
    terrain = data.collections.get("Terrain")      # made by the add-on; keep it if the user put terrain in it
    if terrain is not None and not terrain.all_objects and not terrain.children:
        data.collections.remove(terrain)
    if scene_name and scene_name in data.scenes:
        victim = data.scenes[scene_name]
        if bpy.context.window.scene == victim:
            other = next((s for s in data.scenes if s != victim), None)
            if other is not None:
                bpy.context.window.scene = other
        data.scenes.remove(victim)
    # Switching scenes makes the add-on create an empty "Drones" collection for
    # the scene it lands on. Remove it when nothing is in it and no scene shows it.
    for name in _SB_COLLECTIONS:
        c = data.collections.get(name)
        if c is not None and not c.all_objects and not c.children and not any(
                c in s.collection.children_recursive for s in data.scenes):
            data.collections.remove(c)
    return {"objects": len(objs), "collections": len(colls), "meshes": len(meshes),
            "materials": len(mats), "actions": len(actions), "textures": textures,
            "scenes_left": [s.name for s in data.scenes]}


def step(name, call):
    """Run one operator call and stop the script if it did not finish, instead
    of building the next step on top of a failed one."""
    result = call()
    if "FINISHED" not in result:
        raise RuntimeError(f"{name} returned {result}")
    return result


def remove_entries(*names):
    """Remove storyboard entries by name (their constraints go with them)."""
    sb = bpy.context.scene.skybrush.storyboard
    removed = []
    for name in names:
        index = next((i for i, e in enumerate(sb.entries) if e.name == name), None)
        if index is None:
            continue
        sb.active_entry_index = index
        step("remove " + name, lambda: bpy.ops.skybrush.remove_storyboard_entry())
        removed.append(name)
    return removed


def select_where(test=None):
    """Select the drones for which test(position) is true at the current frame
    (all of them without a test) and deselect everything else. Returns how many."""
    scene = bpy.context.scene
    for obj in scene.objects:
        obj.select_set(False)
    count = 0
    for d in drones():
        hit = True if test is None else bool(test(d.matrix_world.translation))
        d.select_set(hit)
        count += hit
    return count


def base_color(color=(0.0, 0.0, 0.0), frame=None):
    """Give every drone one color from `frame` on (default: the first frame of
    the storyboard, black). Drones are white until their first keyframe, so
    without this they are lit during takeoff, transitions and landing.
    Leaves all drones selected."""
    scene = bpy.context.scene
    sb = scene.skybrush.storyboard
    if frame is None:
        frame = min((e.frame_start for e in sb.entries), default=scene.frame_start)
    current = scene.frame_current
    scene.frame_set(frame)
    count = select_where()
    step("base color", lambda: bpy.ops.skybrush.apply_colors_to_selection(
        primary_color=color[:3], color="PRIMARY", fade=False))
    scene.frame_set(current)
    return count


def flight_of(attach_to):
    """The storyboard part a light on `attach_to` lasts for. "Takeoff",
    "Return to home" and "Landing" are entries of a single frame (the drones
    at takeoff altitude, back above the grid, down): a light on them means
    the flight they end, so they stand for "Takeoff grid -> Takeoff", "<last
    figure> -> Return to home" and "Return to home -> Landing". Anything else
    is returned as it is."""
    sb = bpy.context.scene.skybrush.storyboard
    names = [e.name for e in sb.entries]
    if attach_to in ("Takeoff", "Return to home", "Landing") and attach_to in names:
        i = names.index(attach_to)
        if i > 0 and sb.entries[i].duration <= 1:
            return f"{names[i - 1]} -> {attach_to}"
    return attach_to


def light_effect(name, attach_to, stops, output="FIRST_COLOR", fade_s=1.0, lead_s=0.0, tail_s=0.0,
                 mapping="PROPORTIONAL", interpolation="LINEAR", influence=1.0, drones=None, **fields):
    """Create a light effect tied to a storyboard entry ("Heart") or transition
    ("Heart -> Star"). It takes that entry's frames and moves with it whenever
    transitions are recalculated, which keyframed colors do not. "Takeoff",
    "Return to home" and "Landing" mean the flights they end (flight_of).

    stops: [(position 0..1, (r, g, b) or (r, g, b, a)), ...] for the color ramp,
        in linear RGB, at most 32 of them. Alpha below 1 lets the base color
        through.
    output: how a drone picks its place on the ramp, e.g.
        "FIRST_COLOR"           everyone gets the first stop (a solid color)
        "GRADIENT_ZXY"          by height
        "GRADIENT_YXZ"          sideways across a figure that faces +X or -X
        "GRADIENT_XYZ"          sideways across a figure that faces +Y or -Y
        "INDEXED_BY_FORMATION"  along the marker order, i.e. along the outline
        "TEMPORAL"              everyone runs through the ramp during the effect
        "INDEXED_BY_DRONES", "DISTANCE" (from `effect.mesh`), "LAST_COLOR"
    fade_s: fade in and out, seconds. lead_s / tail_s: start earlier / end later
        than the entry, e.g. to light up while the drones are still arriving.
    interpolation: "LINEAR", or "CONSTANT" for hard bands of color.
    drones: only these drone objects get the effect (a drone group is made for
        them). They keep it for the whole effect, also while flying on.
    fields: any other LightEffect property, e.g. randomness=0.3, blend_mode="SCREEN".
    Returns the effect."""
    scene = bpy.context.scene
    fps = scene.render.fps
    effects = scene.skybrush.light_effects
    attach_to = flight_of(attach_to)
    known = {x.name for x in scene.skybrush.storyboard.entries_or_transitions}
    if attach_to not in known:
        raise ValueError(f"{attach_to!r} is not a storyboard entry or transition. Known: {sorted(known)}")
    if not 1 <= len(stops) <= RAMP_STOPS:
        raise ValueError(f"light effect {name!r}: {len(stops)} color stops; a color ramp holds 1 to {RAMP_STOPS}")
    step("create light effect", lambda: bpy.ops.skybrush.create_light_effect())
    effect = effects.entries[-1]
    effect.name = name
    if effect.texture is not None:
        effect.texture.name = f"Texture for light effect '{name}'"
    effect.storyboard_entry_or_transition_selection = attach_to
    if lead_s or tail_s:
        end = effect.frame_end
        effect.frame_start -= round(lead_s * fps)
        effect.frame_end = end + round(tail_s * fps)
    effect.output = output
    effect.output_mapping_mode = mapping
    effect.fade_in_duration = effect.fade_out_duration = round(fade_s * fps)
    effect.influence = influence
    if drones:
        effect.drone_group = drone_group(f"Light {name}", drones)
    for key, value in fields.items():
        setattr(effect, key, value)
    ramp = effect.texture.color_ramp
    while len(ramp.elements) > 1:
        ramp.elements.remove(ramp.elements[-1])
    stops = [(float(p), tuple(c) + (1.0,) * (4 - len(c))) for p, c in stops]
    ramp.elements[0].position, ramp.elements[0].color = stops[0]
    for position, color in stops[1:]:
        ramp.elements.new(position).color = color
    ramp.interpolation = interpolation
    return effect


def drone_group(name, drone_objects):
    """A Skybrush drone group (a collection under "Drone Groups") holding these
    drones; replaced if it exists."""
    from sbstudio.plugin.constants import Collections

    parent = Collections.find_drone_groups()
    old = bpy.data.collections.get(name)
    if old is not None:
        bpy.data.collections.remove(old)
    coll = bpy.data.collections.new(name)
    parent.children.link(coll)
    for d in drone_objects:
        coll.objects.link(d)
    return coll


def _hex(rgb):
    """Linear RGB (what Skybrush stores) to the sRGB hex people use."""
    def enc(c):
        c = min(max(c, 0.0), 1.0)
        return 12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055
    return "#" + "".join(f"{round(enc(c) * 255):02X}" for c in rgb[:3])


def colors_at(frame, by_height=False):
    """How many drones show which color at a frame (light effects included), as
    {"#RRGGBB": count}. Hex is sRGB, the way people write colors, so it can be
    compared with what the user asked for (#FFC000 stays #FFC000). A way to check
    lights without a screenshot. by_height=True instead lists [z, "#RRGGBB"] for
    every drone from lowest to highest, to check gradients."""
    scene = bpy.context.scene
    current = scene.frame_current
    scene.frame_set(frame)
    rows = [(round(d.matrix_world.translation.z, 1), _hex(d.color)) for d in drones()]
    scene.frame_set(current)
    if by_height:
        return [list(r) for r in sorted(rows)]
    out = {}
    for _, key in rows:
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def export_skyc(path, tries=5, **options):
    """Export the storyboard to a .skyc file and make sure the file was written.

    The community server now and then answers an export with HTTP 500 for no
    reason tied to the settings, and the operator still returns FINISHED. So the
    only proof is the file: this retries until it appears (or changes).
    options go to bpy.ops.export_scene.skybrush, e.g. output_fps=5,
    light_output_fps=5, export_audio=True."""
    options.setdefault("frame_range", "STORYBOARD")
    for attempt in range(1, tries + 1):
        before = os.path.getmtime(path) if os.path.exists(path) else None
        bpy.ops.export_scene.skybrush(filepath=path, **options)
        if os.path.exists(path) and os.path.getmtime(path) != before:
            return {"file": path, "bytes": os.path.getsize(path), "attempts": attempt}
    return {"file": None, "attempts": tries,
            "hint": "see the tool's stdout for the server's message ('Operation failed: ...')"}


def read_skyc(path):
    """What an exported .skyc actually contains: drone count, duration, show
    location, safety limits and segments. Use it to confirm the user's
    parameters made it into the file."""
    import gzip
    import json
    import zipfile

    with zipfile.ZipFile(path) as z:
        raw = z.read("show.json")
        try:
            raw = gzip.decompress(raw)
        except OSError:
            pass
        show = json.loads(raw)
        drones = len({n.split("/")[1] for n in z.namelist() if n.startswith("drones/")})
    env = show.get("environment", {})
    meta = show.get("meta", {})
    loc = env.get("location")
    if loc and loc.get("origin"):
        loc = {"latitude": loc["origin"][0] / 1e7, "longitude": loc["origin"][1] / 1e7,
               "heading_deg": loc.get("orientation")}
    segs = meta.get("segments", {})
    return {"drones": drones, "location": loc, "segments_s": segs,
            "duration_s": max((v[1] for v in segs.values()), default=None),
            "limits": show.get("settings", {}).get("validation"), "bytes": os.path.getsize(path)}


_VIEWS = {
    "+X": (0.5, 0.5, 0.5, 0.5),            # Blender's Right view
    "-X": (0.5, 0.5, -0.5, -0.5),          # Left
    "-Y": (0.7071068, 0.7071068, 0.0, 0.0),    # Front
    "+Y": (0.0, 0.0, 0.7071068, 0.7071068),    # Back
    "above": (1.0, 0.0, 0.0, 0.0),         # Top
}


_saved_view = None      # the user's own view, kept between calls while we look around
_FLAT_LENS = 50.0       # the flat view's size on screen depends on the lens too: keep it fixed


def _remember(space, r3d):
    """Keep the user's own view the first time one of the look_* functions
    changes it, so restore_view() can put it back."""
    global _saved_view
    if _saved_view is None:
        _saved_view = {
            "rotation": tuple(r3d.view_rotation), "location": tuple(r3d.view_location),
            "distance": r3d.view_distance, "perspective": r3d.view_perspective,
            "overlays": space.overlay.show_overlays, "light": space.shading.light,
            "sidebar": space.show_region_ui, "toolbar": space.show_region_toolbar,
            "gizmo": space.show_gizmo, "lens": space.lens, "clip_end": space.clip_end,
            "shading": space.shading.type, "color_type": space.shading.color_type,
        }


def _clean(space):
    space.overlay.show_overlays = False
    space.shading.type = "SOLID"
    space.shading.color_type = "OBJECT"     # the LED colors; "MATERIAL" shows every drone white
    space.shading.light = "FLAT"
    space.show_region_ui = False
    space.show_region_toolbar = False
    space.show_gizmo = False


def look_from(audience="+X", frame=None, clean=True, distance=None):
    """Point the first 3D viewport at the swarm as the audience sees it (straight
    on, no perspective), ready for a screenshot. `clean` switches off what would
    falsify the picture: viewport overlays (constraint lines and formation
    markers bury the drones, and selected drones get an orange dot that hides
    their color) and viewport lighting, which darkens the colors; and it shows
    solid shading by object color, the drones' LED colors (by material color
    every drone is white).

    The user's own view is remembered the first time, so call this as often as
    you like and restore_view() once at the end (also from a later call).
    The view fits the swarm at that frame, so two figures of different size look
    the same size; pass a fixed `distance` (metres, e.g. 250) to compare sizes."""
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    area = next(a for a in bpy.context.screen.areas if a.type == "VIEW_3D")
    space = area.spaces.active
    r3d = space.region_3d
    _remember(space, r3d)
    points = [d.matrix_world.translation for d in drones()]
    if points:
        lo = Vector([min(p[i] for p in points) for i in range(3)])
        hi = Vector([max(p[i] for p in points) for i in range(3)])
        r3d.view_location = (lo + hi) / 2
        r3d.view_distance = distance or 1.6 * max((hi - lo).length, 10.0)
    r3d.view_perspective = "ORTHO"
    r3d.view_rotation = Quaternion(_VIEWS[audience])
    space.lens = _FLAT_LENS
    if clean:
        _clean(space)
    area.tag_redraw()
    return {"audience": audience, "frame": scene.frame_current, "drones_in_view": len(points)}


def look_from_point(eye, frame=None, clean=True, lens=35.0):
    """Put the viewport at a spectator's eye (x, y, z in the show frame), in
    perspective, looking at the middle of the swarm: the picture people will
    actually see, leaning figures included. lens 35 mm is about what an eye
    takes in without turning. restore_view() puts the user's view back."""
    scene = bpy.context.scene
    if frame is not None:
        scene.frame_set(frame)
    area = next(a for a in bpy.context.screen.areas if a.type == "VIEW_3D")
    space = area.spaces.active
    r3d = space.region_3d
    _remember(space, r3d)
    points = [d.matrix_world.translation for d in drones()]
    eye = Vector(eye)
    if points:
        lo = Vector([min(p[i] for p in points) for i in range(3)])
        hi = Vector([max(p[i] for p in points) for i in range(3)])
        target = (lo + hi) / 2
    else:
        target = eye + Vector((-1, 0, 0))
    look = target - eye
    r3d.view_perspective = "PERSP"
    r3d.view_rotation = look.to_track_quat("-Z", "Y")
    r3d.view_location = target
    r3d.view_distance = look.length
    space.lens = lens
    space.clip_end = max(space.clip_end, 4 * look.length)
    if clean:
        _clean(space)
    area.tag_redraw()
    return {"eye": [round(c, 1) for c in eye], "distance": round(look.length, 1),
            "frame": scene.frame_current, "drones_in_view": len(points)}


def restore_view():
    """Put the viewport back the way the user had it before look_from()."""
    global _saved_view
    if _saved_view is None:
        return False
    area = next(a for a in bpy.context.screen.areas if a.type == "VIEW_3D")
    space = area.spaces.active
    r3d = space.region_3d
    r3d.view_perspective = _saved_view["perspective"]
    r3d.view_rotation = Quaternion(_saved_view["rotation"])
    r3d.view_location = _saved_view["location"]
    r3d.view_distance = _saved_view["distance"]
    space.overlay.show_overlays = _saved_view["overlays"]
    space.shading.type = _saved_view["shading"]
    space.shading.color_type = _saved_view["color_type"]
    space.shading.light = _saved_view["light"]
    space.show_region_ui = _saved_view.get("sidebar", True)
    space.show_region_toolbar = _saved_view.get("toolbar", True)
    space.show_gizmo = _saved_view.get("gizmo", True)
    space.lens = _saved_view["lens"]
    space.clip_end = _saved_view["clip_end"]
    area.tag_redraw()
    _saved_view = None
    return True
