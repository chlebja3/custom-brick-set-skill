# SPDX-License-Identifier: GPL-2.0-or-later
"""Blender: render a flattened LDraw scene (the JSON written by ldraw_scene.py).

    blender -b --factory-startup -P blender_render.py -- scene.json camera.json out.png WIDTH HEIGHT SAMPLES
    blender -b --factory-startup -P blender_render.py -- --probe        (only prints the RENDER_DEVICE line)

Camera JSON: eye, at (LDU), fov (deg), shift [x, y], roll (deg), sun_from, sun, areas [[energy, dx, dy, dz, size]]
(without it one small fill light, camera_world.default_fill; [] for none),
sky, exposure, fstop, floor (shadow catcher), background "transparent" | "studio", hide [submodels],
track [part-name prefixes whose pixel position is printed as "PX key x y"], bevel, round [part files to soften],
view ("standard" | "agx" | "filmic"), look (a look of that view, e.g. "Medium High Contrast"), rim (energy of a back light),
ground (a visible ground under the model that catches its shadows), world (a distant backdrop: a picture or a sky);
see camera_world.py for the ground and world keys.
Works with Blender 4.0 and newer.
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # Blender does not add the script folder itself

import bpy
import bmesh
from mathutils import Matrix, Vector

import camera_world
from px_project import project_px

S = 0.01  # LDU -> Blender units
AXES = Matrix(((1, 0, 0, 0), (0, 0, 1, 0), (0, -1, 0, 0), (0, 0, 0, 1)))  # LDraw y points down
GPU_KINDS = ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI")
CPU_SAMPLE_CAP = 256
CLEAR_IOR = 1.58  # polycarbonate, what clear bricks are moulded from
STUDIO_SKY = (0.86, 0.92, 1, 1)
VIEWS = {"standard": "Standard", "agx": "AgX", "filmic": "Filmic"}


def lin(h: str) -> tuple:
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in v) + (1,)


def hex_of(rgb: tuple) -> str:
    """(r, g, b) in 0..1 -> "#rrggbb", for lin()."""
    return "#" + "".join(f"{round(v * 255):02x}" for v in rgb)


def conv(p: tuple) -> Vector:
    return (AXES @ Vector(p)) * S


def texture_file(name: str, data: dict, base: Path) -> Path:
    """Textures sit next to the scene JSON (it may have been copied to another machine); texture_dir is the fallback."""
    near = base / "textures" / name
    return near if near.is_file() else Path(data["texture_dir"]) / name


def material(name: str, data: dict, base: Path, bevel: bool) -> object:
    """Glossy ABS plastic; textured, or translucent when the scene gives the colour an alpha."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.16
    b.inputs["Coat Weight"].default_value = 0.25
    b.inputs["Coat Roughness"].default_value = 0.06
    if name in data["textures"]:
        t = nt.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(texture_file(name, data, base)))
        t.extension = "EXTEND"
        nt.links.new(t.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = lin(data["colors"][name])
        if name in data.get("alpha", {}):
            clear_plastic(nt, b, lin(data["colors"][name]))
    if bevel:
        bv = nt.nodes.new("ShaderNodeBevel")
        bv.samples = 4
        bv.inputs["Radius"].default_value = 0.35 * S
        nt.links.new(bv.outputs["Normal"], b.inputs["Normal"])
    return m


def clear_plastic(nt: object, b: object, colour: tuple) -> None:
    """Trans-clear and trans colours: see-through moulded plastic, not a half-opaque film. LDraw's ALPHA 128 used as
    Alpha drew a pane half white (the white base colour is diffuse on the opaque half); real clear bricks are
    polycarbonate: fully transmissive, IOR about 1.58, smooth, tinted by the colour. Shadow rays pass through tinted,
    so a window does not cast a solid black shadow."""
    b.inputs["Transmission Weight"].default_value = 1.0
    b.inputs["IOR"].default_value = CLEAR_IOR
    b.inputs["Roughness"].default_value = 0.02
    b.inputs["Coat Weight"].default_value = 0.0
    see_through = nt.nodes.new("ShaderNodeBsdfTransparent")
    see_through.inputs["Color"].default_value = colour
    path = nt.nodes.new("ShaderNodeLightPath")
    mix = nt.nodes.new("ShaderNodeMixShader")
    out = nt.nodes["Material Output"]
    nt.links.new(path.outputs["Is Shadow Ray"], mix.inputs["Fac"])
    nt.links.new(b.outputs["BSDF"], mix.inputs[1])
    nt.links.new(see_through.outputs["BSDF"], mix.inputs[2])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])


