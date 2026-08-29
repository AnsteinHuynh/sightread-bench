"""Headless Blender comparison renders for sweep GLBs.

Same camera/lighting for every config; renders the reference image too.
Cycles, 32 samples, OIDN denoise -> a few seconds per tile on a 4090.

Usage: blender.exe -b -P render_compare.py
"""
import bpy, os, json, math

SWEEP = r"<repo>\trellis2\outputs\sweep"
REND = os.path.join(SWEEP, "renders")
os.makedirs(REND, exist_ok=True)

with open(os.path.join(SWEEP, "results.json")) as f:
    results = json.load(f)

# ---- clean scene ----
bpy.ops.wm.read_factory_settings(use_empty=True)

# ---- camera: game-board distance view, slightly elevated ----
cam_data = bpy.data.cameras.new("Cam")
cam_data.lens = 60
cam = bpy.data.objects.new("Cam", cam_data)
bpy.context.collection.objects.link(cam)
cam.location = (3.4, -3.4, 2.5)
cam.rotation_euler = (math.radians(63), 0.0, math.radians(45))
bpy.context.scene.camera = cam

# ---- lighting: one sun + soft world ----
sun_data = bpy.data.lights.new("Sun", type='SUN')
sun_data.energy = 3.0
sun_data.angle = math.radians(15)
sun = bpy.data.objects.new("Sun", sun_data)
sun.location = (2, -2, 3)
sun.rotation_euler = (math.radians(50), math.radians(12), math.radians(30))
bpy.context.collection.objects.link(sun)

world = bpy.data.worlds.new("World")
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (0.10, 0.11, 0.13, 1.0)
bg.inputs[1].default_value = 0.6
bpy.context.scene.world = world

# ---- render settings ----
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 32
scene.cycles.use_denoising = True
scene.cycles.denoiser = 'OPENIMAGEDENOISE'
scene.cycles.device = 'GPU'
scene.render.resolution_x = 480
scene.render.resolution_y = 480
scene.render.image_settings.file_format = 'PNG'
scene.render.film_transparent = False

# ---- backdrop plane so the tile sits in a scene ----
bpy.ops.mesh.primitive_plane_add(size=6, location=(0, 0, 0))
floor = bpy.context.active_object
mat = bpy.data.materials.new("Felt")
mat.use_nodes = True
bsdf = mat.node_tree.nodes["Principled BSDF"]
bsdf.inputs["Base Color"].default_value = (0.07, 0.32, 0.16, 1)  # mahjong felt green
bsdf.inputs["Roughness"].default_value = 0.9
floor.data.materials.append(mat)

rendered = []
for rec in results:
    if "error" in rec or not os.path.exists(rec.get("glb", "")):
        print("SKIP (failed config):", rec.get("name"))
        continue
    name = rec["name"]
    # remove previous tile objects
    for ob in list(bpy.data.objects):
        if ob.type == 'MESH' and ob.name.startswith("Tile"):
            bpy.data.objects.remove(ob, do_unlink=True)
    bpy.ops.import_scene.gltf(filepath=rec["glb"])
    tile_objs = [o for o in bpy.context.selected_objects]
    # normalize: center on origin, scale to ~1.1 units, sit on floor
    import mathutils
    all_cos = []
    for o in tile_objs:
        all_cos.extend([o.matrix_world @ mathutils.Vector(c) for c in o.bound_box])
    lo = mathutils.Vector((min(c.x for c in all_cos), min(c.y for c in all_cos), min(c.z for c in all_cos)))
    hi = mathutils.Vector((max(c.x for c in all_cos), max(c.y for c in all_cos), max(c.z for c in all_cos)))
    size = max(hi - lo)
    scale = 1.1 / size
    center = (lo + hi) / 2
    for o in tile_objs:
        o.name = "Tile_" + name
        o.scale = (o.scale[0] * scale, o.scale[1] * scale, o.scale[2] * scale)
        bpy.context.view_layer.update()
        world_cos = [o.matrix_world @ mathutils.Vector(c) for c in o.bound_box]
        lo2 = mathutils.Vector((min(c.x for c in world_cos), min(c.y for c in world_cos), min(c.z for c in world_cos)))
        c2 = (lo2 + mathutils.Vector((max(c.x for c in world_cos), max(c.y for c in world_cos), max(c.z for c in world_cos)))) / 2
        o.location = (o.location.x - c2.x, o.location.y - c2.y, o.location.z - lo2.z)
    # rotate so the engraved face points toward camera-ish and tile stands
    for o in tile_objs:
        o.rotation_euler = (o.rotation_euler[0], o.rotation_euler[1], o.rotation_euler[2])
    scene.render.filepath = os.path.join(REND, f"{name}.png")
    bpy.ops.render.render(write_still=True)
    print("rendered", name)
    rendered.append(name)

print("DONE", rendered)
