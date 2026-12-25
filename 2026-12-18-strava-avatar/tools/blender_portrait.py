"""Second renderer: the same body plan as the three.js page, built and rendered headlessly with Blender (bpy).

Usage (bpy from PyPI, Python 3.13):
    node tools/export_plans.mjs > /tmp/plans.json
    python -I tools/blender_portrait.py /tmp/plans.json out.png [samples]

It places one figure per date side by side (oldest on the left), mirroring the proportions in index.html's
shape(): torso, pelvis, head, arms with deltoid caps, legs with quads, shoes, the badge sash, the aura,
the streak flame and the endurance ring. three.js is Y-up; Blender is Z-up, so (x, y, z) -> (x, -z, y).
"""
import json
import math
import sys

import bpy

plans = json.load(open(sys.argv[1]))
out = sys.argv[2]
samples = int(sys.argv[3]) if len(sys.argv) > 3 else 48
turntable = int(sys.argv[4]) if len(sys.argv) > 4 else 0   # >0: render that many frames of the last plan turning, out = folder
if turntable:
    plans = plans[-1:]

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene


def mat(name, hexcol, rough=0.6, emit=0.0, alpha=1.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    r, g, bl = [((hexcol >> s) & 255) / 255 for s in (16, 8, 0)]
    lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    col = (lin(r), lin(g), lin(bl), 1)
    b.inputs["Base Color"].default_value = col
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = col
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        m.blend_method = "BLEND" if hasattr(m, "blend_method") else None
    return m


SKIN, SHIRT, SHORTS, SHOE, PACK = (mat("skin", 0xD9A47E, 0.65), mat("shirt", 0x1F8A8F, 0.55),
                                   mat("shorts", 0x24313A, 0.7), mat("shoe", 0xFF6B3D, 0.4), mat("pack", 0x3B4A52, 0.8))
PINS = [mat(f"pin{i}", c, 0.4) for i, c in enumerate([0xFF6B3D, 0x4FD1C5, 0xFFD166, 0x9B8CFF, 0x7BD389, 0xFF8FAB])]
FLAME_O, FLAME_I = mat("flame", 0xFF6B3D, 0.5, emit=1.2), mat("flamecore", 0xFFD166, 0.5, emit=1.6)
RING = mat("ring", 0x4FD1C5, 0.5, emit=2)


def p3(x, y, z):  # three.js coords -> Blender coords
    return (x, -z, y)


def obj(o, m, parent=None):
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    if parent is not None:
        o.parent = parent
    return o


def capsule(r, length, m, loc, scale=(1, 1, 1), rot_y=0.0, parent=None):
    # A capsule = a cylinder plus two spheres, joined; its axis is three.js Y (Blender Z).
    bpy.ops.mesh.primitive_cylinder_add(radius=r, depth=length, vertices=24, location=(0, 0, 0))
    c = bpy.context.object
    for dz in (length / 2, -length / 2):
        bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=24, ring_count=12, location=(0, 0, dz))
    bpy.ops.object.select_all(action="DESELECT")
    for o in list(bpy.context.scene.objects)[-3:]:
        o.select_set(True)
    bpy.context.view_layer.objects.active = c
    bpy.ops.object.join()
    o = bpy.context.object
    o.location = loc
    o.scale = scale
    o.rotation_euler = (0, rot_y, 0)
    return obj(o, m, parent)


def sphere(r, m, loc, scale=(1, 1, 1), parent=None):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=32, ring_count=16, location=loc)
    o = bpy.context.object
    o.scale = scale
    return obj(o, m, parent)


