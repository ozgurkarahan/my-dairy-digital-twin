"""Step 2 of the baked-light trial (issue 247): bake the light of the eye-level pasteuriser view in Blender (Cycles).

    blender -b --factory-startup --python-exit-code 1 -P tools/dairy3d_bake.py -- <work folder> <out folder> [options]

    <work folder>  what tools/dairy3d_bake_export.py wrote (scene.json and the .bin files)
    <out folder>   frontend/twin-dairy/baked/pasteuriser
    --samples N        light paths per point of a light picture (default 96)
    --vc-samples N     light paths per corner of a triangle (default 32); several corners share a point
    --probe-samples N  light paths per point of the picture of the hall (default 128)
    --floor N          side of the floor's light picture in points (default 1024); walls N/2 x N/4, ceiling N/2
    --quality Q        JPG quality of the light pictures (default 93)
    --only a,b         only these parts: lm, vc, probe (the others are read back from the out folder's bake.json)

Made with Blender 5.3.0 (Windows on Arm, CPU). Nothing is done by hand in Blender's window: this script builds the
scene from the export, so the bake can be repeated after any change of the page.

WHAT IT DOES
  1. Builds every entry of scene.json as a mesh (page axes x east, y up, z south -> Blender x, -z, y; a turn, no mirror).
  2. Light: the 18 lamp faces of the hall, as surfaces that give light (the page's lamp colour). Nothing else: no sky,
     no sun, no fill. Every lamp has the same strength; the hall is closed.
  3. For the bake every material is a matt colour (its own colour): light that bounces off steel then counts as a grey
     bounce. This keeps the bake free of bright specks. For the picture of the hall the steel is real metal.
  4. Bakes, per surface, the light ARRIVING on it without the surface's own colour (Cycles: Diffuse, direct + indirect):
     six light pictures (floor, ceiling, four walls) and one value per corner point of everything else.
  5. Takes a full-circle picture of the hall from the aisle (the page reflects it in the steel).
  6. Writes bake.json, still-vc.bin, six JPG, hall-probe.hdr.

UNITS IN THE FILES. Cycles gives v = the light a white matt surface would send back. The files hold v / scale (scale in
bake.json): the JPG as an ordinary picture (sRGB), still-vc.bin as sqrt(v / scale) in a byte, three bytes a point, in
the order of bake.json. The page multiplies by scale * pi.
"""
import json
import pathlib
import sys
import time

import bpy
import numpy as np

T0 = time.time()


def log(*a):
    print("[bake %6.1f s]" % (time.time() - T0), *a, flush=True)


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = {"samples": 96, "vc-samples": 32, "probe-samples": 128, "floor": 1024, "quality": 93, "only": "lm,vc,probe", "lamp": 180.0}
    pos = []
    i = 0
    while i < len(a):
        if a[i].startswith("--"):
            k = a[i][2:]
            o[k] = a[i + 1] if k == "only" else float(a[i + 1]) if k == "lamp" else int(a[i + 1])
            i += 2
        else:
            pos.append(a[i])
            i += 1
    if len(pos) != 2:
        raise SystemExit(__doc__)
    return pathlib.Path(pos[0]).resolve(), pathlib.Path(pos[1]).resolve(), o


def srgb_to_linear(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c):
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * np.power(np.maximum(c, 0.0), 1 / 2.4) - 0.055)


def to_blender(xyz):
    """page (x, y, z) -> Blender (x, -z, y)"""
    out = np.empty_like(xyz)
    out[:, 0] = xyz[:, 0]
    out[:, 1] = -xyz[:, 2]
    out[:, 2] = xyz[:, 1]
    return out


