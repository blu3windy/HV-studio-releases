"""HV Studio Headless Blender 4.2+ 3D Stage Engine.

Runs inside Blender Python:
    blender --background --factory-startup --python stage3d_engine.py -- <job.json>

Capabilities:
  - Photorealistic Cycles GPU (OptiX / CUDA / Metal / CPU fallback) + OIDN denoiser
  - Exact 1:1 parametric 3D models (BasketballHamper Oak Pro, Clear 2-in-1, Dorm Bag, Sneaker Station)
  - Universal 3D asset & prop import (.glb / .gltf / .obj / .fbx) with auto-normalization
  - Built-in photorealistic rooms (bedroom_door, dorm_room, studio_cyclorama, transparent)
  - Built-in drop-in props (laundry_basket, mini_basketball, clothes_pile, table_pedestal)
  - Modes: export_glb | render_single | render_pack6 | render_video
"""
import json
import math
import os
import sys
from pathlib import Path

import bpy
import bmesh
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Euler, Matrix, Vector


# ==============================================================================
# 1. RENDER ENGINE & GPU CONFIGURATION
# ==============================================================================
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    for col in list(bpy.data.collections):
        bpy.data.collections.remove(col)


def configure_render(width=1080, height=1920, samples=48, engine="cycles", transparent=False, out_format="JPEG"):
    scene = bpy.context.scene
    scene.render.resolution_x = int(width)
    scene.render.resolution_y = int(height)
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = bool(transparent)

    # Photorealistic color management (AgX gives crisp natural highlights without washed-out shadows)
    try:
        scene.view_settings.view_transform = "AgX"
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.view_transform = "Filmic"
    scene.view_settings.exposure = -0.35

    use_gpu = False
    device_used = "CPU"
    if str(engine).lower() == "eevee":
        scene.render.engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items else "BLENDER_EEVEE"
        try:
            scene.eevee.taa_render_samples = max(16, int(samples))
        except Exception:
            pass
        device_used = "EEVEE"
    else:
        scene.render.engine = "CYCLES"
        scene.cycles.samples = max(12, int(samples))
        scene.cycles.use_adaptive_sampling = True
        scene.cycles.adaptive_threshold = 0.025
        scene.cycles.max_bounces = 8
        scene.cycles.diffuse_bounces = 4
        scene.cycles.glossy_bounces = 4
        scene.cycles.transmission_bounces = 6
        scene.cycles.transparent_max_bounces = 8
        scene.cycles.use_denoising = True
        try:
            scene.cycles.denoiser = "OPENIMAGEDENOISE"
        except Exception:
            pass

        # Enable RTX OptiX -> CUDA -> Metal -> CPU fallback cleanly
        try:
            prefs = bpy.context.preferences.addons["cycles"].preferences
            for backend in ("OPTIX", "CUDA", "METAL"):
                try:
                    prefs.compute_device_type = backend
                    prefs.get_devices()
                    gpu_devs = [d for d in prefs.devices if d.type == backend]
                    if gpu_devs:
                        for d in prefs.devices:
                            d.use = (d.type == backend)
                        scene.cycles.device = "GPU"
                        use_gpu = True
                        device_used = backend
                        break
                except Exception:
                    continue
        except Exception:
            pass
        if not use_gpu:
            scene.cycles.device = "CPU"

    if transparent or str(out_format).upper() == "PNG":
        scene.render.image_settings.file_format = "PNG"
        scene.render.image_settings.color_mode = "RGBA" if transparent else "RGB"
        scene.render.image_settings.compression = 15
    else:
        scene.render.image_settings.file_format = "JPEG"
        scene.render.image_settings.color_mode = "RGB"
        scene.render.image_settings.quality = 93

    return device_used