def figure(p, x0):
    root = bpy.data.objects.new("fig", None)
    scene.collection.objects.link(root)
    root.location = (x0, 0, 0)
    root.rotation_euler = (0, 0, 0.35)
    capsule(0.36, 0.55, SHIRT, p3(0, 1.55, 0), (p["shoulderWidth"], 0.75 * p["chest"], 1), parent=root)
    capsule(0.3, 0.1, SHORTS, p3(0, 1.08, 0), (1.05 * p["waist"], 0.8 * p["waist"], 1), parent=root)
    sphere(0.23, SKIN, p3(0, 2.36, 0), parent=root)
    capsule(0.09, 0.1, SKIN, p3(0, 2.1, 0), parent=root)
    sx = 0.36 * p["shoulderWidth"] + 0.1
    for side in (-1, 1):
        tilt = side * (0.12 + 0.12 * (p["lats"] - 0.8))
        # Arm: hang from the shoulder, rotated outward like the page (three's rotation.z -> Blender -y).
        pivot = bpy.data.objects.new("arm", None)
        scene.collection.objects.link(pivot)
        pivot.parent = root
        pivot.location = p3(side * sx, 1.95, 0)
        pivot.rotation_euler = (0, -tilt, 0)
        capsule(0.12, 0.38, SHIRT, p3(0, -0.3, 0), (p["arm"], p["arm"], 1), parent=pivot)
        capsule(0.1, 0.36, SKIN, p3(0, -0.82, 0), (0.9 * p["arm"], 0.9 * p["arm"], 1), parent=pivot)
        d = 0.75 + 0.55 * (p["chest"] - 0.75) / 0.6
        sphere(0.15, SHIRT, p3(0, -0.06, 0), (d, d, d), parent=pivot)
        leg = bpy.data.objects.new("leg", None)
        scene.collection.objects.link(leg)
        leg.parent = root
        leg.location = p3(side * (0.13 + 0.07 * p["thigh"]), 1.12, 0)
        capsule(0.12, 0.38, SHORTS, p3(0, -0.3, 0), (p["thigh"], p["thigh"], 1), parent=leg)
        capsule(0.1, 0.36, SKIN, p3(0, -0.82, 0), (p["calf"], p["calf"], 1), parent=leg)
        if p["thigh"] > 0.95:
            sphere(0.11, SHORTS, p3(0, -0.3, 0.05), (0.6 * p["thigh"], 0.8 * p["thigh"], 2.2), parent=leg)
        bpy.ops.mesh.primitive_cube_add(size=1, location=p3(0, -1.14, 0.06))
        f = bpy.context.object
        f.scale = (0.2, 0.34, 0.1)
        obj(f, SHOE, leg)
    # Sash with one pin per trip region (up to 12).
    bpy.ops.mesh.primitive_cube_add(size=1, location=p3(0, 1.58, 0.27 * p["chest"] + 0.02))
    sash = bpy.context.object
    sash.scale = (0.16, 0.04, 1.0 * (0.85 + 0.25 * p["shoulderWidth"]))
    sash.rotation_euler = (0, -0.62, 0)
    obj(sash, PACK, root)
    L = 0.85 + 0.25 * p["shoulderWidth"]
    cx, cy, cz = sash.location
    ux, uz = math.sin(-0.62), math.cos(-0.62)  # the sash's long axis after its tilt
    for i in range(min(int(p["badges"]), 12)):
        d = (0.4 - i * 0.075) * L
        bpy.ops.mesh.primitive_cylinder_add(radius=0.0375, depth=0.02, vertices=20)
        pin = bpy.context.object
        pin.rotation_euler = (math.pi / 2, 0, 0)
        pin.location = (cx + ux * d, cy - 0.03, cz + uz * d)
        obj(pin, PINS[i % len(PINS)], root)
    # Streak flame.
    if p["flame"] > 0.05:
        s = 0.4 + 0.9 * p["flame"]
        z = 2.7 + 0.18 * s
        sphere(0.13 * s, FLAME_O, p3(0, z, 0), (1, 1, 2.1), parent=root)
        sphere(0.07 * s, FLAME_I, p3(0, z - 0.06 * s, 0.04 * s), (1, 1, 1.8), parent=root)
    # Endurance ring on the floor.
    r = 0.5 + 0.9 * p["trail"]
    bpy.ops.mesh.primitive_torus_add(major_radius=r, minor_radius=0.025, location=(x0, 0, 0.02))
    obj(bpy.context.object, RING)
    # Aura: a soft emissive light whose strength follows the engine trait.
    bpy.ops.object.light_add(type="POINT", location=(x0, -0.6, 1.3))
    li = bpy.context.object
    li.data.energy = 40 + 400 * p["aura"]
    li.data.color = (1.0, 0.45, 0.25)
    li.data.shadow_soft_size = 1.0
    return root


gap = 2.6
for i, item in enumerate(plans):
    x = (i - (len(plans) - 1) / 2) * gap
    figure(item["plan"], x)
    tr = item["traits"]
    lines = [item["date"], f"chest {tr['upper']:.1f}  back {tr['back']:.1f}  legs {tr['legs']:.1f}",
             f"engine {tr['engine']:.1f}  endurance {tr['endurance']:.1f}"]
    for j, line in enumerate(lines):
        bpy.ops.object.text_add(location=(x * 0.57, -5.2, 0.4 - j * 0.13))
        t = bpy.context.object
        t.data.body = line
        t.data.align_x = "CENTER"
        t.data.size = 0.12 if j == 0 else 0.085
        t.rotation_euler = (math.radians(86), 0, 0)
        t.data.materials.append(SHORTS)

# Floor, lights, camera.
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
obj(bpy.context.object, mat("floor", 0xF2EEE6, 0.9))
bpy.ops.object.light_add(type="SUN", location=(3, -4, 5))
sun = bpy.context.object
sun.data.energy = 3.0
sun.rotation_euler = (math.radians(50), 0, math.radians(35))
bpy.ops.object.light_add(type="AREA", location=(-4, 3, 4))
rim = bpy.context.object
rim.data.energy = 300
rim.data.size = 4
rim.data.color = (1.0, 0.55, 0.36)
rim.rotation_euler = (math.radians(-40), math.radians(-30), 0)
world = bpy.data.worlds.new("w")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs[0].default_value = (0.95, 0.93, 0.9, 1)
world.node_tree.nodes["Background"].inputs[1].default_value = 0.6
scene.world = world
bpy.ops.object.camera_add(location=(0, -10.5, 1.6))
cam = bpy.context.object
cam.rotation_euler = (math.radians(86), 0, 0)
cam.data.lens = 38
scene.camera = cam

scene.render.engine = "CYCLES"
scene.cycles.device = "CPU"
scene.cycles.samples = samples
scene.cycles.use_denoising = True
scene.render.resolution_x = 1600
scene.render.resolution_y = 900
scene.view_settings.view_transform = "Standard"
if turntable:
    scene.render.resolution_x = scene.render.resolution_y = 480
    cam.location = (0, -7.5, 1.6)
    cam.data.lens = 58
    cam.rotation_euler = (math.radians(88), 0, 0)
    root = [o for o in scene.objects if o.name.startswith("fig")][0]
    for t in [o for o in scene.objects if o.type == "FONT"]:
        t.hide_render = True
    for f in range(turntable):
        root.rotation_euler = (0, 0, 2 * math.pi * f / turntable)
        scene.render.filepath = f"{out}/frame{f:03d}.png"
        bpy.ops.render.render(write_still=True)
    print("wrote", turntable, "frames to", out)
else:
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    print("wrote", out)
