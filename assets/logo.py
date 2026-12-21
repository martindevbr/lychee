# Blender script that renders assets/lychee-logo.png. Run with a Python that has the bpy module:
#   python assets/logo.py -- out.png 256

import bpy, bmesh, math, sys, os
from mathutils import Vector, Matrix

args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = args[0] if args else os.path.join(os.path.dirname(__file__), "soft.png")
SAMPLES = int(args[1]) if len(args) > 1 else 128
MARK = args[2] if len(args) > 2 else "{}"

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene

def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)

def mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    return m, m.node_tree, m.node_tree.nodes["Principled BSDF"]

def gradient(nt, b, axis, stops, scale=1.0, offset=0.5):
    tc = nt.nodes.new("ShaderNodeTexCoord"); sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    mp = nt.nodes.new("ShaderNodeMapRange")
    mp.inputs["From Min"].default_value = -1.0; mp.inputs["From Max"].default_value = 1.0
    r = nt.nodes.new("ShaderNodeValToRGB")
    r.color_ramp.elements[0].position, r.color_ramp.elements[0].color = stops[0][0], (*srgb(stops[0][1]), 1)
    r.color_ramp.elements[1].position, r.color_ramp.elements[1].color = stops[-1][0], (*srgb(stops[-1][1]), 1)
    for pos, col in stops[1:-1]:
        e = r.color_ramp.elements.new(pos); e.color = (*srgb(col), 1)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    nt.links.new(sep.outputs[axis], mp.inputs["Value"])
    nt.links.new(mp.outputs["Result"], r.inputs["Fac"])
    nt.links.new(r.outputs["Color"], b.inputs["Base Color"])

R = 1.0
CUT = 0.18          # skin covers the fruit below this height
def rim_height(theta):
    return CUT + 0.10 * math.cos(7 * theta)   # scalloped, petal-like edge

# ---------- skin cup ----------
skin, snt, sb = mat("skin")
sb.inputs["Roughness"].default_value = 0.3
sb.inputs["Coat Weight"].default_value = 0.6
sb.inputs["Coat Roughness"].default_value = 0.15
sb.inputs["Subsurface Weight"].default_value = 0.2
sb.inputs["Subsurface Radius"].default_value = (0.4, 0.08, 0.08)
gradient(snt, sb, "Z", [(0.0, "#5A0414"), (0.45, "#9C0A24"), (0.8, "#C8162F")])

bm = bmesh.new()
NT, NP = 640, 220
rows = []
for j in range(NP + 1):
    t = j / NP
    row = []
    for i in range(NT):
        th = 2 * math.pi * i / NT
        zmax = rim_height(th)
        phi_top = math.acos(max(-1.0, min(1.0, zmax / R)))
        phi = math.pi + (phi_top - math.pi) * t
        row.append(bm.verts.new((R * 1.02 * math.sin(phi) * math.cos(th), R * 1.02 * math.sin(phi) * math.sin(th), R * 1.02 * math.cos(phi))))
    rows.append(row)
for j in range(NP):
    for i in range(NT):
        a, b2 = rows[j][i], rows[j][(i + 1) % NT]
        c, d = rows[j + 1][(i + 1) % NT], rows[j + 1][i]
        if j == 0:
            continue
        bm.faces.new([a, b2, c, d])
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
from mathutils import noise as _nz
for v in bm.verts:
    n = v.co.normalized()
    (d, _pts) = _nz.voronoi(n * 8.0, distance_metric="DISTANCE", exponent=2.5)
    edge = d[1] - d[0]
    k = min(edge / 0.42, 1.0)
    dome = 1 - (1 - k) ** 2.2
    tip = max(0.0, 1.0 - d[0] * 4.0) ** 2
    rimfade = min(1.0, max(0.0, (rim_height(math.atan2(n.y, n.x)) - v.co.z) / 0.06))
    v.co = n * (R * 1.02 + rimfade * (0.05 * dome + 0.018 * tip))
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
me = bpy.data.meshes.new("skin"); bm.to_mesh(me)
cup = bpy.data.objects.new("skin", me); scene.collection.objects.link(cup)
me.materials.append(skin)
inner, _, ib = mat("inner"); ib.inputs["Base Color"].default_value = (*srgb("#FBEDE6"), 1); ib.inputs["Roughness"].default_value = 0.5
me.materials.append(inner)
for p in me.polygons: p.use_smooth = True
s = cup.modifiers.new("solid", "SOLIDIFY"); s.thickness = 0.05; s.offset = 1; s.material_offset = 1
cup.modifiers.new("sub", "SUBSURF").levels = 1

# ---------- flesh ----------
flesh, fnt, fb = mat("flesh")
fb.inputs["Roughness"].default_value = 0.03
fb.inputs["Transmission Weight"].default_value = 0.0
fb.inputs["IOR"].default_value = 1.35
fb.inputs["Subsurface Weight"].default_value = 1.0
fb.inputs["Subsurface Radius"].default_value = (0.35, 0.3, 0.28)
fb.inputs["Coat Weight"].default_value = 1.0
gradient(fnt, fb, "Z", [(0.25, "#F2E4DD"), (0.85, "#FFFDFB")])
bpy.ops.mesh.primitive_uv_sphere_add(segments=128, ring_count=64, radius=R * 0.985)
fl = bpy.context.active_object; fl.data.materials.append(flesh); bpy.ops.object.shade_smooth()
fl.scale = (1, 1, 1.04)
# gentle lobes on the flesh, like the real thing
dm = fl.modifiers.new("lobes", "DISPLACE")
tex = bpy.data.textures.new("lobes", "CLOUDS"); tex.noise_scale = 0.6
dm.texture = tex; dm.strength = 0.06