def soften(me: object) -> None:
    """Round the facets of an organic part; corners sharper than 45 degrees stay crisp."""
    bm = bmesh.new()
    bm.from_mesh(me)
    cl = bm.edges.layers.float.get("crease_edge") or bm.edges.layers.float.new("crease_edge")
    for e in bm.edges:
        hard = len(e.link_faces) != 2 or e.calc_face_angle(3.2) > math.radians(45) or e.link_faces[0].material_index != e.link_faces[1].material_index
        e[cl] = 1.0 if hard else 0.0
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new("t", me)
    bpy.context.collection.objects.link(ob)
    md = ob.modifiers.new("s", "SUBSURF")
    md.levels, md.render_levels = 2, 2
    dep = bpy.context.evaluated_depsgraph_get()
    new = bpy.data.meshes.new_from_object(ob.evaluated_get(dep))
    bpy.data.objects.remove(ob)
    bm = bmesh.new()
    bm.from_mesh(new)
    bm.to_mesh(me)
    bm.free()


def build_mesh(key: str, d: dict, mats: dict, round_parts: list) -> object:
    me = bpy.data.meshes.new(key)
    me.from_pydata(d["v"], [], d["f"])
    names = sorted(set(d["m"]))
    for n in names:
        me.materials.append(mats[n])
    idx = {n: i for i, n in enumerate(names)}
    uv = me.uv_layers.new(name="uv")
    for poly, mat, u in zip(me.polygons, d["m"], d["uv"]):
        poly.material_index = idx[mat]
        for li, c in zip(poly.loop_indices, u):
            uv.data[li].uv = c
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.02)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    for f in bm.faces:
        f.smooth = True
    for e in bm.edges:  # sharp edges keep the bricks' corners crisp (works with and without auto smooth)
        if len(e.link_faces) == 2 and e.calc_face_angle(0) > math.radians(50):
            e.smooth = False
    bm.to_mesh(me)
    bm.free()
    if key.split("|")[0] in round_parts:
        soften(me)
    if hasattr(me, "use_auto_smooth"):  # removed in Blender 4.1, needed for sharp edges in 4.0
        me.use_auto_smooth = True
        me.auto_smooth_angle = math.radians(50)
    return me


def light(kind: str, energy: float, at: tuple, to: tuple, size: float, color: tuple) -> None:
    lamp = bpy.data.lights.new(kind, kind)
    lamp.energy, lamp.color = energy, color
    if kind == "SUN":
        lamp.angle = math.radians(size)
    else:
        lamp.size = size
    o = bpy.data.objects.new(kind, lamp)
    o.location = conv(at)
    o.rotation_euler = (conv(to) - conv(at)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(o)


def pick_device(scene: object) -> str:
    """First GPU API with a usable device (OPTIX, CUDA, HIP, METAL, ONEAPI), else CPU."""
    prefs = bpy.context.preferences.addons["cycles"].preferences
    for kind in GPU_KINDS:
        try:
            prefs.compute_device_type = kind
        except TypeError:  # this Blender build has no such backend
            continue
        prefs.refresh_devices()
        found = [d for d in prefs.devices if d.type == kind]
        if found:
            for d in prefs.devices:
                d.use = d.type == kind
            scene.cycles.device = "GPU"
            return kind
    prefs.compute_device_type = "NONE"
    scene.cycles.device = "CPU"
    return "CPU"


def verified_device(scene: object) -> str:
    """pick_device, then a 1-sample 8x8 test render: a GPU that cannot render (e.g. no kernels for this card) means CPU."""
    kind = pick_device(scene)
    if kind == "CPU":
        return kind
    previous = scene.camera
    cam = bpy.data.objects.new("probe", bpy.data.cameras.new("probe"))
    cam.location = (0, -5, 0)
    cam.rotation_euler = (math.pi / 2, 0, 0)
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 1
    scene.render.resolution_x = scene.render.resolution_y = 8
    scene.render.resolution_percentage = 100
    try:
        bpy.ops.render.render()
    except RuntimeError:
        print(f"The {kind} graphics card cannot render here; using the processor instead.")
        scene.cycles.device = "CPU"
        kind = "CPU"
    scene.camera = previous
    bpy.data.objects.remove(cam)
    return kind


def add_floor(objects: list) -> None:
    """Shadow catcher just under the lowest brick: only the shadows show."""
    low = lowest(objects)
    bpy.ops.mesh.primitive_plane_add(size=400, location=(0, 0, low))
    bpy.context.object.is_shadow_catcher = True


def lowest(objects: list) -> float:
    return min((o.matrix_world @ Vector(c)).z for o in objects for c in o.bound_box)


def add_ground(g: dict, at: list, low: float) -> None:
    """A visible ground plane centred under the target, at the lowest brick (or ground.y): coloured or a tiled
    picture, matte, catching the model's shadows. It is part of the same render, so it shares the perspective."""
    z = low if g["y"] is None else conv((0, g["y"], 0)).z
    centre = conv(at)
    bpy.ops.mesh.primitive_plane_add(size=g["size"] * S, location=(centre.x, centre.y, z))
    ob = bpy.context.object
    ob.name = "ground"
    m = bpy.data.materials.new("ground")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = g["rough"]
    if g["image"]:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(g["image"])
        tex.extension = "REPEAT"
        coords = nt.nodes.new("ShaderNodeTexCoord")
        mapping = nt.nodes.new("ShaderNodeMapping")
        repeat = g["size"] / g["tile"] if g["tile"] else 1
        mapping.inputs["Scale"].default_value = (repeat, repeat, 1)
        nt.links.new(coords.outputs["UV"], mapping.inputs["Vector"])
        nt.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], b.inputs["Base Color"])
    else:
        b.inputs["Base Color"].default_value = lin(hex_of(g["colour"]))
    ob.data.materials.append(m)
    ob.visible_diffuse = g["bounce"]  # a strongly coloured ground (a lawn) tints faces and white shirts