def material(name, colour, metal, rough, image=None, emit=None):
    m = bpy.data.materials.new(name)
    nt = m.node_tree
    if nt is None:                       # before Blender 5: materials start without nodes
        m.use_nodes = True
        nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    if emit is not None:
        e = nt.nodes.new("ShaderNodeEmission")
        e.inputs["Color"].default_value = (*emit[0], 1)
        e.inputs["Strength"].default_value = emit[1]
        geo = nt.nodes.new("ShaderNodeNewGeometry")          # a lamp face gives light downwards only: its back is dark
        mix = nt.nodes.new("ShaderNodeMixShader")
        nt.links.new(geo.outputs["Backfacing"], mix.inputs[0])
        nt.links.new(e.outputs[0], mix.inputs[1])
        nt.links.new(mix.outputs[0], out.inputs[0])
        return m
    b = nt.nodes.new("ShaderNodeBsdfPrincipled")
    b.inputs["Base Color"].default_value = (*colour, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = 0.0
    m["metal"] = float(metal)
    nt.links.new(b.outputs[0], out.inputs[0])
    if image is not None:
        n = nt.nodes.new("ShaderNodeTexImage")
        n.image = image
        nt.nodes.active = n
    return m


def set_metal(real):
    for m in bpy.data.materials:
        if "metal" in m and m.node_tree:
            for n in m.node_tree.nodes:
                if n.type == "BSDF_PRINCIPLED":
                    n.inputs["Metallic"].default_value = m["metal"] if real else 0.0


def build(work, scene_json, o):
    sc = bpy.context.scene
    objs = []
    lamp_rgb = srgb_to_linear([int(scene_json["lamp_colour"][i:i + 2], 16) / 255 for i in (0, 2, 4)])
    fl = o["floor"]
    sizes = {"floor": (fl, fl), "ceiling": (fl // 2, fl // 2), "wall-w": (fl // 2, fl // 4), "wall-e": (fl // 2, fl // 4), "wall-n": (fl // 2, fl // 4), "wall-s": (fl // 2, fl // 4)}
    for e in scene_json["meshes"]:
        pos = to_blender(np.fromfile(work / e["pos"], dtype=np.float32).reshape(-1, 3))
        nor = to_blender(np.fromfile(work / e["nor"], dtype=np.float32).reshape(-1, 3))
        idx = np.fromfile(work / e["idx"], dtype=np.uint32)
        if len(pos) != e["points"] or len(idx) != e["corners"]:
            raise SystemExit("the export is damaged: " + e["name"])
        tri = idx.reshape(-1, 3)                 # joining corners can leave a triangle with a point twice: Blender must not get those
        idx = tri[(tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 2] != tri[:, 0])].ravel()
        me = bpy.data.meshes.new(e["name"])
        me.vertices.add(len(pos))
        me.loops.add(len(idx))
        me.polygons.add(len(idx) // 3)
        me.vertices.foreach_set("co", pos.ravel())
        me.loops.foreach_set("vertex_index", idx.astype(np.int32))
        me.polygons.foreach_set("loop_start", np.arange(0, len(idx), 3, dtype=np.int32))
        me.update(calc_edges=True)
        me.validate()
        if e["kind"] == "lm":
            uv = np.fromfile(work / e["uv"], dtype=np.float32).reshape(-1, 2)
            layer = me.uv_layers.new(name="uv")
            layer.data.foreach_set("uv", uv[idx].ravel())
        me.polygons.foreach_set("use_smooth", np.ones(len(idx) // 3, dtype=bool))
        ln = np.linalg.norm(nor, axis=1, keepdims=True)
        me.normals_split_custom_set_from_vertices((nor / np.where(ln == 0, 1, ln)).tolist())
        mt = e["mat"]
        col = np.asarray(mt["color"], dtype=np.float64) * e.get("albedo", 1)
        image = None
        if e["kind"] == "emit":
            mat = material(e["name"], col, 0, 0.5, emit=(lamp_rgb, o["lamp"]))
        else:
            if e["kind"] == "lm":
                w, h = sizes[e["name"]]
                image = bpy.data.images.new("lm " + e["name"], w, h, float_buffer=True, alpha=False)
            mat = material(e["name"], col, mt["metalness"], max(0.25, mt["roughness"]), image=image)
        me.materials.append(mat)
        ob = bpy.data.objects.new(e["name"], me)
        sc.collection.objects.link(ob)
        if e["kind"] == "vc":
            ca = me.color_attributes.new("bake", "FLOAT_COLOR", "POINT")
            me.color_attributes.active_color = ca
        objs.append((e, ob, image))
    return objs


def bake_one(ob):
    for x in bpy.context.scene.objects:
        x.select_set(False)
    ob.select_set(True)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.bake(type="DIFFUSE", pass_filter={"DIRECT", "INDIRECT"})


def smooth(v, idx, pos, rounds=2):
    """takes the grain out of the corner-point values: each point moves half-way to the mean of the points it shares a side with"""
    tri = idx.reshape(-1, 3).astype(np.int64)
    a = np.concatenate([tri[:, 0], tri[:, 1], tri[:, 2], tri[:, 1], tri[:, 2], tri[:, 0]])
    b = np.concatenate([tri[:, 1], tri[:, 2], tri[:, 0], tri[:, 0], tri[:, 1], tri[:, 2]])
    # a point that lies inside another thing (a leg standing in its foot plate) bakes black: it takes the value of its lit neighbours
    lum = v.mean(axis=1)
    dark = lum < 0.02 * np.percentile(lum, 75)
    for _ in range(6):
        if not dark.any():
            break
        ok = (~dark[b]).astype(np.float64)
        cnt = np.bincount(a, weights=ok, minlength=len(v))
        s = np.stack([np.bincount(a, weights=v[b, k] * ok, minlength=len(v)) for k in range(3)], axis=1)
        fill = dark & (cnt > 0)
        v[fill] = (s[fill] / cnt[fill][:, None]).astype(np.float32)
        dark = dark & ~fill
    if dark.any() and not dark.all():                    # a small part wholly inside others: the value of the nearest lit point
        lit = np.flatnonzero(~dark)
        for i in np.flatnonzero(dark):
            v[i] = v[lit[np.argmin(((pos[lit] - pos[i]) ** 2).sum(axis=1))]]
    n = np.bincount(a, minlength=len(v)).astype(np.float64)
    for _ in range(rounds):
        s = np.stack([np.bincount(a, weights=v[b, k], minlength=len(v)) for k in range(3)], axis=1)
        v = np.where(n[:, None] > 0, 0.5 * v + 0.5 * s / np.maximum(n, 1)[:, None], v).astype(np.float32)
    return v


def blur(img, sigma):
    """a soft blur that takes the grain out of a light picture (the light on a wall changes slowly)"""
    r = max(1, int(sigma * 3))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    for axis in (0, 1):
        pad = [(0, 0)] * 3
        pad[axis] = (r, r)
        p = np.pad(img, pad, mode="edge")
        img = sum(k[i] * np.take(p, np.arange(i, i + img.shape[axis]), axis=axis) for i in range(2 * r + 1))
    return img.astype(np.float32)


def save_jpg(arr, path, quality):
    """arr: h x w x 3, 0..1 linear; written as an ordinary sRGB JPG (encoded here, saved without colour management)"""
    h, w, _ = arr.shape
    img = bpy.data.images.new("out", w, h, alpha=False)
    img.colorspace_settings.name = "Non-Color"
    px = np.ones((h, w, 4), dtype=np.float32)
    px[:, :, :3] = linear_to_srgb(np.clip(arr, 0, 1))
    img.pixels.foreach_set(px.ravel())
    img.file_format = "JPEG"
    img.filepath_raw = str(path)
    img.save(quality=quality)
    bpy.data.images.remove(img)


def main():
    work, out, o = args()
    only = set(o["only"].split(","))
    out.mkdir(parents=True, exist_ok=True)
    scene_json = json.loads((work / "scene.json").read_text(encoding="utf-8"))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    cy = sc.cycles
    cy.device = "CPU"
    cy.use_adaptive_sampling = False
    cy.max_bounces = 8
    cy.diffuse_bounces = 4
    cy.glossy_bounces = 3
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.sample_clamp_indirect = 6.0
    cy.use_denoising = True
    sc.world = bpy.data.worlds.new("black")
    sc.world.color = (0, 0, 0)
    if sc.world.node_tree:
        for n in sc.world.node_tree.nodes:
            if n.type == "BACKGROUND":
                n.inputs["Strength"].default_value = 0.0
    sc.view_settings.view_transform = "Standard"
    objs = build(work, scene_json, o)
    log("scene built: %d objects, %d triangles" % (len(objs), sum(e["corners"] for e, _, _ in objs) // 3))
    info_path = out / "bake.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.exists() else {}
    info.update({"made_with": "Blender " + bpy.app.version_string + " (Cycles, CPU), tools/dairy3d_bake.py", "source": scene_json["source"],
                 "lamp_strength": o["lamp"]})
    times = info.setdefault("seconds", {})
    bk = sc.render.bake
    bk.use_clear = True

    lm_raw, vc_raw = {}, {}
    if "lm" in only:
        t = time.time()
        set_metal(False)
        bk.target = "IMAGE_TEXTURES"
        bk.margin = 8
        cy.samples = o["samples"]
        for e, ob, image in objs:
            if e["kind"] != "lm":
                continue
            t1 = time.time()
            bake_one(ob)
            w, h = image.size
            px = np.empty(w * h * 4, dtype=np.float32)
            image.pixels.foreach_get(px)
            lm_raw[e["name"]] = blur(px.reshape(h, w, 4)[:, :, :3].copy(), 1.0 if e["name"] == "floor" else 2.0)
            np.save(work / ("raw-" + e["name"] + ".npy"), lm_raw[e["name"]])
            log("light picture %-8s %d x %d  %.1f s  mean %.4f  99.9%% %.4f  max %.3f" % (e["name"], w, h, time.time() - t1, lm_raw[e["name"]].mean(), np.percentile(lm_raw[e["name"]], 99.9), lm_raw[e["name"]].max()))
        times["light_pictures"] = round(time.time() - t, 1)
    if "vc" in only:
        t = time.time()
        set_metal(False)
        bk.target = "VERTEX_COLORS"
        cy.samples = o["vc-samples"]
        cy.use_denoising = False
        for e, ob, _ in objs:
            if e["kind"] != "vc":
                continue
            bake_one(ob)
            ca = ob.data.color_attributes["bake"]
            c = np.empty(len(ca.data) * 4, dtype=np.float32)
            ca.data.foreach_get("color", c)
            vc_raw[e["name"]] = smooth(c.reshape(-1, 4)[:, :3].copy(), np.fromfile(work / e["idx"], dtype=np.uint32), np.fromfile(work / e["pos"], dtype=np.float32).reshape(-1, 3))
        np.savez(work / "raw-vc.npz", **vc_raw)
        times["corner_points"] = round(time.time() - t, 1)
        log("corner points: %d meshes, %d points, %.1f s" % (len(vc_raw), sum(len(v) for v in vc_raw.values()), times["corner_points"]))
        cy.use_denoising = True

    # one scale for every file: just above the brightest lit surface, so that a byte holds the whole range
    if "lm" not in only:
        lm_raw = {e["name"]: np.load(work / ("raw-" + e["name"] + ".npy")) for e, _, _ in objs if e["kind"] == "lm"}
    if "vc" not in only:
        z = np.load(work / "raw-vc.npz")
        vc_raw = {k: z[k] for k in z.files}
    allv = np.concatenate([v.ravel() for v in lm_raw.values()] + [v.ravel() for v in vc_raw.values()])
    scale = float(np.percentile(allv, 99.95) * 1.05)
    lum = np.concatenate([v.mean(axis=1) for v in vc_raw.values()])
    info["scale"] = scale
    info["ref"] = float(np.percentile(lum, 75))           # "open to the room": the page dims reflections below this
    info["lm"] = {}
    for name, raw in lm_raw.items():
        f = name + ".jpg"
        save_jpg(raw / scale, out / f, o["quality"])
        info["lm"][name] = {"file": f, "width": raw.shape[1], "height": raw.shape[0], "bytes": (out / f).stat().st_size}
    blob, meshes, off = [], [], 0
    for e, ob, _ in objs:
        if e["kind"] != "vc":
            continue
        v = vc_raw[e["name"]]
        if len(v) != e["points"]:
            raise SystemExit("Blender changed the number of points of " + e["name"])
        blob.append(np.round(np.sqrt(np.clip(v / scale, 0, 1)) * 255).astype(np.uint8).ravel())
        meshes.append({"name": e["name"], "points": e["points"], "offset": off})
        off += e["points"] * 3
    (out / "still-vc.bin").write_bytes(np.concatenate(blob).tobytes())
    info["vc"] = {"file": "still-vc.bin", "bytes": off, "meshes": meshes}
    log("scale %.4f  ref %.4f  still-vc.bin %d bytes" % (scale, info["ref"], off))

    if "probe" in only:
        t = time.time()
        set_metal(True)
        p = scene_json["probe"]
        cam = bpy.data.cameras.new("probe")
        cam.type = "PANO"
        cam.panorama_type = "EQUIRECTANGULAR"
        cam.clip_start = 0.05
        ob = bpy.data.objects.new("probe", cam)
        ob.location = (p[0], -p[2], p[1])
        ob.rotation_euler = (np.pi / 2, 0, -np.pi / 2)      # looks along the page's +x: then the picture needs no turn in the page
        sc.collection.objects.link(ob)
        sc.camera = ob
        sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = 1024, 512, 100
        cy.samples = o["probe-samples"]
        cy.sample_clamp_indirect = 0.0
        sc.render.image_settings.file_format = "HDR"
        sc.render.filepath = str(out / "hall-probe.hdr")
        bpy.ops.render.render(write_still=True)
        times["picture_of_the_hall"] = round(time.time() - t, 1)
        info["probe"] = {"file": "hall-probe.hdr", "position": p, "bytes": (out / "hall-probe.hdr").stat().st_size}
        log("picture of the hall: %.1f s" % times["picture_of_the_hall"])
    info["samples"] = {"light_pictures": o["samples"], "corner_points": o["vc-samples"], "picture_of_the_hall": o["probe-samples"]}
    times["whole_run"] = round(time.time() - T0, 1)
    info_path.write_text(json.dumps(info, indent=1), encoding="utf-8")
    log("done:", info_path)


main()