# code mark glowing from inside the flesh, seen through it
glow, _, gb = mat("glow")
gb.inputs["Base Color"].default_value = (0, 0, 0, 1)
gb.inputs["Emission Color"].default_value = (*srgb("#3FEFA0"), 1)
gb.inputs["Emission Strength"].default_value = 6.0
bpy.ops.object.text_add()
tx = bpy.context.active_object
tx.data.body = MARK
tx.data.font = bpy.data.fonts.load("C:/Windows/Fonts/CascadiaMono.ttf")
tx.data.align_x = "CENTER"; tx.data.align_y = "CENTER"
tx.data.size = 0.5; tx.data.extrude = 0.012
tx.data.materials.append(glow)
FRONT = Vector((0.62, -0.78, 0.0)).normalized()
zf = (FRONT + Vector((0, 0, 0.55))).normalized()
x = Vector((0, 0, 1)).cross(zf).normalized(); y = zf.cross(x)
tx.matrix_world = Matrix.Translation(zf * 1.0 + Vector((0, 0, 0.02))) @ Matrix((x, y, zf)).transposed().to_4x4()

# ---------- leaf tucked behind ----------
leafm, lnt, lb_ = mat("leaf")
lb_.inputs["Roughness"].default_value = 0.35; lb_.inputs["Coat Weight"].default_value = 0.4
lb_.inputs["Subsurface Weight"].default_value = 0.2
gradient(lnt, lb_, "X", [(0.2, "#2A7F3A"), (0.85, "#7BCB55")])

def leaf(loc, rot, length, width):
    b = bmesh.new()
    NU, NV = 32, 8
    grid = []
    for i in range(NU + 1):
        u = i / NU
        w = (math.sin(math.pi * u) ** 0.85) * width * (1 - 0.3 * u)
        row = []
        for j in range(NV + 1):
            s = j / NV * 2 - 1
            zc = -0.22 * u * u + 0.06 * (1 - s * s)
            row.append(b.verts.new((u * length - length / 2 if False else u * length, s * w + 1e-4 * j * (u == 0 or u == 1), zc)))
        grid.append(row)
    for i in range(NU):
        for j in range(NV):
            vs = [grid[i][j], grid[i][j + 1], grid[i + 1][j + 1], grid[i + 1][j]]
            try:
                b.faces.new(vs)
            except ValueError:
                pass
    m = bpy.data.meshes.new("leaf"); b.to_mesh(m)
    o = bpy.data.objects.new("leaf", m); scene.collection.objects.link(o)
    m.materials.append(leafm)
    for p in m.polygons: p.use_smooth = True
    o.modifiers.new("s", "SOLIDIFY").thickness = 0.015
    o.modifiers.new("sub", "SUBSURF").levels = 2
    o.location = loc; o.rotation_euler = rot

# ---------- camera and light ----------
cd = bpy.data.cameras.new("cam"); cd.lens = 80
cam = bpy.data.objects.new("cam", cd); scene.collection.objects.link(cam)
cam.location = (4.4, -6.2, 3.4)
cam.rotation_euler = (Vector((0, 0, 0.05)) - cam.location).to_track_quat("-Z", "Y").to_euler()
scene.camera = cam

def area(name, loc, power, size, color):
    l = bpy.data.lights.new(name, "AREA"); l.energy = power; l.size = size; l.color = color; l.shape = "DISK"
    o = bpy.data.objects.new(name, l); scene.collection.objects.link(o)
    o.location = loc; o.rotation_euler = (-Vector(loc)).to_track_quat("-Z", "Y").to_euler()

area("key", (3.0, -4.0, 5.5), 1500, 5.0, (1.0, 0.96, 0.92))
area("fill", (-5.5, -3.0, 1.5), 350, 6.0, (0.92, 0.95, 1.0))
area("rim", (-2.0, 5.5, 3.5), 1000, 3.0, (1.0, 0.85, 0.9))

w = bpy.data.worlds.new("w"); scene.world = w; w.use_nodes = True
w.node_tree.nodes["Background"].inputs["Color"].default_value = (0.9, 0.9, 0.95, 1)
w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.35

scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
for kind in ("OPTIX", "CUDA"):
    try:
        prefs.compute_device_type = kind; prefs.get_devices()
        if any(d.type == kind for d in prefs.devices):
            for d in prefs.devices: d.use = d.type == kind
            scene.cycles.device = "GPU"; break
    except TypeError:
        pass
scene.cycles.samples = SAMPLES
scene.cycles.use_denoising = True
scene.cycles.transmission_bounces = 12
scene.render.film_transparent = True
scene.render.resolution_x = scene.render.resolution_y = 1200
scene.render.image_settings.color_mode = "RGBA"
scene.view_settings.view_transform = "AgX"
scene.view_settings.look = "AgX - Punchy"
scene.view_settings.exposure = 0.7
scene.render.filepath = OUT
bpy.ops.render.render(write_still=True)
print("written", OUT)