# ==============================================================================
# 2. PROCEDURAL PBR MATERIALS (ZERO EXTERNAL TEXTURES REQUIRED)
# ==============================================================================
def _new_mat(name):
    m = bpy.data.materials.new(name=name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (520, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (200, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf, out


def mat_simple(name, color, roughness=0.45, metallic=0.0, coat=0.0, spec=0.42):
    m, nt, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (*color[:3], 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = spec
    if coat > 0 and "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
    return m


def mat_oak_wood(name="NaturalOak", dark=(0.13, 0.058, 0.018), light=(0.48, 0.29, 0.12), scale=4.2, roughness=0.42):
    """Rich photorealistic horizontal natural oak grain PBR (100% blank, organic cathedral rings, zero printed text!)."""
    m, nt, bsdf, _ = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (1.3, 4.5, 6.5)  # natural organic oak grain flow along X!
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = scale
    noise.inputs["Detail"].default_value = 12.0
    noise.inputs["Roughness"].default_value = 0.68
    noise.inputs["Distortion"].default_value = 2.6
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])

    # Fine fibrous wood streaks layered on top
    mp2 = nt.nodes.new("ShaderNodeMapping")
    mp2.inputs["Scale"].default_value = (1.2, 22.0, 22.0)
    nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
    fibers = nt.nodes.new("ShaderNodeTexNoise")
    fibers.inputs["Scale"].default_value = 9.0
    fibers.inputs["Detail"].default_value = 8.0
    fibers.inputs["Roughness"].default_value = 0.60
    nt.links.new(mp2.outputs["Vector"], fibers.inputs["Vector"])

    mix_f = nt.nodes.new("ShaderNodeMix")
    mix_f.data_type = "FLOAT"
    mix_f.inputs["Factor"].default_value = 0.35
    nt.links.new(noise.outputs["Fac"], mix_f.inputs["A"])
    nt.links.new(fibers.outputs["Fac"], mix_f.inputs["B"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.24
    ramp.color_ramp.elements[0].color = (*dark, 1.0)
    e_mid = ramp.color_ramp.elements.new(0.54)
    e_mid.color = (
        (dark[0] + light[0]) * 0.50,
        (dark[1] + light[1]) * 0.50,
        (dark[2] + light[2]) * 0.50,
        1.0,
    )
    ramp.color_ramp.elements[-1].position = 0.84
    ramp.color_ramp.elements[-1].color = (*light, 1.0)
    nt.links.new(mix_f.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.08
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(fibers.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.35
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.08
    return m


def mat_plywood_edge(name="PlywoodEdge"):
    m, nt, bsdf, _ = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Y"
    wave.inputs["Scale"].default_value = 34.0
    wave.inputs["Distortion"].default_value = 0.8
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.28, 0.18, 0.09, 1.0)
    ramp.color_ramp.elements[1].color = (0.64, 0.48, 0.30, 1.0)
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.55
    return m


def mat_clear_acrylic(name="ClearAcrylic"):
    m, nt, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.04
    bsdf.inputs["IOR"].default_value = 1.49
    if "Transmission Weight" in bsdf.inputs:
        bsdf.inputs["Transmission Weight"].default_value = 0.93
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = 0.35
    return m


def mat_black_mesh(name="BlackLaundryMesh"):
    """Authentic fine jet-black polyester netting with crisp translucent holes so clothes inside show through naturally."""
    m, nt, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (0.007, 0.008, 0.010, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.80
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.16
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.04

    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (72.0, 96.0, 1.0)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, math.radians(45.0))
    nt.links.new(tc.outputs["UV"], mp.inputs["Vector"])

    # Fine diagonal athletic mesh lattice with crisp visible breathable holes
    brick = nt.nodes.new("ShaderNodeTexBrick")
    brick.offset = 0.5
    brick.inputs["Color1"].default_value = (0.0, 0.0, 0.0, 1.0)   # mesh hole = clear transparent
    brick.inputs["Color2"].default_value = (0.0, 0.0, 0.0, 1.0)
    brick.inputs["Mortar"].default_value = (1.0, 1.0, 1.0, 1.0)   # black knit strand
    brick.inputs["Scale"].default_value = 1.45
    brick.inputs["Mortar Size"].default_value = 0.095
    brick.inputs["Mortar Smooth"].default_value = 0.02
    brick.inputs["Brick Width"].default_value = 0.5
    brick.inputs["Row Height"].default_value = 0.5
    nt.links.new(mp.outputs["Vector"], brick.inputs["Vector"])

    lw = nt.nodes.new("ShaderNodeLayerWeight")
    lw.inputs["Blend"].default_value = 0.22
    math_mul = nt.nodes.new("ShaderNodeMath")
    math_mul.operation = "MULTIPLY"
    math_mul.inputs[1].default_value = 0.18
    nt.links.new(lw.outputs["Facing"], math_mul.inputs[0])

    math_max = nt.nodes.new("ShaderNodeMath")
    math_max.operation = "MAXIMUM"
    nt.links.new(brick.outputs["Color"], math_max.inputs[0])
    nt.links.new(math_mul.outputs["Value"], math_max.inputs[1])

    nt.links.new(math_max.outputs["Value"], bsdf.inputs["Alpha"])
    try:
        m.blend_method = "HASHED"
    except Exception:
        pass
    return m


def mat_fabric(name, color, roughness=0.88, bump_str=0.08):
    m, nt, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (*color[:3], 1.0)
    bsdf.inputs["Roughness"].default_value = roughness
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.18
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.06
    tc = nt.nodes.new("ShaderNodeTexCoord")
    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 65.0
    noise.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_str
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_woven_rope(name="WhiteWovenRope"):
    """Authentic cream-white coiled cotton rope texture (matches bh_oak_zipper_dump.jpg laundry basket!)."""
    m, nt, bsdf, _ = _new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wave = nt.nodes.new("ShaderNodeTexWave")
    wave.wave_type = "BANDS"
    wave.bands_direction = "Z"
    wave.inputs["Scale"].default_value = 26.0
    wave.inputs["Distortion"].default_value = 1.8
    wave.inputs["Detail"].default_value = 5.0
    nt.links.new(tc.outputs["Object"], wave.inputs["Vector"])

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].color = (0.72, 0.69, 0.63, 1.0)
    ramp.color_ramp.elements[1].color = (0.91, 0.89, 0.85, 1.0)
    nt.links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.86

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.005
    nt.links.new(wave.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


def mat_basketball(name="MiniBasketball"):
    """Pebbled orange rubber basketball with matte texture."""
    m, nt, bsdf, _ = _new_mat(name)
    bsdf.inputs["Base Color"].default_value = (0.78, 0.24, 0.05, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.62
    tc = nt.nodes.new("ShaderNodeTexCoord")
    vor = nt.nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 135.0
    nt.links.new(tc.outputs["Object"], vor.inputs["Vector"])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.16
    bump.inputs["Distance"].default_value = 0.002
    nt.links.new(vor.outputs["Distance"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    return m


# ==============================================================================
# 3. MESH HELPER PRIMITIVES
# ==============================================================================
def _link_obj(obj, col):
    col.objects.link(obj)
    return obj


def _set_smooth(obj, auto=True):
    mesh = obj.data
    if hasattr(mesh, "polygons"):
        for p in mesh.polygons:
            p.use_smooth = True


def _add_box(col, name, size, loc=(0, 0, 0), rot=(0, 0, 0), mat=None, bevel=0.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=3, affect="EDGES", clamp_overlap=True)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    if mat:
        obj.data.materials.append(mat)
    if bevel > 0:
        _set_smooth(obj)
    return _link_obj(obj, col)


def _add_rounded_plate(col, name, width, height, depth, radius=0.018, loc=(0, 0, 0), mat_face=None, mat_edge=None):
    """Exact rounded-rectangle board in XZ plane extruded along Y (front face at +depth/2)."""
    segs = 8
    hw, hh = width / 2.0, height / 2.0
    r = min(radius, hw * 0.45, hh * 0.45)
    pts = []
    corners = [
        (hw - r, hh - r, 0.0, math.pi / 2),
        (-hw + r, hh - r, math.pi / 2, math.pi),
        (-hw + r, -hh + r, math.pi, 3 * math.pi / 2),
        (hw - r, -hh + r, 3 * math.pi / 2, 2 * math.pi),
    ]
    for cx, cz, a0, a1 in corners:
        for i in range(segs + 1):
            a = a0 + (a1 - a0) * (i / segs)
            pts.append((cx + r * math.cos(a), cz + r * math.sin(a)))

    bm = bmesh.new()
    front_v = [bm.verts.new((x, depth / 2.0, z)) for (x, z) in pts]
    back_v = [bm.verts.new((x, -depth / 2.0, z)) for (x, z) in pts]
    n = len(pts)
    f_front = bm.faces.new(front_v)
    f_back = bm.faces.new(list(reversed(back_v)))
    f_front.material_index = 0
    f_back.material_index = 0
    edge_faces = []
    for i in range(n):
        j = (i + 1) % n
        sf = bm.faces.new([front_v[i], back_v[i], back_v[j], front_v[j]])
        sf.material_index = 1 if mat_edge else 0
        edge_faces.append(sf)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    # Subtle chamfer on front & back edges for realistic wood/acrylic catchlights
    front_back_edges = [e for e in bm.edges if (f_front in e.link_faces or f_back in e.link_faces)]
    bmesh.ops.bevel(bm, geom=front_back_edges, offset=min(0.0022, depth * 0.16), segments=2, affect="EDGES", clamp_overlap=True)

    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    if mat_face:
        obj.data.materials.append(mat_face)
    if mat_edge:
        obj.data.materials.append(mat_edge)
    _set_smooth(obj)
    return _link_obj(obj, col)


def _add_rect_outline(col, name, width, height, stroke, depth, radius=0.012, loc=(0, 0, 0), mat=None):
    """Crisp 3D rounded rectangular frame/stripe in XZ plane (for backboard outline & shooter's square)."""
    use_round = radius > stroke + 0.001
    segs = 6 if use_round else 0

    def ring_pts(w, h, r):
        hw, hh = w / 2.0, h / 2.0
        r = min(max(0.0, r), hw * 0.45, hh * 0.45)
        if not use_round:
            return [(hw, hh), (-hw, hh), (-hw, -hh), (hw, -hh)]
        out = []
        for cx, cz, a0, a1 in (
            (hw - r, hh - r, 0.0, math.pi / 2),
            (-hw + r, hh - r, math.pi / 2, math.pi),
            (-hw + r, -hh + r, math.pi, 3 * math.pi / 2),
            (hw - r, -hh + r, 3 * math.pi / 2, 2 * math.pi),
        ):
            for i in range(segs + 1):
                a = a0 + (a1 - a0) * (i / segs)
                out.append((cx + r * math.cos(a), cz + r * math.sin(a)))
        return out

    outer = ring_pts(width, height, radius if use_round else 0.0)
    inner = ring_pts(max(0.01, width - 2 * stroke), max(0.01, height - 2 * stroke), max(0.001, radius - stroke) if use_round else 0.0)
    n = len(outer)
    bm = bmesh.new()
    of = [bm.verts.new((x, depth / 2.0, z)) for (x, z) in outer]
    ob = [bm.verts.new((x, -depth / 2.0, z)) for (x, z) in outer]
    inf = [bm.verts.new((x, depth / 2.0, z)) for (x, z) in inner]
    inb = [bm.verts.new((x, -depth / 2.0, z)) for (x, z) in inner]
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new([of[i], of[j], inf[j], inf[i]])
        bm.faces.new([ob[j], ob[i], inb[i], inb[j]])
        bm.faces.new([of[i], ob[i], ob[j], of[j]])
        bm.faces.new([inf[j], inb[j], inb[i], inf[i]])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    if mat:
        obj.data.materials.append(mat)
    return _link_obj(obj, col)


def _add_torus(col, name, major_r, minor_r, loc=(0, 0, 0), rot=(0, 0, 0), major_seg=48, minor_seg=14, mat=None):
    bm = bmesh.new()
    rings = []
    for i in range(major_seg):
        theta = 2.0 * math.pi * i / major_seg
        ct, st = math.cos(theta), math.sin(theta)
        ring = []
        for j in range(minor_seg):
            phi = 2.0 * math.pi * j / minor_seg
            cp, sp = math.cos(phi), math.sin(phi)
            r = major_r + minor_r * cp
            ring.append(bm.verts.new((r * ct, r * st, minor_r * sp)))
        rings.append(ring)
    for i in range(major_seg):
        ni = (i + 1) % major_seg
        for j in range(minor_seg):
            nj = (j + 1) % minor_seg
            bm.faces.new([rings[i][j], rings[ni][j], rings[ni][nj], rings[i][nj]])
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    if mat:
        obj.data.materials.append(mat)
    _set_smooth(obj)
    return _link_obj(obj, col)


def _add_cylinder(col, name, radius, depth, loc=(0, 0, 0), rot=(0, 0, 0), segs=24, mat=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=segs, radius1=radius, radius2=radius, depth=depth)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(loc)
    obj.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    if mat:
        obj.data.materials.append(mat)
    _set_smooth(obj)
    return _link_obj(obj, col)


def _add_tube_path(col, name, points, radius=0.0022, mat=None):
    curve = bpy.data.curves.new(name=name, type="CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 3
    sp = curve.splines.new("POLY")
    sp.points.add(len(points) - 1)
    for idx, p in enumerate(points):
        sp.points[idx].co = (p[0], p[1], p[2], 1.0)
    obj = bpy.data.objects.new(name, curve)
    if mat:
        obj.data.materials.append(mat)
    return _link_obj(obj, col)


def _add_mesh_bag(col, name, center_xy, z_top, height, r_top, r_bot, mat_mesh, mat_nylon, mat_zip, bag_state="loaded"):
    """Realistic tapered black mesh hamper bag with top nylon collar, folded clothes inside, & bottom silver zipper."""
    cx, cy = center_xy
    z_bot = z_top - height
    collar_h = 0.062
    cuff_h = 0.082

    # Helper to build organic wrinkled cylinder/tapered sleeve with clean UVs
    def build_sleeve(nm, z0, z1, r0, r1, mat, wrinkle=0.005, cap_bottom=False):
        segs_u = 44
        segs_v = 22
        bm = bmesh.new()
        uv_layer = bm.loops.layers.uv.new("UVMap")
        rings = []
        for iv in range(segs_v + 1):
            v = iv / segs_v
            z = z0 + (z1 - z0) * v
            # Subtle natural weight belly bulge when loaded
            bulge = 0.0
            if bag_state == "loaded":
                bulge = 0.022 * math.sin(v * math.pi) * (1.0 - v * 0.55)
            elif bag_state == "dumping":
                bulge = 0.015 * math.sin(v * math.pi)
            r_base = r0 + (r1 - r0) * v + bulge
            ring = []
            for iu in range(segs_u):
                u = iu / segs_u
                ang = 2.0 * math.pi * u
                w_off = wrinkle * (
                    math.sin(ang * 5.0 + v * 6.0) * 0.6
                    + math.cos(ang * 9.0 - v * 9.0) * 0.4
                ) * math.sin(v * math.pi)
                # Slightly flatten back side against the door (y < 0.018)
                rx = (r_base + w_off) * math.cos(ang)
                ry = (r_base + w_off) * math.sin(ang)
                if cy + ry < 0.016:
                    ry = 0.016 - cy
                ring.append(bm.verts.new((cx + rx, cy + ry, z)))
            rings.append(ring)
        for iv in range(segs_v):
            for iu in range(segs_u):
                niu = (iu + 1) % segs_u
                f = bm.faces.new([rings[iv][iu], rings[iv][niu], rings[iv + 1][niu], rings[iv + 1][iu]])
                for loop, uv in zip(
                    f.loops,
                    [
                        (iu / segs_u, iv / segs_v),
                        ((iu + 1) / segs_u, iv / segs_v),
                        ((iu + 1) / segs_u, (iv + 1) / segs_v),
                        (iu / segs_u, (iv + 1) / segs_v),
                    ],
                ):
                    loop[uv_layer].uv = uv
        if cap_bottom:
            bm.faces.new(list(reversed(rings[0])))
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        mesh = bpy.data.meshes.new(nm)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(nm, mesh)
        obj.data.materials.append(mat)
        _set_smooth(obj)
        return _link_obj(obj, col)

    # Top nylon band attached under rim
    build_sleeve(name + "_TopCollar", z_top - collar_h, z_top, r_top * 0.99, r_top * 0.97, mat_nylon, wrinkle=0.004)
    # Main breathable black mesh body
    build_sleeve(name + "_MeshBody", z_bot + cuff_h, z_top - collar_h + 0.004, r_bot, r_top * 0.99, mat_mesh, wrinkle=0.007)
    # Bottom nylon cuff with closed/open zipper bottom
    build_sleeve(name + "_BottomCuff", z_bot, z_bot + cuff_h + 0.004, r_bot * 0.96, r_bot, mat_nylon, wrinkle=0.006, cap_bottom=(bag_state != "dumping"))

    # Metallic silver zipper line & zipper pull tab along the bottom edge
    _add_torus(col, name + "_ZipperTrack", r_bot * 0.955, 0.0022, loc=(cx, cy + 0.005, z_bot + 0.012), mat=mat_zip)
    _add_box(col, name + "_ZipperPull", (0.010, 0.004, 0.024), loc=(cx + r_bot * 0.94, cy, z_bot + 0.004), rot=(0, 8, 0), mat=mat_zip, bevel=0.001)

    # Folded/crumpled dark cotton clothes resting inside bottom of mesh bag (when loaded or dumping!)
    if bag_state in ("loaded", "dumping"):
        clothes_cols = [
            mat_fabric("Cloth_HeatherGrey", (0.44, 0.46, 0.49), roughness=0.92),
            mat_fabric("Cloth_DeepNavy", (0.11, 0.17, 0.30), roughness=0.90),
            mat_fabric("Cloth_Charcoal", (0.22, 0.23, 0.25), roughness=0.92),
            mat_fabric("Cloth_OliveGrey", (0.32, 0.35, 0.31), roughness=0.92),
        ]
        blobs = [
            (cx - 0.045, cy + 0.02, z_bot + 0.12, (0.095, 0.085, 0.065), (15, 22, 10)),
            (cx + 0.048, cy + 0.01, z_bot + 0.15, (0.090, 0.082, 0.070), (-12, 18, 40)),
            (cx - 0.015, cy - 0.01, z_bot + 0.22, (0.105, 0.090, 0.075), (25, -14, 70)),
            (cx + 0.032, cy + 0.03, z_bot + 0.28, (0.080, 0.075, 0.062), (-18, 30, 120)),
        ]
        if bag_state == "dumping":
            blobs += [
                (cx - 0.01, cy + 0.03, z_bot - 0.06, (0.085, 0.075, 0.095), (30, 10, 20)),
                (cx + 0.03, cy + 0.01, z_bot - 0.16, (0.075, 0.070, 0.085), (-22, 15, 55)),
            ]
        for idx, (bx, by, bz, sc, rt) in enumerate(blobs):
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
            for v in bm.verts:
                d = 1.0 + 0.16 * math.sin(v.co.x * 5.0 + idx) * math.cos(v.co.y * 4.5) + 0.10 * math.sin(v.co.z * 6.0)
                v.co = Vector((v.co.x * sc[0] * d, v.co.y * sc[1] * d, v.co.z * sc[2] * d))
            mesh = bpy.data.meshes.new(f"{name}_Cloth_{idx}")
            bm.to_mesh(mesh)
            bm.free()
            ob = bpy.data.objects.new(f"{name}_Cloth_{idx}", mesh)
            ob.location = Vector((bx, by, bz))
            ob.rotation_euler = Euler([math.radians(a) for a in rt], "XYZ")
            ob.data.materials.append(clothes_cols[idx % len(clothes_cols)])
            _set_smooth(ob)
            _link_obj(ob, col)


def _add_door_hooks(col, name, hook_xs, z_door_top, z_board_top, door_thick, mat_metal, mat_foam):
    """Exact matte-black flat-steel over-the-door hooks wrapping over top edge of door + inner foam pad."""
    hw = 0.032
    ht = 0.0032
    drop_front = (z_door_top - z_board_top) + 0.11  # overlaps securely behind top of backboard
    for idx, hx in enumerate(hook_xs):
        # Front vertical strap (clears 6-panel door molding cleanly, tucked right behind backboard)
        _add_box(col, f"{name}_HookFront_{idx}", (hw, ht, drop_front),
                 loc=(hx, 0.0125, z_door_top + ht / 2.0 - drop_front / 2.0), mat=mat_metal, bevel=0.0008)
        # Top bridge across door thickness (y = -door_thick - 0.003 to +0.014)
        bridge_len = door_thick + 0.018
        _add_box(col, f"{name}_HookTop_{idx}", (hw, bridge_len, ht),
                 loc=(hx, (-door_thick + 0.011) / 2.0, z_door_top + ht / 2.0 + 0.001), mat=mat_metal, bevel=0.0008)
        # Back lip hooking behind door
        _add_box(col, f"{name}_HookBack_{idx}", (hw, ht, 0.055),
                 loc=(hx, -door_thick - 0.0035, z_door_top - 0.026), mat=mat_metal, bevel=0.0008)
        # Anti-scratch charcoal foam pad on inner door face
        _add_box(col, f"{name}_Foam_{idx}", (hw * 0.92, 0.0022, 0.08),
                 loc=(hx, 0.0095, z_door_top - 0.045), mat=mat_foam)


# ==============================================================================
# 4. PARAMETRIC 3D PRODUCT TEMPLATES (EXACT REAL-WORLD DIMENSIONS)
# ==============================================================================
def _spec_val(spec, key, default):
    if not isinstance(spec, dict) or spec.get(key) in (None, ""):
        return default
    return spec[key]


def build_basketballhamper_oak(col, z_door_top=2.032, door_thick=0.0445, variant_state="loaded", spec=None):
    """1:1 BasketballHamper Pro (18"x13" Natural Oak Backboard, Black Rim, Door Hooks, Mesh Hamper Bag)."""
    spec = spec or {}
    z_door_top = float(_spec_val(spec, "door_h", z_door_top))
    door_thick = float(_spec_val(spec, "door_thick", door_thick))
    wood_dark = tuple(_spec_val(spec, "wood_dark", (0.13, 0.058, 0.018)))
    wood_light = tuple(_spec_val(spec, "wood_light", (0.48, 0.29, 0.12)))

    m_oak = mat_oak_wood("BH_OakBackboard", dark=wood_dark, light=wood_light)
    m_ply = mat_plywood_edge("BH_OakEdge")
    m_black = mat_simple("BH_MatteBlackMetal", (0.012, 0.013, 0.015), roughness=0.36, metallic=0.68, spec=0.30)
    m_ink = mat_simple("BH_BlackStripe", (0.006, 0.006, 0.008), roughness=0.58, metallic=0.0, spec=0.14)
    m_steel = mat_simple("BH_BrushedSteel", (0.76, 0.78, 0.80), roughness=0.28, metallic=0.92)
    m_foam = mat_simple("BH_HookFoam", (0.02, 0.02, 0.025), roughness=0.94, spec=0.10)
    m_mesh = mat_black_mesh("BH_BlackMesh")
    m_nylon = mat_fabric("BH_BlackNylon", (0.009, 0.010, 0.012), roughness=0.66, bump_str=0.04)

    bw = float(_spec_val(spec, "board_w", 0.457))   # 18"
    bh = float(_spec_val(spec, "board_h", 0.330))   # 13"
    bd = float(_spec_val(spec, "board_d", 0.014))
    hook_drop = float(_spec_val(spec, "hook_drop", 0.200))  # distance from top of door to top edge of backboard
    hook_half = float(_spec_val(spec, "hook_spacing", 0.290)) / 2.0
    rim_r = float(_spec_val(spec, "rim_r", 0.136))
    bag_h = float(_spec_val(spec, "bag_h", 0.720))

    z_board = z_door_top - hook_drop - bh / 2.0
    y_board = 0.022

    # 1) Over-the-door steel hooks
    _add_door_hooks(col, "BH_Oak", (-hook_half, hook_half), z_door_top, z_board + bh / 2.0, door_thick, m_black, m_foam)

    # 2) Rounded Natural Oak backboard (0% text!)
    _add_rounded_plate(col, "BH_Backboard", bw, bh, bd, radius=0.018, loc=(0.0, y_board, z_board), mat_face=m_oak, mat_edge=m_ply)

    # 3) Crisp black outer outline stripe & inner shooter's square
    y_front = y_board + bd / 2.0 + 0.0007
    _add_rect_outline(col, "BH_OuterOutline", bw - 0.026, bh - 0.026, 0.011, 0.0014, radius=0.014, loc=(0.0, y_front, z_board), mat=m_ink)
    _add_rect_outline(col, "BH_ShootersSquare", bw * 0.372, bh * 0.388, 0.011, 0.0014, radius=0.002, loc=(0.0, y_front, z_board - bh * 0.12), mat=m_ink)

    # 4) 4 silver mounting bolt heads near top of backboard
    for idx, bx in enumerate((-hook_half - 0.011, -hook_half + 0.011, hook_half - 0.011, hook_half + 0.011)):
        _add_cylinder(col, f"BH_Bolt_{idx}", 0.0045, 0.003, loc=(bx, y_front + 0.001, z_board + bh / 2.0 - 0.032), rot=(90, 0, 0), segs=16, mat=m_steel)

    # 5) Steel rim bracket + circular rim + clip loops
    z_rim = z_board - bh / 2.0 + 0.036
    y_rim = y_front + 0.034 + rim_r
    _add_box(col, "BH_RimPlate", (0.095, 0.006, 0.075), loc=(0.0, y_front + 0.003, z_rim), mat=m_black, bevel=0.001)
    _add_box(col, "BH_RimNeck", (0.050, 0.038, 0.016), loc=(0.0, y_front + 0.020, z_rim), mat=m_black, bevel=0.001)
    _add_torus(col, "BH_RimHoop", rim_r, 0.0052, loc=(0.0, y_rim, z_rim), mat=m_black)
    for i in range(8):
        ang = 2.0 * math.pi * i / 8.0
        lx = rim_r * math.cos(ang)
        ly = y_rim + rim_r * math.sin(ang)
        _add_torus(col, f"BH_RimLoop_{i}", 0.011, 0.0022, loc=(lx, ly, z_rim - 0.010), rot=(90, 0, math.degrees(ang) + 90), major_seg=14, minor_seg=8, mat=m_black)

    # 6) Hanging black mesh laundry bag + internal clothes + bottom zipper
    _add_mesh_bag(col, "BH_HamperBag", (0.0, y_rim), z_rim - 0.014, bag_h, rim_r * 0.98, rim_r * 1.15, m_mesh, m_nylon, m_steel, bag_state=variant_state)

    return Vector((0.0, 0.18, z_board - 0.22)), {
        "door_top_z": z_door_top,
        "board_top_z": z_board + bh / 2.0,
        "board_bot_z": z_board - bh / 2.0,
        "knob_z": float(_spec_val(spec, "knob_h", 0.914)),
        "bag_bot_z": z_rim - 0.014 - bag_h,
    }


def build_basketballhamper_clear(col, z_door_top=2.03, door_thick=0.045, variant_state="loaded"):
    """1:1 BasketballHamper 2-in-1 Clear Pro (Clear Acrylic Backboard + Tricolor Net + Detachable Hamper)."""
    m_clear = mat_clear_acrylic("BH_ClearBackboard")
    m_black = mat_simple("BH_ClearFrame", (0.020, 0.022, 0.026), roughness=0.35, metallic=0.55)
    m_steel = mat_simple("BH_ClearSteel", (0.78, 0.80, 0.82), roughness=0.28, metallic=0.92)
    m_foam = mat_simple("BH_ClearFoam", (0.04, 0.04, 0.045), roughness=0.92)
    m_mesh = mat_black_mesh("BH_ClearMesh")
    m_nylon = mat_fabric("BH_ClearNylon", (0.022, 0.023, 0.026), roughness=0.58)
    m_red = mat_fabric("NetRed", (0.72, 0.06, 0.08), roughness=0.75)
    m_wht = mat_fabric("NetWhite", (0.90, 0.90, 0.92), roughness=0.75)
    m_blu = mat_fabric("NetBlue", (0.06, 0.18, 0.65), roughness=0.75)

    bw, bh, bd = 0.457, 0.330, 0.008
    z_board = z_door_top - 0.345
    y_board = 0.020

    _add_door_hooks(col, "BH_Clear", (-0.145, 0.145), z_door_top, z_board + bh / 2.0, door_thick, m_black, m_foam)
    _add_rounded_plate(col, "BH_ClearPlate", bw, bh, bd, radius=0.018, loc=(0.0, y_board, z_board), mat_face=m_clear)
    _add_rect_outline(col, "BH_ClearOuterFrame", bw + 0.010, bh + 0.010, 0.018, bd + 0.007, radius=0.020, loc=(0.0, y_board, z_board), mat=m_black)
    _add_rect_outline(col, "BH_ClearSquare", 0.175, 0.130, 0.013, bd + 0.005, radius=0.003, loc=(0.0, y_board, z_board - 0.042), mat=m_black)

    rim_r = 0.136
    z_rim = z_board - bh / 2.0 + 0.036
    y_rim = y_board + bd / 2.0 + 0.038 + rim_r
    _add_box(col, "BH_ClearRimPlate", (0.095, 0.008, 0.072), loc=(0.0, y_board + 0.008, z_rim), mat=m_black, bevel=0.001)
    _add_box(col, "BH_ClearRimNeck", (0.050, 0.038, 0.016), loc=(0.0, y_board + 0.025, z_rim), mat=m_black, bevel=0.001)
    _add_torus(col, "BH_ClearRim", rim_r, 0.0055, loc=(0.0, y_rim, z_rim), mat=m_black)

    # Tricolor Red/White/Blue diamond basketball net inside rim!
    n_pts = 12
    tiers = [
        (0.00, rim_r * 0.96, m_red),
        (-0.08, rim_r * 0.80, m_red),
        (-0.16, rim_r * 0.68, m_wht),
        (-0.24, rim_r * 0.60, m_blu),
        (-0.31, rim_r * 0.56, m_blu),
    ]
    for ti in range(len(tiers) - 1):
        z0, r0, mat_c = tiers[ti]
        z1, r1, _ = tiers[ti + 1]
        ph0 = (ti % 2) * (math.pi / n_pts)
        ph1 = ((ti + 1) % 2) * (math.pi / n_pts)
        for k in range(n_pts):
            a0 = 2 * math.pi * k / n_pts + ph0
            a1 = 2 * math.pi * k / n_pts + ph1
            a2 = 2 * math.pi * ((k - 1) % n_pts) / n_pts + ph1
            p0 = (r0 * math.cos(a0), y_rim + r0 * math.sin(a0), z_rim + z0)
            p1 = (r1 * math.cos(a1), y_rim + r1 * math.sin(a1), z_rim + z1)
            p2 = (r1 * math.cos(a2), y_rim + r1 * math.sin(a2), z_rim + z1)
            _add_tube_path(col, f"NetA_{ti}_{k}", [p0, p1], radius=0.0024, mat=mat_c)
            _add_tube_path(col, f"NetB_{ti}_{k}", [p0, p2], radius=0.0024, mat=mat_c)

    if variant_state != "gamemode":
        _add_mesh_bag(col, "BH_ClearBag", (0.0, y_rim), z_rim - 0.016, 0.72, rim_r * 1.01, rim_r * 1.15, m_mesh, m_nylon, m_steel, bag_state=variant_state)

    return Vector((0.0, 0.18, z_board - 0.22))


def build_basketballhamper_dorm(col, z_door_top=2.03, door_thick=0.045, variant_state="loaded"):
    """Foldable Dorm Black Fabric Backboard + White Square + Mesh Bag."""
    m_fab = mat_fabric("BH_DormBlackFabric", (0.025, 0.027, 0.032), roughness=0.84)
    m_wht = mat_simple("BH_DormWhiteLine", (0.92, 0.93, 0.94), roughness=0.55)
    m_blk = mat_simple("BH_DormMetal", (0.03, 0.03, 0.035), roughness=0.40, metallic=0.65)
    m_foam = mat_simple("BH_DormFoam", (0.04, 0.04, 0.045), roughness=0.92)
    m_steel = mat_simple("BH_DormSteel", (0.76, 0.78, 0.80), roughness=0.28, metallic=0.92)
    m_mesh = mat_black_mesh("BH_DormMesh")
    m_nylon = mat_fabric("BH_DormNylon", (0.022, 0.023, 0.026), roughness=0.60)

    bw, bh, bd = 0.420, 0.300, 0.008
    z_board = z_door_top - 0.36
    y_board = 0.020
    _add_door_hooks(col, "BH_Dorm", (-0.135, 0.135), z_door_top, z_board + bh / 2.0, door_thick, m_blk, m_foam)
    _add_rounded_plate(col, "BH_DormBoard", bw, bh, bd, radius=0.016, loc=(0.0, y_board, z_board), mat_face=m_fab)
    y_f = y_board + bd / 2.0 + 0.0008
    _add_rect_outline(col, "BH_DormOuter", bw - 0.024, bh - 0.024, 0.009, 0.0012, radius=0.012, loc=(0.0, y_f, z_board), mat=m_wht)
    _add_rect_outline(col, "BH_DormSq", 0.155, 0.115, 0.009, 0.0012, radius=0.002, loc=(0.0, y_f, z_board - 0.038), mat=m_wht)

    rim_r = 0.130
    z_rim = z_board - bh / 2.0 + 0.034
    y_rim = y_f + 0.026 + rim_r
    _add_torus(col, "BH_DormRim", rim_r, 0.0048, loc=(0.0, y_rim, z_rim), mat=m_blk)
    _add_mesh_bag(col, "BH_DormBag", (0.0, y_rim), z_rim - 0.010, 0.68, rim_r * 0.98, rim_r * 1.12, m_mesh, m_nylon, m_steel, bag_state=variant_state)
    return Vector((0.0, 0.16, z_board - 0.22))


def build_sneaker_rack(col, z_door_top=2.03, door_thick=0.045, variant_state="loaded"):
    """Sneaker Station — 4-Tier Foldable Black/Charcoal X-Frame Shoe Rack standing on floor (z = 0)."""
    m_frame = mat_simple("SR_FrameBlack", (0.035, 0.038, 0.044), roughness=0.42, metallic=0.55)
    m_shelf = mat_simple("SR_ShelfCharcoal", (0.075, 0.080, 0.090), roughness=0.55, metallic=0.15)
    m_bolt = mat_simple("SR_Bolt", (0.75, 0.77, 0.80), roughness=0.30, metallic=0.90)

    w, d, h = 0.54, 0.27, 0.70
    tiers = 4
    cy = 0.28
    # 4 vertical side X-frame cross legs on left & right
    for side_x in (-w / 2.0, w / 2.0):
        # Vertical corner posts + X diagonals
        for py in (cy - d / 2.0, cy + d / 2.0):
            _add_box(col, f"SR_Post_{side_x:.2f}_{py:.2f}", (0.016, 0.016, h), loc=(side_x, py, h / 2.0), mat=m_frame, bevel=0.002)
        for ti in range(tiers - 1):
            za = 0.08 + ti * ((h - 0.14) / (tiers - 1))
            zb = 0.08 + (ti + 1) * ((h - 0.14) / (tiers - 1))
            zm = (za + zb) / 2.0
            span = math.hypot(d, zb - za)
            ang = math.degrees(math.atan2(zb - za, d))
            _add_box(col, f"SR_XA_{side_x:.2f}_{ti}", (0.010, span, 0.014), loc=(side_x, cy, zm), rot=(ang, 0, 0), mat=m_frame, bevel=0.001)
            _add_box(col, f"SR_XB_{side_x:.2f}_{ti}", (0.010, span, 0.014), loc=(side_x, cy, zm), rot=(-ang, 0, 0), mat=m_frame, bevel=0.001)
            _add_cylinder(col, f"SR_Pin_{side_x:.2f}_{ti}", 0.005, 0.018, loc=(side_x, cy, zm), rot=(0, 90, 0), segs=12, mat=m_bolt)

    # 4 horizontal slatted shelves
    for ti in range(tiers):
        zs = 0.06 + ti * ((h - 0.10) / (tiers - 1))
        _add_box(col, f"SR_ShelfFrame_{ti}", (w, d, 0.016), loc=(0.0, cy, zs), mat=m_shelf, bevel=0.003)

    return Vector((0.0, cy, h * 0.52))


# ==============================================================================
# 5. BUILT-IN DROP-IN PROPS ("CHO VẬT PHẨM VÀO ĐƯỢC"!)
# ==============================================================================
def build_prop_laundry_basket(col, loc=(0.0, 0.34, 0.0), rot=(0, 0, 0), scale=1.0):
    """Woven white cotton rope laundry basket with twin handles & folded clothes inside (matches bh_oak_zipper_dump.jpg)."""
    parent = bpy.data.objects.new("Prop_LaundryBasket", None)
    parent.location = Vector(loc)
    parent.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    parent.scale = Vector((scale, scale, scale))
    _link_obj(parent, col)

    m_rope = mat_woven_rope("Prop_RopeBasket")
    m_c1 = mat_fabric("Prop_Cloth1", (0.34, 0.36, 0.39), roughness=0.92)
    m_c2 = mat_fabric("Prop_Cloth2", (0.12, 0.17, 0.28), roughness=0.92)

    # Hollow woven basket wall (tapered cylinder with thickness)
    r_bot, r_top, h = 0.185, 0.215, 0.34
    segs = 40
    bm = bmesh.new()
    outer_b = [bm.verts.new((r_bot * math.cos(2 * math.pi * i / segs), r_bot * math.sin(2 * math.pi * i / segs), 0.0)) for i in range(segs)]
    outer_t = [bm.verts.new((r_top * math.cos(2 * math.pi * i / segs), r_top * math.sin(2 * math.pi * i / segs), h)) for i in range(segs)]
    inner_t = [bm.verts.new(((r_top - 0.016) * math.cos(2 * math.pi * i / segs), (r_top - 0.016) * math.sin(2 * math.pi * i / segs), h)) for i in range(segs)]
    inner_b = [bm.verts.new(((r_bot - 0.016) * math.cos(2 * math.pi * i / segs), (r_bot - 0.016) * math.sin(2 * math.pi * i / segs), 0.018)) for i in range(segs)]
    for i in range(segs):
        j = (i + 1) % segs
        bm.faces.new([outer_b[i], outer_b[j], outer_t[j], outer_t[i]])
        bm.faces.new([outer_t[i], outer_t[j], inner_t[j], inner_t[i]])
        bm.faces.new([inner_t[i], inner_t[j], inner_b[j], inner_b[i]])
    bm.faces.new(list(reversed(outer_b)))
    bm.faces.new(inner_b)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    mesh = bpy.data.meshes.new("Prop_BasketBody")
    bm.to_mesh(mesh)
    bm.free()
    body = bpy.data.objects.new("Prop_BasketBody", mesh)
    body.data.materials.append(m_rope)
    _set_smooth(body)
    body.parent = parent
    _link_obj(body, col)

    # Twin braided rope handles on left & right rim
    for sx in (-1.0, 1.0):
        pts = []
        for k in range(11):
            t = k / 10.0
            ang = math.pi * t
            pts.append((sx * (r_top - 0.008), 0.065 * math.cos(ang), h + 0.068 * math.sin(ang)))
        hd = _add_tube_path(col, f"Prop_BasketHandle_{sx:+.0f}", pts, radius=0.010, mat=m_rope)
        hd.parent = parent

    # Folded clothes resting inside basket
    for idx, (bx, by, bz, sc, mt) in enumerate([
        (-0.04, 0.02, 0.14, (0.12, 0.11, 0.07), m_c1),
        (0.05, -0.02, 0.18, (0.11, 0.10, 0.065), m_c2),
    ]):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        for v in bm.verts:
            d = 1.0 + 0.14 * math.sin(v.co.x * 5 + idx)
            v.co = Vector((v.co.x * sc[0] * d, v.co.y * sc[1] * d, v.co.z * sc[2] * d))
        ms = bpy.data.meshes.new(f"Prop_BasketCloth_{idx}")
        bm.to_mesh(ms)
        bm.free()
        ob = bpy.data.objects.new(f"Prop_BasketCloth_{idx}", ms)
        ob.location = Vector((bx, by, bz))
        ob.data.materials.append(mt)
        _set_smooth(ob)
        ob.parent = parent
        _link_obj(ob, col)
    return parent


def build_prop_mini_basketball(col, loc=(0.34, 0.36, 0.08), rot=(0, 0, 20), scale=1.0):
    """Authentic mini foam/rubber basketball with black rib seams."""
    parent = bpy.data.objects.new("Prop_MiniBasketball", None)
    parent.location = Vector(loc)
    parent.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    parent.scale = Vector((scale, scale, scale))
    _link_obj(parent, col)

    r = 0.076  # ~6-inch mini basketball
    m_ball = mat_basketball("Prop_BallOrange")
    m_seam = mat_simple("Prop_BallSeam", (0.015, 0.015, 0.018), roughness=0.55)

    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=36, v_segments=24, radius=r)
    ms = bpy.data.meshes.new("Prop_BallSphere")
    bm.to_mesh(ms)
    bm.free()
    sp = bpy.data.objects.new("Prop_BallSphere", ms)
    sp.data.materials.append(m_ball)
    _set_smooth(sp)
    sp.parent = parent
    _link_obj(sp, col)

    # Classic intersecting basketball rib seams
    for nm, rt in (("SeamEq", (0, 0, 0)), ("SeamMer1", (90, 0, 0)), ("SeamMer2", (90, 0, 90))):
        t = _add_torus(col, f"Prop_Ball_{nm}", r * 0.996, 0.0022, rot=rt, major_seg=40, minor_seg=8, mat=m_seam)
        t.parent = parent
    return parent


def build_prop_clothes_pile(col, loc=(-0.32, 0.36, 0.045), rot=(0, 0, 35), scale=1.0):
    """Crumpled cotton t-shirt ball (great on floor or mid-air approaching hoop!)."""
    m_tee = mat_fabric("Prop_CrumpledTee", (0.20, 0.24, 0.32), roughness=0.92, bump_str=0.10)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=3, radius=0.095)
    for v in bm.verts:
        d = 1.0 + 0.24 * math.sin(v.co.x * 28.0) * math.cos(v.co.y * 24.0) + 0.14 * math.cos(v.co.z * 32.0)
        v.co = Vector((v.co.x * d * 1.15, v.co.y * d * 1.0, v.co.z * d * 0.65))
    ms = bpy.data.meshes.new("Prop_ClothesPile")
    bm.to_mesh(ms)
    bm.free()
    ob = bpy.data.objects.new("Prop_ClothesPile", ms)
    ob.location = Vector(loc)
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    ob.scale = Vector((scale, scale, scale))
    ob.data.materials.append(m_tee)
    _set_smooth(ob)
    return _link_obj(ob, col)


def build_prop_pedestal(col, loc=(0.0, 0.30, 0.0), rot=(0, 0, 0), scale=1.0):
    """Minimal oak/stone commercial studio display pedestal."""
    m_oak = mat_oak_wood("Prop_PedestalOak", roughness=0.35)
    ob = _add_cylinder(col, "Prop_Pedestal", 0.22 * scale, 0.14 * scale, loc=(loc[0], loc[1], loc[2] + 0.07 * scale), segs=48, mat=m_oak)
    ob.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    return ob


# ==============================================================================
# 6. UNIVERSAL CUSTOM 3D ASSET IMPORT (.GLB / .GLTF / .OBJ / .FBX)
# ==============================================================================
def import_custom_model(col, filepath, loc=(0, 0, 0), rot=(0, 0, 0), scale=1.0, target_height=None, mount="floor"):
    """Import ANY external 3D asset (.glb/.gltf/.obj/.fbx), normalize origin/scale, and place cleanly in scene."""
    p = Path(str(filepath))
    if not p.is_file():
        raise FileNotFoundError(f"3D asset not found: {p}")

    before = set(bpy.data.objects)
    ext = p.suffix.lower()
    if ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=str(p))
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=str(p))
    elif ext == ".fbx":
        bpy.ops.import_scene.fbx(filepath=str(p))
    elif ext == ".stl":
        bpy.ops.wm.stl_import(filepath=str(p))
    else:
        raise ValueError(f"Unsupported 3D format: {ext}")

    imported = [o for o in bpy.data.objects if o not in before]
    if not imported:
        raise RuntimeError(f"No objects found inside 3D file: {p.name}")

    # Move imported objects into target collection and parent to a clean root Empty
    root = bpy.data.objects.new(f"Asset_{p.stem}", None)
    _link_obj(root, col)
    meshes = []
    for o in imported:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None:
            o.parent = root
        if o.type == "MESH":
            meshes.append(o)

    bpy.context.view_layer.update()

    # Compute world-space bounding box of all imported meshes
    if meshes:
        min_v = Vector((1e9, 1e9, 1e9))
        max_v = Vector((-1e9, -1e9, -1e9))
        for m_obj in meshes:
            for corner in m_obj.bound_box:
                wc = m_obj.matrix_world @ Vector(corner)
                min_v.x, min_v.y, min_v.z = min(min_v.x, wc.x), min(min_v.y, wc.y), min(min_v.z, wc.z)
                max_v.x, max_v.y, max_v.z = max(max_v.x, wc.x), max(max_v.y, wc.y), max(max_v.z, wc.z)
        dims = max_v - min_v
        cur_h = max(dims.z, dims.x, dims.y, 1e-4)
        norm_s = (float(target_height) / cur_h) if target_height else 1.0
        norm_s *= float(scale)

        # Center X/Y and snap bottom Z=0 (or back Y=0 if door-mounted)
        cx = (min_v.x + max_v.x) * 0.5
        cy = min_v.y if mount == "door" else (min_v.y + max_v.y) * 0.5
        cz = min_v.z
        for o in imported:
            if o.parent == root:
                o.location = (o.location - Vector((cx, cy, cz))) * norm_s
                o.scale = o.scale * norm_s

    root.location = Vector(loc)
    root.rotation_euler = Euler([math.radians(a) for a in rot], "XYZ")
    return root


# ==============================================================================
# 7. PHOTOREALISTIC ROOM ENVIRONMENTS & LIGHTING
# ==============================================================================
def build_room(col, env="bedroom_door", spec=None):
    """Build realistic architectural environment & studio/window lighting (US standard 80"x30" door, 36" knob)."""
    spec = spec or {}
    scene = bpy.context.scene
    world = bpy.data.worlds.new("Stage3DWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    bg = wnt.nodes.get("Background")

    if env == "transparent":
        bg.inputs["Color"].default_value = (0.85, 0.88, 0.94, 1.0)
        bg.inputs["Strength"].default_value = 0.45
        _add_3pt_lights(col, target_z=1.35)
        return

    if env == "studio_cyclorama":
        bg.inputs["Color"].default_value = (0.12, 0.14, 0.18, 1.0)
        bg.inputs["Strength"].default_value = 0.25
        m_cyc = mat_simple("StudioSweep", (0.84, 0.83, 0.80), roughness=0.78)
        # Smooth curved cyclorama floor + backdrop
        bm = bmesh.new()
        w = 4.5
        profile = [(-w, 3.2, 0.0), (-w, -0.35, 0.0)]
        for i in range(1, 13):
            a = (math.pi / 2.0) * (i / 12.0)
            profile.append((-w, -0.35 - 0.65 * math.sin(a), 0.65 * (1.0 - math.cos(a))))
        profile.append((-w, -1.0, 3.4))
        left_v = [bm.verts.new(p) for p in profile]
        right_v = [bm.verts.new((w, p[1], p[2])) for p in profile]
        for i in range(len(profile) - 1):
            bm.faces.new([left_v[i], right_v[i], right_v[i + 1], left_v[i + 1]])
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        ms = bpy.data.meshes.new("Cyclorama")
        bm.to_mesh(ms)
        bm.free()
        ob = bpy.data.objects.new("Cyclorama", ms)
        ob.data.materials.append(m_cyc)
        _set_smooth(ob)
        _link_obj(ob, col)
        _add_3pt_lights(col, target_z=1.25)
        return

    # Architectural Room: "bedroom_door" or "dorm_room"
    is_dorm = (env == "dorm_room")
    default_wall = (0.18, 0.21, 0.26) if is_dorm else (0.56, 0.52, 0.45)
    wall_col = tuple(_spec_val(spec, "wall_color", default_wall))
    door_col = (0.74, 0.73, 0.70) if not is_dorm else (0.60, 0.58, 0.55)
    trim_col = (0.78, 0.77, 0.74)

    m_wall = mat_simple("RoomWall", wall_col, roughness=0.92, spec=0.20)
    m_door = mat_simple("RoomDoorWhite", door_col, roughness=0.45, coat=0.06, spec=0.32)
    m_door_in = mat_simple("RoomDoorMold", (door_col[0] * 0.94, door_col[1] * 0.94, door_col[2] * 0.94), roughness=0.48, spec=0.28)
    m_trim = mat_simple("RoomTrimWhite", trim_col, roughness=0.42, spec=0.30)
    m_floor = mat_oak_wood("RoomFloorOak", dark=(0.14, 0.07, 0.024), light=(0.38, 0.22, 0.09), scale=4.0, roughness=0.34)
    m_brass = mat_simple("DoorKnobBrass", (0.76, 0.62, 0.32), roughness=0.24, metallic=0.92)
    m_hinge = mat_simple("DoorHingeSilver", (0.72, 0.74, 0.76), roughness=0.32, metallic=0.90)

    # Hardwood floor & ceiling + left/back/right bedroom walls
    _add_box(col, "Room_Floor", (5.4, 5.4, 0.04), loc=(0.0, 2.0, -0.02), mat=m_floor)
    _add_box(col, "Room_Ceiling", (5.4, 5.4, 0.04), loc=(0.0, 2.0, 2.68), mat=m_wall)
    # Back wall around US-standard door opening (80" = 2.032m, 30-32" = 0.762..0.813m, knob at 36" = 0.914m)
    dw = float(_spec_val(spec, "door_w", 0.800))
    dh = float(_spec_val(spec, "door_h", 2.032))
    dt = float(_spec_val(spec, "door_thick", 0.0445))
    kz = float(_spec_val(spec, "knob_h", 0.914))
    _add_box(col, "Wall_BackLeft", (2.2, 0.14, 2.70), loc=(-dw / 2.0 - 1.1, -0.07, 1.35), mat=m_wall)
    _add_box(col, "Wall_BackRight", (2.2, 0.14, 2.70), loc=(dw / 2.0 + 1.1, -0.07, 1.35), mat=m_wall)
    _add_box(col, "Wall_BackHeader", (dw + 0.04, 0.14, 0.68), loc=(0.0, -0.07, dh + 0.34), mat=m_wall)
    # Side walls (far enough out so 3/4 angles stay completely open and natural!)
    _add_box(col, "Wall_SideLeft", (0.12, 5.4, 2.70), loc=(-2.35, 2.0, 1.35), mat=m_wall)
    _add_box(col, "Wall_SideRight", (0.12, 5.4, 2.70), loc=(2.35, 2.0, 1.35), mat=m_wall)

    # White floor baseboards
    _add_box(col, "Baseboard_L", (1.9, 0.018, 0.115), loc=(-dw / 2.0 - 0.99, 0.009, 0.058), mat=m_trim, bevel=0.002)
    _add_box(col, "Baseboard_R", (1.9, 0.018, 0.115), loc=(dw / 2.0 + 0.99, 0.009, 0.058), mat=m_trim, bevel=0.002)

    # Door casing / molded frame (left, right, top)
    cw = 0.088
    _add_box(col, "DoorFrame_L", (cw, 0.024, dh + cw), loc=(-dw / 2.0 - cw / 2.0, 0.012, (dh + cw) / 2.0), mat=m_trim, bevel=0.003)
    _add_box(col, "DoorFrame_R", (cw, 0.024, dh + cw), loc=(dw / 2.0 + cw / 2.0, 0.012, (dh + cw) / 2.0), mat=m_trim, bevel=0.003)
    _add_box(col, "DoorFrame_T", (dw + cw * 2.0, 0.024, cw), loc=(0.0, 0.012, dh + cw / 2.0), mat=m_trim, bevel=0.003)

    # Authentic 6-panel bedroom door (front surface at y = 0.0, top at z = 2.03m!)
    _add_box(col, "Door_Slab", (dw - 0.006, dt, dh), loc=(0.0, -dt / 2.0, dh / 2.0), mat=m_door, bevel=0.002)
    # 6 sculpted molded panels on front face (crisp molding border + raised inner panel so shadows read clearly!)
    for px in (-0.185, 0.185):
        for pz, ph in ((0.35, 0.44), (1.06, 0.62), (1.69, 0.34)):
            _add_rect_outline(col, f"DoorMold_{px:.2f}_{pz:.2f}", 0.275, ph + 0.018, 0.016, 0.012, radius=0.002, loc=(px, 0.005, pz), mat=m_door_in)
            _add_box(col, f"DoorPanel_{px:.2f}_{pz:.2f}", (0.228, 0.010, ph - 0.028), loc=(px, 0.004, pz), mat=m_door, bevel=0.004)

    # Brushed brass round doorknob on viewer's LEFT (+X when looking from +Y -> -Y) + 3 hinges on viewer's RIGHT (-X)
    kx = dw / 2.0 - 0.065
    _add_cylinder(col, "DoorKnob_Rose", 0.032, 0.008, loc=(kx, 0.004, kz), rot=(90, 0, 0), segs=24, mat=m_brass)
    _add_cylinder(col, "DoorKnob_Neck", 0.011, 0.035, loc=(kx, 0.022, kz), rot=(90, 0, 0), segs=16, mat=m_brass)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=24, v_segments=16, radius=0.027)
    bmesh.ops.scale(bm, vec=Vector((1.0, 0.72, 1.0)), verts=bm.verts)
    ms = bpy.data.meshes.new("DoorKnob_Ball")
    bm.to_mesh(ms)
    bm.free()
    kb = bpy.data.objects.new("DoorKnob_Ball", ms)
    kb.location = Vector((kx, 0.048, kz))
    kb.data.materials.append(m_brass)
    _set_smooth(kb)
    _link_obj(kb, col)

    for hz in (0.30, 1.02, 1.74):
        _add_cylinder(col, f"DoorHinge_{hz:.2f}", 0.0065, 0.078, loc=(-dw / 2.0 + 0.002, 0.005, hz), segs=12, mat=m_hinge)

    # Subtle lived-in bedroom furniture hints on far left/right (bed corner + oak nightstand)
    if not is_dorm:
        m_linen = mat_fabric("BedLinen", (0.58, 0.54, 0.48), roughness=0.92)
        m_pillow = mat_fabric("BedPillow", (0.72, 0.69, 0.64), roughness=0.90)
        m_table = mat_oak_wood("NightstandOak", dark=(0.14, 0.07, 0.025), light=(0.36, 0.21, 0.09))
        _add_box(col, "Room_BedEdge", (0.95, 1.35, 0.48), loc=(1.28, 0.85, 0.24), mat=m_linen, bevel=0.06)
        _add_box(col, "Room_BedPillow", (0.55, 0.36, 0.16), loc=(1.14, 0.32, 0.54), rot=(12, 0, 6), mat=m_pillow, bevel=0.05)
        # Warm oak side table on viewer's right (-X)
        _add_box(col, "Room_SideTableTop", (0.52, 0.42, 0.03), loc=(-1.08, 0.34, 0.62), mat=m_table, bevel=0.004)
        for lx in (-0.86, -1.30):
            for ly in (0.17, 0.51):
                _add_box(col, f"Room_TableLeg_{lx:.2f}_{ly:.2f}", (0.035, 0.035, 0.61), loc=(lx, ly, 0.305), mat=m_table, bevel=0.003)

    # Balanced photorealistic US bedroom daylight (rich shadows, natural warm diagonal sunbeam, zero blowout!)
    bg.inputs["Color"].default_value = (0.72, 0.78, 0.88, 1.0) if not is_dorm else (0.45, 0.52, 0.66, 1.0)
    bg.inputs["Strength"].default_value = 0.06 if not is_dorm else 0.04

    # Primary soft window daylight from viewer's left-front (+X, +Y) casting natural shadows across door panels!
    _add_area_light(col, "WindowKeyLight", loc=(1.85, 1.95, 1.85), target=(0.0, 0.05, 1.20),
                    energy=78 if not is_dorm else 58, size=1.35, color=(1.0, 0.96, 0.88))
    # Focused warm sun accent for rich diagonal shadow relief
    _add_area_light(col, "WindowSunAccent", loc=(1.95, 2.20, 2.20), target=(-0.15, 0.0, 1.05),
                    energy=42 if not is_dorm else 24, size=0.35, color=(1.0, 0.90, 0.74))
    # Gentle cool interior bounce from opposite side (preserves shadow contrast!)
    _add_area_light(col, "RoomFillRight", loc=(-1.65, 2.15, 1.50), target=(0.0, 0.10, 1.20),
                    energy=20 if not is_dorm else 28, size=1.80, color=(0.82, 0.89, 1.0) if not is_dorm else (1.0, 0.85, 0.68))
    # Subtle ceiling fill
    _add_area_light(col, "CeilingBounce", loc=(0.0, 1.25, 2.52), target=(0.0, 0.15, 1.15),
                    energy=12, size=1.60, color=(0.98, 0.96, 0.92))


def _add_area_light(col, name, loc, target, energy=120, size=1.2, color=(1.0, 1.0, 1.0)):
    ld = bpy.data.lights.new(name=name, type="AREA")
    ld.energy = float(energy)
    ld.size = float(size)
    ld.color = color
    lo = bpy.data.objects.new(name, ld)
    lo.location = Vector(loc)
    direction = Vector(target) - lo.location
    lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    return _link_obj(lo, col)


def _add_3pt_lights(col, target_z=1.35):
    _add_area_light(col, "KeySoftbox", (-1.4, 2.0, target_z + 0.7), (0.0, 0.15, target_z), energy=220, size=1.3, color=(1.0, 0.97, 0.93))
    _add_area_light(col, "FillSoftbox", (1.6, 1.8, target_z + 0.3), (0.0, 0.15, target_z), energy=110, size=1.6, color=(0.86, 0.92, 1.0))
    _add_area_light(col, "RimSoftbox", (0.9, -0.5, target_z + 0.9), (0.0, 0.15, target_z), energy=120, size=0.8, color=(1.0, 0.98, 0.95))


# ==============================================================================
# 8. CAMERA SETUP (SPHERICAL ORBIT MATCHING THREE.JS VIEWPORT)
# ==============================================================================
def setup_camera(col, target, azimuth_deg=0.0, elevation_deg=4.0, distance=2.25, fov_deg=42.0):
    """Place camera on sphere around target facing +Y front when azimuth=0 (exact match with Three.js OrbitControls!)."""
    az = math.radians(float(azimuth_deg))
    el = math.radians(float(elevation_deg))
    dist = max(0.35, float(distance))

    # azimuth=0 -> directly in front (+Y); +azimuth -> camera moves to viewer's right (+X)
    cx = target.x + dist * math.cos(el) * math.sin(az)
    cy = target.y + dist * math.cos(el) * math.cos(az)
    cz = max(0.08, target.z + dist * math.sin(el))

    cam_d = bpy.data.cameras.new("StageCam")
    cam_d.lens_unit = "FOV"
    cam_d.angle = math.radians(max(18.0, min(85.0, float(fov_deg))))
    cam_d.clip_start = 0.02
    cam_d.clip_end = 50.0
    # Subtle natural camera depth-of-field
    cam_d.dof.use_dof = True
    cam_d.dof.focus_distance = (Vector((cx, cy, cz)) - target).length
    cam_d.dof.aperture_fstop = 4.0

    cam_o = bpy.data.objects.new("StageCam", cam_d)
    cam_o.location = Vector((cx, cy, cz))
    direction = target - cam_o.location
    cam_o.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
    _link_obj(cam_o, col)
    bpy.context.scene.camera = cam_o
    return cam_o


# ==============================================================================
# 9. SCENE ASSEMBLY & JOB DISPATCHER
# ==============================================================================
TEMPLATES = {
    "basketballhamper_oak": build_basketballhamper_oak,
    "basketballhamper_clear": build_basketballhamper_clear,
    "basketballhamper_dorm": build_basketballhamper_dorm,
    "sneaker_rack": build_sneaker_rack,
}

BUILTIN_PROPS = {
    "laundry_basket": build_prop_laundry_basket,
    "mini_basketball": build_prop_mini_basketball,
    "clothes_pile": build_prop_clothes_pile,
    "table_pedestal": build_prop_pedestal,
}


def _project_landmarks(cam_obj, landmarks):
    """Project real 3D architectural landmark Z-heights into normalized [0..1] top-down image Y coordinates."""
    bpy.context.view_layer.update()
    scene = bpy.context.scene
    out = {}
    for key, z in (landmarks or {}).items():
        try:
            co = world_to_camera_view(scene, cam_obj, Vector((0.0, 0.04, float(z))))
            if co.z > 0:  # in front of camera
                y_top = 1.0 - float(co.y)
                if 0.02 <= y_top <= 0.98:
                    out[key] = round(y_top, 4)
        except Exception:
            pass
    return out


def _build_before_mess_clothes(col):
    """Scattered messy clothes pile on hardwood floor in front of door for pixel-matched Before/After hero!"""
    mats = [
        mat_fabric("Mess_GreyHoodie", (0.42, 0.44, 0.47), roughness=0.93, bump_str=0.12),
        mat_fabric("Mess_NavyTee", (0.10, 0.16, 0.28), roughness=0.92, bump_str=0.12),
        mat_fabric("Mess_OliveSweat", (0.28, 0.31, 0.25), roughness=0.92, bump_str=0.12),
        mat_fabric("Mess_WhiteSock", (0.76, 0.74, 0.70), roughness=0.92, bump_str=0.10),
        mat_fabric("Mess_MaroonTee", (0.34, 0.11, 0.13), roughness=0.92, bump_str=0.12),
    ]
    piles = [
        (-0.24, 0.46, 0.06, (0.18, 0.15, 0.075), (8, -12, 24)),
        (0.14, 0.56, 0.05, (0.16, 0.14, 0.065), (-6, 14, -40)),
        (-0.04, 0.34, 0.07, (0.20, 0.16, 0.085), (14, 8, 65)),
        (0.32, 0.34, 0.04, (0.12, 0.10, 0.045), (-10, 5, 110)),
        (-0.36, 0.68, 0.045, (0.15, 0.13, 0.055), (12, -16, -20)),
        (0.06, 0.78, 0.035, (0.11, 0.08, 0.038), (5, 9, 45)),
    ]
    for idx, (px, py, pz, sc, rt) in enumerate(piles):
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=1.0)
        for v in bm.verts:
            d = 1.0 + 0.22 * math.sin(v.co.x * 6.0 + idx) * math.cos(v.co.y * 5.0) + 0.12 * math.sin(v.co.z * 7.0)
            v.co = Vector((v.co.x * sc[0] * d, v.co.y * sc[1] * d, max(-sc[2] * 0.75, v.co.z * sc[2] * d)))
        ms = bpy.data.meshes.new(f"BeforeMess_{idx}")
        bm.to_mesh(ms)
        bm.free()
        ob = bpy.data.objects.new(f"BeforeMess_{idx}", ms)
        ob.location = Vector((px, py, pz))
        ob.rotation_euler = Euler([math.radians(a) for a in rt], "XYZ")
        ob.data.materials.append(mats[idx % len(mats)])
        _set_smooth(ob)
        _link_obj(ob, col)


def populate_product_and_props(col, cfg, col_props=None):
    """Build primary product (in `col`) + all user-selected props (in `col_props or col`), returning (target, landmarks)."""
    p_col = col_props if col_props is not None else col
    prod_kind = str(cfg.get("template") or "basketballhamper_oak")
    variant_state = str(cfg.get("variant_state") or "loaded")
    custom_file = str(cfg.get("custom_file") or "").strip()
    spec = cfg.get("spec") if isinstance(cfg.get("spec"), dict) else {}
    landmarks = {"door_top_z": float(_spec_val(spec, "door_h", 2.032)), "knob_z": float(_spec_val(spec, "knob_h", 0.914))}

    if custom_file and os.path.isfile(custom_file):
        mount = str(cfg.get("mount") or "floor")
        target_h = float(cfg.get("height_m") or 0.45)
        loc = cfg.get("product_pos") or ([0.0, 0.02, 1.35] if mount == "door" else [0.0, 0.30, 0.0])
        rot = cfg.get("product_rot") or [0, 0, 0]
        sc = float(cfg.get("product_scale") or 1.0)
        import_custom_model(col, custom_file, loc=loc, rot=rot, scale=sc, target_height=target_h, mount=mount)
        target = Vector((loc[0], loc[1], loc[2] + target_h * 0.5))
    elif prod_kind == "basketballhamper_oak":
        target, landmarks = build_basketballhamper_oak(col, variant_state=variant_state, spec=spec)
    elif prod_kind in TEMPLATES:
        target = TEMPLATES[prod_kind](col, variant_state=variant_state)
        if prod_kind.startswith("basketballhamper"):
            landmarks.update(board_bot_z=1.50, bag_bot_z=0.78)
    else:
        target, landmarks = build_basketballhamper_oak(col, variant_state=variant_state, spec=spec)

    # Add ANY drop-in props ("cho vật phẩm vào được"!)
    for prop in cfg.get("props") or []:
        if not isinstance(prop, dict):
            continue
        pkind = str(prop.get("kind") or "")
        pos = prop.get("pos") or [0.0, 0.34, 0.0]
        rot = prop.get("rot") or [0.0, 0.0, 0.0]
        sc = float(prop.get("scale", 1.0) or 1.0)
        pfile = str(prop.get("file") or "").strip()
        if pkind == "custom" and pfile and os.path.isfile(pfile):
            import_custom_model(
                p_col, pfile, loc=pos, rot=rot, scale=sc,
                target_height=float(prop.get("height_m") or 0.32),
                mount=str(prop.get("mount") or "floor"),
            )
        elif pkind in BUILTIN_PROPS:
            BUILTIN_PROPS[pkind](p_col, loc=pos, rot=rot, scale=sc)

    return target, landmarks


def run_job(cfg):
    mode = str(cfg.get("mode") or "render_single")
    clear_scene()
    col_prod = bpy.data.collections.new("ProductAndProps")
    bpy.context.scene.collection.children.link(col_prod)

    # ---- MODE 1: Export clean standalone GLB for interactive Three.js browser preview ----
    if mode == "export_glb":
        if cfg.get("prop_kind") in BUILTIN_PROPS:
            BUILTIN_PROPS[cfg["prop_kind"]](col_prod, loc=(0, 0, 0), rot=(0, 0, 0), scale=1.0)
        else:
            populate_product_and_props(col_prod, cfg)
        out_glb = str(cfg["out"])
        Path(out_glb).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.export_scene.gltf(
            filepath=out_glb,
            export_format="GLB",
            export_materials="EXPORT",
            export_yup=True,
        )
        print(json.dumps({"ok": True, "mode": "export_glb", "out": out_glb}), flush=True)
        return

    # Build product + separate props collection (so clean PNG diagram hides floor props automatically!) + room
    env = str(cfg.get("env") or "bedroom_door")
    col_props = bpy.data.collections.new("SceneProps")
    bpy.context.scene.collection.children.link(col_props)
    target, landmarks = populate_product_and_props(col_prod, cfg, col_props=col_props)
    col_room = bpy.data.collections.new("RoomAndLights")
    bpy.context.scene.collection.children.link(col_room)
    build_room(col_room, env=env, spec=cfg.get("spec") if isinstance(cfg.get("spec"), dict) else None)

    # Optional master .blend archival (locks exact room + door + product geometry for unlimited reuse!)
    blend_out = str(cfg.get("save_blend") or "").strip()
    if blend_out:
        Path(blend_out).parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=blend_out)

    # ---- MODE 2: Single exact camera angle ----
    if mode == "render_single":
        transparent = (env == "transparent") or bool(cfg.get("transparent"))
        w = int(cfg.get("width") or 1080)
        h = int(cfg.get("height") or 1920)
        samples = int(cfg.get("samples") or 48)
        engine = str(cfg.get("engine") or "cycles")
        dev = configure_render(w, h, samples=samples, engine=engine, transparent=transparent,
                               out_format="PNG" if transparent else "JPEG")
        cam = cfg.get("camera") or {}
        tgt = Vector((
            float(cam.get("tx", target.x)),
            float(cam.get("ty", target.y)),
            float(cam.get("tz", target.z)),
        ))
        cam_o = setup_camera(
            col_room, tgt,
            azimuth_deg=float(cam.get("azimuth", 0.0)),
            elevation_deg=float(cam.get("elevation", 3.0)),
            distance=float(cam.get("distance", 2.25)),
            fov_deg=float(cam.get("fov", 42.0)),
        )
        lm_y = _project_landmarks(cam_o, landmarks)
        out_path = str(cfg["out"])
        Path(out_path).parent.mkdir(parents=True, exist_ok=True)
        bpy.context.scene.render.filepath = out_path
        bpy.ops.render.render(write_still=True)
        print(json.dumps({"ok": True, "mode": "render_single", "device": dev, "out": out_path,
                          "blend": blend_out, "landmarks_y": lm_y}), flush=True)
        return

    # ---- MODE 3A: 1-Click Ecom Store Pack (Hero + Pixel-Matched Before Messy + Action 3/4 + Zipper Dump + Install Hooks + Diagram PNG!) ----
    if mode == "render_ecom_pack":
        out_dir = Path(str(cfg["out_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        prefix = str(cfg.get("prefix") or "ecom3d")
        w = int(cfg.get("width") or 1080)
        h = int(cfg.get("height") or 1080)
        samples = int(cfg.get("samples") or 48)
        engine = str(cfg.get("engine") or "cycles")
        # For square 1:1 / 4:5 store gallery, pull camera distance slightly so full door + floor + basket fit comfortably
        ar = w / max(1, h)
        d_mul = 1.24 if ar >= 0.92 else (1.12 if ar >= 0.72 else 1.0)

        col_before = bpy.data.collections.new("BeforeMessClothes")
        bpy.context.scene.collection.children.link(col_before)
        _build_before_mess_clothes(col_before)
        col_before.hide_render = True

        # Separate dumping-state product collection for Shot #4 (bottom zipper open spilling into basket!)
        col_dump = bpy.data.collections.new("ProductDumping")
        bpy.context.scene.collection.children.link(col_dump)
        cfg_dump = {**cfg, "variant_state": "dumping"}
        if not any(p.get("kind") == "laundry_basket" for p in (cfg_dump.get("props") or [])):
            cfg_dump["props"] = [*(cfg_dump.get("props") or []), {"kind": "laundry_basket", "pos": [0.0, 0.34, 0.0]}]
        populate_product_and_props(col_dump, cfg_dump)
        col_dump.hide_render = True

        shots = [
            ("01_hero_after", "1. Hero / After (Gọn gàng)", dict(tx=0.0, ty=0.14, tz=1.08, azimuth=0, elevation=3, distance=2.55 * d_mul, fov=45), "normal"),
            ("02_before_messy", "2. Before (Sàn bừa · Cùng góc 100%)", dict(tx=0.0, ty=0.14, tz=1.08, azimuth=0, elevation=3, distance=2.55 * d_mul, fov=45), "before"),
            ("03_action_34", "3. Action 3/4 (Start Frame ném áo)", dict(tx=0.0, ty=0.16, tz=1.18, azimuth=-34, elevation=5, distance=2.35 * d_mul, fov=45), "normal"),
            ("04_zipper_dump", "4. Zipper Dump (Mở khóa xả đồ)", dict(tx=0.0, ty=0.22, tz=0.72, azimuth=24, elevation=8, distance=1.42 * d_mul, fov=44), "dump"),
            ("05_install_hooks", "5. Install (2 móc kẹp cửa 10s)", dict(tx=0.0, ty=0.06, tz=1.80, azimuth=-28, elevation=14, distance=0.95 * d_mul, fov=40), "normal"),
            ("06_diagram_png", "6. Diagram sạch (PNG tách nền)", dict(tx=0.0, ty=0.15, tz=1.34, azimuth=-22, elevation=5, distance=2.15 * d_mul, fov=42), "cutout"),
        ]

        results = []
        dev = "CPU"
        col_cut = None
        for idx, (slug, label, cam, kind_mode) in enumerate(shots, 1):
            col_room.hide_render = (kind_mode == "cutout")
            col_prod.hide_render = (kind_mode in ("before", "dump"))
            col_props.hide_render = (kind_mode in ("before", "dump", "cutout"))
            col_before.hide_render = (kind_mode != "before")
            col_dump.hide_render = (kind_mode != "dump")
            if col_cut is not None:
                col_cut.hide_render = (kind_mode != "cutout")

            if kind_mode == "cutout":
                if col_cut is None:
                    col_cut = bpy.data.collections.new("CutoutLights")
                    bpy.context.scene.collection.children.link(col_cut)
                    _add_3pt_lights(col_cut, target_z=cam["tz"])
                dev = configure_render(w, h, samples=samples, engine=engine, transparent=True, out_format="PNG")
                ext = ".png"
                cam_col = col_cut
            else:
                dev = configure_render(w, h, samples=samples, engine=engine, transparent=False, out_format="JPEG")
                ext = ".jpg"
                cam_col = col_room

            if bpy.context.scene.camera:
                bpy.data.objects.remove(bpy.context.scene.camera, do_unlink=True)
            cam_o = setup_camera(
                cam_col, Vector((cam["tx"], cam["ty"], cam["tz"])),
                azimuth_deg=cam["azimuth"], elevation_deg=cam["elevation"],
                distance=cam["distance"], fov_deg=cam["fov"],
            )
            lm_y = _project_landmarks(cam_o, landmarks)
            fp = out_dir / f"{prefix}_{slug}{ext}"
            bpy.context.scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            print(f"RENDER_PROGRESS {idx}/{len(shots)} {slug}", flush=True)
            results.append({
                "slug": slug, "label": label, "file": str(fp),
                "transparent": (kind_mode == "cutout"), "landmarks_y": lm_y,
            })

        print(json.dumps({
            "ok": True, "mode": "render_ecom_pack", "device": dev,
            "blend": blend_out, "files": results,
        }, ensure_ascii=False), flush=True)
        return

    # ---- MODE 3B: 1-Click 6-Angle Locked Reference Pack ----
    if mode == "render_pack6":
        out_dir = Path(str(cfg["out_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        prefix = str(cfg.get("prefix") or "ref3d")
        w = int(cfg.get("width") or 1080)
        h = int(cfg.get("height") or 1920)
        samples = int(cfg.get("samples") or 48)
        engine = str(cfg.get("engine") or "cycles")
        is_floor_item = str(cfg.get("template") or "") == "sneaker_rack" or str(cfg.get("mount") or "") == "floor"
        ar = w / max(1, h)
        d_mul = 1.24 if ar >= 0.92 else (1.12 if ar >= 0.72 else 1.0)

        if is_floor_item:
            shots = [
                ("01_hero_front", "Chính diện sản phẩm", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=0, elevation=12, distance=1.55 * d_mul, fov=40), False),
                ("02_angle_34_left", "Góc nghiêng 3/4 trái", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=-34, elevation=16, distance=1.60 * d_mul, fov=40), False),
                ("03_angle_34_right", "Góc nghiêng 3/4 phải", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=34, elevation=14, distance=1.60 * d_mul, fov=40), False),
                ("04_closeup_top", "Cận cảnh kết cấu trên", dict(tx=0.0, ty=0.28, tz=0.56, azimuth=-24, elevation=28, distance=0.92 * d_mul, fov=38), False),
                ("05_low_hero", "Góc thấp ngước lên", dict(tx=0.0, ty=0.28, tz=0.34, azimuth=18, elevation=-4, distance=1.35 * d_mul, fov=44), False),
                ("06_cutout_png", "Tách nền trong suốt PNG", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=-26, elevation=14, distance=1.55 * d_mul, fov=40), True),
            ]
        else:
            shots = [
                ("01_hero_front", "Chính diện treo cửa (Hero)", dict(tx=0.0, ty=0.12, tz=1.22, azimuth=0, elevation=2, distance=2.55 * d_mul, fov=44), False),
                ("02_angle_34_toss", "Góc 3/4 từ giường (Start Frame ném áo)", dict(tx=0.0, ty=0.14, tz=1.25, azimuth=-36, elevation=4, distance=2.35 * d_mul, fov=44), False),
                ("03_angle_34_right", "Góc 3/4 phải (rõ vành & lưới)", dict(tx=0.0, ty=0.16, tz=1.28, azimuth=34, elevation=5, distance=2.25 * d_mul, fov=42), False),
                ("04_closeup_hooks", "Cận cảnh 2 móc kẹp cửa & gỗ sồi", dict(tx=0.0, ty=0.05, tz=1.82, azimuth=-26, elevation=14, distance=0.92 * d_mul, fov=38), False),
                ("05_closeup_zipper", "Cận cảnh đáy khóa kéo & giỏ giặt", dict(tx=0.0, ty=0.24, tz=0.68, azimuth=22, elevation=8, distance=1.28 * d_mul, fov=42), False),
                ("06_cutout_png", "Tách nền trong suốt (PNG overlay)", dict(tx=0.0, ty=0.15, tz=1.36, azimuth=-24, elevation=6, distance=2.15 * d_mul, fov=40), True),
            ]

        results = []
        dev = "CPU"
        for idx, (slug, label, cam, is_cutout) in enumerate(shots, 1):
            col_props.hide_render = bool(is_cutout)
            if is_cutout:
                col_room.hide_render = True
                col_cut = bpy.data.collections.new("CutoutLights")
                bpy.context.scene.collection.children.link(col_cut)
                _add_3pt_lights(col_cut, target_z=cam["tz"])
                dev = configure_render(w, h, samples=samples, engine=engine, transparent=True, out_format="PNG")
                ext = ".png"
                cam_col = col_cut
            else:
                dev = configure_render(w, h, samples=samples, engine=engine, transparent=False, out_format="JPEG")
                ext = ".jpg"
                cam_col = col_room

            if bpy.context.scene.camera:
                bpy.data.objects.remove(bpy.context.scene.camera, do_unlink=True)
            cam_o = setup_camera(
                cam_col, Vector((cam["tx"], cam["ty"], cam["tz"])),
                azimuth_deg=cam["azimuth"], elevation_deg=cam["elevation"],
                distance=cam["distance"], fov_deg=cam["fov"],
            )
            lm_y = _project_landmarks(cam_o, landmarks)
            fp = out_dir / f"{prefix}_{slug}{ext}"
            bpy.context.scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            print(f"RENDER_PROGRESS {idx}/{len(shots)} {slug}", flush=True)
            results.append({"slug": slug, "label": label, "file": str(fp), "transparent": is_cutout, "landmarks_y": lm_y})

        print(json.dumps({"ok": True, "mode": "render_pack6", "device": dev, "blend": blend_out, "files": results}, ensure_ascii=False), flush=True)
        return

    # ---- MODE 3C: Fast Multi-Angle Storyboard Preview (3-4 angles, low samples ~14, ~6-10s total, 0 Muse credits!) ----
    if mode == "render_storyboard":
        out_dir = Path(str(cfg["out_dir"]))
        out_dir.mkdir(parents=True, exist_ok=True)
        prefix = str(cfg.get("prefix") or "storyboard")
        w = int(cfg.get("width") or 540)
        h = int(cfg.get("height") or 960)
        samples = max(8, min(64, int(cfg.get("samples") or 14)))
        engine = str(cfg.get("engine") or "cycles")
        is_floor_item = str(cfg.get("template") or "") == "sneaker_rack" or str(cfg.get("mount") or "") == "floor"
        ar = w / max(1, h)
        d_mul = 1.24 if ar >= 0.92 else (1.12 if ar >= 0.72 else 1.0)

        custom_shots = cfg.get("shots") if isinstance(cfg.get("shots"), list) and cfg.get("shots") else None
        shots = []
        if custom_shots:
            for k, sh in enumerate(custom_shots[:6], 1):
                if not isinstance(sh, dict):
                    continue
                slug = str(sh.get("slug") or f"shot_{k:02d}")
                label = str(sh.get("label") or f"Shot {k}")
                cam = {
                    "tx": float(sh.get("tx", target.x)),
                    "ty": float(sh.get("ty", target.y)),
                    "tz": float(sh.get("tz", target.z)),
                    "azimuth": float(sh.get("azimuth", 0.0)),
                    "elevation": float(sh.get("elevation", 4.0)),
                    "distance": float(sh.get("distance", 2.25)),
                    "fov": float(sh.get("fov", 44.0)),
                }
                shots.append((slug, label, cam))
        if not shots:
            if is_floor_item:
                shots = [
                    ("01_wide_room", "Shot 1 · Toàn cảnh phòng (Hook)", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=-16, elevation=16, distance=1.95 * d_mul, fov=44)),
                    ("02_action_34", "Shot 2 · Góc 3/4 trưng bày (Demo)", dict(tx=0.0, ty=0.28, tz=0.38, azimuth=-36, elevation=14, distance=1.55 * d_mul, fov=40)),
                    ("03_low_floor", "Shot 3 · Góc thấp nổi khối (POV)", dict(tx=0.0, ty=0.28, tz=0.34, azimuth=24, elevation=-2, distance=1.35 * d_mul, fov=44)),
                    ("04_closeup_detail", "Shot 4 · Cận cảnh kết cấu (Proof)", dict(tx=0.0, ty=0.28, tz=0.52, azimuth=-22, elevation=24, distance=0.92 * d_mul, fov=38)),
                ]
            else:
                shots = [
                    ("01_wide_room", "Shot 1 · Toàn cảnh phòng (Hook)", dict(tx=0.0, ty=0.14, tz=1.18, azimuth=-14, elevation=4, distance=2.82 * d_mul, fov=46)),
                    ("02_action_34", "Shot 2 · Góc 3/4 hành động (Demo)", dict(tx=0.0, ty=0.14, tz=1.24, azimuth=-36, elevation=5, distance=2.30 * d_mul, fov=44)),
                    ("03_low_floor", "Shot 3 · Góc thấp POV (Động lực)", dict(tx=0.0, ty=0.18, tz=1.28, azimuth=22, elevation=-6, distance=2.05 * d_mul, fov=46)),
                    ("04_closeup_detail", "Shot 4 · Cận cảnh chi tiết (Proof)", dict(tx=0.0, ty=0.06, tz=1.74, azimuth=-24, elevation=12, distance=1.02 * d_mul, fov=40)),
                ]

        dev = configure_render(w, h, samples=samples, engine=engine, transparent=False, out_format="JPEG")
        results = []
        for idx, (slug, label, cam) in enumerate(shots, 1):
            if bpy.context.scene.camera:
                bpy.data.objects.remove(bpy.context.scene.camera, do_unlink=True)
            cam_o = setup_camera(
                col_room, Vector((cam["tx"], cam["ty"], cam["tz"])),
                azimuth_deg=cam["azimuth"], elevation_deg=cam["elevation"],
                distance=cam["distance"], fov_deg=cam["fov"],
            )
            lm_y = _project_landmarks(cam_o, landmarks)
            fp = out_dir / f"{prefix}_{slug}.jpg"
            bpy.context.scene.render.filepath = str(fp)
            bpy.ops.render.render(write_still=True)
            print(f"RENDER_PROGRESS {idx}/{len(shots)} {slug}", flush=True)
            results.append({
                "slug": slug, "label": label, "file": str(fp),
                "transparent": False, "landmarks_y": lm_y,
                "camera": {k: round(float(v), 3) for k, v in cam.items()},
            })

        print(json.dumps({
            "ok": True, "mode": "render_storyboard", "device": dev,
            "samples": samples, "width": w, "height": h, "blend": blend_out, "files": results,
        }, ensure_ascii=False), flush=True)
        return

    # ---- MODE 4: Smooth 3D Video Showcase (Orbit / Push-In frames -> FFmpeg MP4 in blender_stage.py) ----
    if mode == "render_video":
        frames_dir = Path(str(cfg["frames_dir"]))
        frames_dir.mkdir(parents=True, exist_ok=True)
        w = int(cfg.get("width") or 1080)
        h = int(cfg.get("height") or 1920)
        fps = int(cfg.get("fps") or 30)
        dur = float(cfg.get("duration") or 3.0)
        total = max(15, int(round(fps * dur)))
        samples = int(cfg.get("samples") or 24)
        engine = str(cfg.get("engine") or "cycles")
        motion = str(cfg.get("motion") or "orbit_arc")
        dev = configure_render(w, h, samples=samples, engine=engine, transparent=False, out_format="PNG")

        cam_base = cfg.get("camera") or {}
        tgt = Vector((
            float(cam_base.get("tx", target.x)),
            float(cam_base.get("ty", target.y)),
            float(cam_base.get("tz", target.z)),
        ))
        base_az = float(cam_base.get("azimuth", -28.0))
        base_el = float(cam_base.get("elevation", 5.0))
        base_d = float(cam_base.get("distance", 2.25))
        base_fov = float(cam_base.get("fov", 42.0))

        for k in range(total):
            u = k / max(1, total - 1)
            # Smooth cinema ease-in-out
            s = u * u * (3.0 - 2.0 * u)
            if motion == "turntable":
                az, el, d = base_az + 360.0 * u, base_el, base_d
            elif motion == "push_in":
                az, el, d = base_az * (1.0 - 0.5 * s), base_el + 4.0 * s, base_d * (1.0 - 0.30 * s)
            else:  # orbit_arc (smooth -36° -> +36° showcase sweep, ideal for bedroom door!)
                az, el, d = -36.0 + 72.0 * s, base_el + 3.0 * math.sin(math.pi * u), base_d * (1.0 - 0.08 * math.sin(math.pi * u))

            if bpy.context.scene.camera:
                bpy.data.objects.remove(bpy.context.scene.camera, do_unlink=True)
            setup_camera(col_room, tgt, azimuth_deg=az, elevation_deg=el, distance=d, fov_deg=base_fov)
            bpy.context.scene.render.filepath = str(frames_dir / f"f_{k:04d}.png")
            bpy.ops.render.render(write_still=True)
            if k % 3 == 0 or k == total - 1:
                print(f"RENDER_PROGRESS {k + 1}/{total}", flush=True)

        print(json.dumps({"ok": True, "mode": "render_video", "device": dev, "frames": total, "fps": fps}, ensure_ascii=False), flush=True)


def main():
    argv = sys.argv
    if "--" not in argv:
        raise SystemExit("Usage: blender --background --python stage3d_engine.py -- <job.json>")
    job_path = argv[argv.index("--") + 1]
    cfg = json.loads(Path(job_path).read_text(encoding="utf-8-sig"))
    run_job(cfg)


if __name__ == "__main__":
    main()