def add_backdrop(wd: dict, c: dict, w: int, h: int, ground_y: float | None) -> None:
    """The distant world: an upright plane far behind the model that only the camera sees (it casts no shadow and
    lights nothing), showing a picture or a sky gradient as it is. With fstop the depth of field blurs it."""
    image = bpy.data.images.load(wd["image"]) if wd["image"] else None
    aspect = image.size[0] / image.size[1] if image else None
    p = camera_world.backdrop_plane(c, w, h, wd["distance"], aspect, ground_y, wd["lift"])
    hw, hh = p["width"] / 2, p["height"] / 2
    corners = [tuple(ci + ri * a + ui * b for ci, ri, ui in zip(p["centre"], p["right"], (0, -1, 0)))
               for a, b in ((-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh))]
    me = bpy.data.meshes.new("world")
    me.from_pydata([tuple(conv(q)) for q in corners], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="uv")
    for li, co in zip(me.polygons[0].loop_indices, ((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[li].uv = co
    m = bpy.data.materials.new("world")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = wd["strength"]
    nt.links.new(em.outputs["Emission"], nt.nodes["Material Output"].inputs["Surface"])
    coords = nt.nodes.new("ShaderNodeTexCoord")
    if image:
        tex = nt.nodes.new("ShaderNodeTexImage")
        tex.image, tex.extension = image, "EXTEND"
        nt.links.new(coords.outputs["UV"], tex.inputs["Vector"])
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    else:
        split = nt.nodes.new("ShaderNodeSeparateXYZ")
        ramp = nt.nodes.new("ShaderNodeValToRGB")
        top, bottom = wd["sky"]
        ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = lin(hex_of(bottom)), lin(hex_of(top))
        nt.links.new(coords.outputs["UV"], split.inputs["Vector"])
        nt.links.new(split.outputs["Y"], ramp.inputs["Fac"])
        nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    me.materials.append(m)
    ob = bpy.data.objects.new("world", me)
    bpy.context.collection.objects.link(ob)
    ob.visible_shadow = ob.visible_diffuse = ob.visible_glossy = ob.visible_transmission = False


def setup_world(scene: object, c: dict) -> None:
    world = bpy.data.worlds.new("w")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value = STUDIO_SKY
    bg.inputs["Strength"].default_value = c.get("sky", 0.5)


def print_tracked(cam: object, data: dict, c: dict, hide: list, w: int, h: int) -> None:
    prefixes = tuple(c.get("track", []))
    if not prefixes:
        return
    bpy.context.view_layer.update()
    to_cam = cam.matrix_world.inverted()
    shift = (cam.data.shift_x, cam.data.shift_y)
    for key, mat, owner in data["inst"]:
        if owner not in hide and key.startswith(prefixes):
            p = to_cam @ conv([m[3] for m in mat[:3]])
            print("PX", key, *project_px((p.x, p.y, p.z), cam.data.angle, shift, w, h))


def rim_light(c: dict) -> None:
    """Soft light from behind and above the model, opposite the camera: bright edges separate the bricks."""
    energy = c.get("rim", 0)
    if not energy:
        return
    at, eye = Vector(c["at"]), Vector(c["eye"])
    back = at - eye
    back.y = 0
    back = back.normalized() * 600 if back.length else Vector((0, 0, 600))
    light("AREA", energy, tuple(at + back + Vector((0, -700, 0))), tuple(at), 4, (1, 0.97, 0.92))


def colour_management(sc: object, c: dict) -> None:
    view = VIEWS[c.get("view", "standard")]
    look = c.get("look", "None")
    sc.view_settings.view_transform = view
    # A view's own looks are named "AgX - Punchy" in Blender 4.0 and "Punchy" in newer versions; the generic
    # contrast looks are named "<prefix> - Medium High Contrast" (e.g. "AgX - ...") next to the plain name.
    names = [look] if view == "Standard" or look == "None" else [f"{view} - {look}", look]
    for name in names[:-1]:
        try:
            sc.view_settings.look = name
            break
        except TypeError:
            continue
    else:
        sc.view_settings.look = names[-1]
    sc.view_settings.exposure = c.get("exposure", 0)


def render(scene_path: str, cam_path: str, out: str, w: int, h: int, spp: int) -> None:
    data = json.loads(Path(scene_path).read_text(encoding="utf-8"))
    c = json.loads(Path(cam_path).read_text(encoding="utf-8"))
    ground = camera_world.ground_spec(c, Path(cam_path))
    world = camera_world.world_spec(c, Path(cam_path))
    hide = c.get("hide", [])
    base = Path(scene_path).parent
    used = sorted({m for d in data["meshes"].values() for m in d["m"]})
    mats = {n: material(n, data, base, c.get("bevel", True)) for n in used}
    meshes = {k: build_mesh(k, d, mats, c.get("round", [])) for k, d in data["meshes"].items()}
    placed = []
    for key, mat, owner in data["inst"]:
        if owner in hide:
            continue
        o = bpy.data.objects.new(key, meshes[key])
        o.matrix_world = Matrix.Scale(S, 4) @ AXES @ Matrix(mat)
        bpy.context.collection.objects.link(o)
        placed.append(o)
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("cam")
    cd.sensor_fit = "HORIZONTAL"
    cd.angle = math.radians(c["fov"])
    cd.shift_x, cd.shift_y = c.get("shift", (0, 0))
    cd.clip_end = 1000
    co = bpy.data.objects.new("cam", cd)
    co.location = conv(c["eye"])
    q = (conv(c["at"]) - conv(c["eye"])).to_track_quat("-Z", "Y")
    co.rotation_euler = (q.to_matrix().to_4x4() @ Matrix.Rotation(math.radians(c.get("roll", 0)), 4, "Z")).to_euler()
    sc.collection.objects.link(co)
    if "fstop" in c:
        cd.dof.use_dof, cd.dof.aperture_fstop = True, c["fstop"]
        cd.dof.focus_distance = (conv(c["at"]) - conv(c["eye"])).length
    sc.camera = co
    t = c["at"]
    light("SUN", c.get("sun", 3.0), c["sun_from"], (0, 0, 0), 3, (1, 0.95, 0.86))
    for e, dx, dy, dz, size in c["areas"] if "areas" in c else [camera_world.default_fill(c)]:
        light("AREA", e, (t[0] + dx, t[1] + dy, t[2] + dz), t, size, (1, 1, 1))
    rim_light(c)
    setup_world(sc, c)
    if ground:
        add_ground(ground, c["at"], lowest(placed))
    elif c.get("floor"):
        add_floor(placed)
    if world:
        ground_y = (ground["y"] if ground["y"] is not None else -lowest(placed) / S) if ground else None
        add_backdrop(world, c, w, h, ground_y)
    r = sc.render
    r.engine = "CYCLES"
    device = verified_device(sc)
    print("RENDER_DEVICE", device)
    sc.cycles.samples = spp
    sc.cycles.use_denoising = False  # some Blender builds ship without a denoiser
    sc.cycles.max_bounces = 6
    sc.cycles.sample_clamp_indirect = 4
    r.film_transparent = c.get("background", "studio") == "transparent"
    r.resolution_x, r.resolution_y, r.resolution_percentage = w, h, 100
    colour_management(sc, c)
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    r.filepath = out
    print_tracked(co, data, c, hide, w, h)
    try:
        bpy.ops.render.render(write_still=True)
    except RuntimeError:  # e.g. the GPU kernels cannot be built for this card: the CPU always works
        if device == "CPU":
            raise
        sc.cycles.device = "CPU"
        sc.cycles.samples = min(spp, CPU_SAMPLE_CAP)
        print(f"The {device} graphics card failed while rendering; using the processor with {sc.cycles.samples} samples.")
        print("RENDER_DEVICE CPU")
        bpy.ops.render.render(write_still=True)


def main(args: list) -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if args == ["--probe"]:
        print("RENDER_DEVICE", verified_device(bpy.context.scene))
    else:
        scene_path, cam_path, out, w, h, spp = args
        render(scene_path, cam_path, out, int(w), int(h), int(spp))
    # A GPU test render that failed (e.g. no CUDA kernels for this card) leaves an error report behind even though
    # the fallback to the processor worked, and Blender then quits with exit code 1. Reaching this line means the
    # work is done, so quit with 0 (an exception above still ends the script without it).
    sys.stdout.flush()
    sys.exit(0)


if __name__ == "__main__":
    main(sys.argv[sys.argv.index("--") + 1:])
