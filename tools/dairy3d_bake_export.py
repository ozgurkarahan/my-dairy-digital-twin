"""Step 1 of the baked-light trial (issue 247): take the still scenery of the eye-level pasteuriser view out of the page.

    python -B tools/dairy3d_bake_export.py "http://127.0.0.1:8931/twin-dairy/stop-pasteuriser-baked.html?run=demo-A&export=1" <work folder> [name]

[name] is the stop's own name on DAIRY (default stopPasteuriserBaked), so that every baked stop uses this one tool.
The scenery is made in code by frontend/twin-dairy/stop-pasteuriser-baked.js, so the page itself is the source: it is
opened with &export=1 (it then builds the scenery and stops), and every entry of DAIRY.stopPasteuriserBaked.still is
read out: points in world metres, normals, triangles, and for the six light-picture surfaces their texture coordinates.
Written to the work folder (keep it outside the repository, about 20 MB): scene.json and one .bin per array.
Step 2 is tools/dairy3d_bake.py, run by Blender. Nothing is written to a server: the page is opened and read.
"""
import base64
import json
import pathlib
import sys


def main(argv):
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    url, work = argv[0], pathlib.Path(argv[1])
    name = argv[2] if len(argv) == 3 else "stopPasteuriserBaked"
    if not name.isidentifier():
        print("not a name: " + name)
        return 2
    stop = "DAIRY." + name
    work.mkdir(parents=True, exist_ok=True)
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="msedge", headless=False)
        try:
            page = browser.new_page(viewport={"width": 960, "height": 540})
            page.goto(url, wait_until="load")
            page.wait_for_function("window.__ready === true || !!window.__error", timeout=120000)
            err = page.evaluate("window.__error ? String(window.__error) : ''")
            if err:
                print("the page reports an error: " + err[:600])
                return 1
            n = page.evaluate(stop + ".still.length")
            scene = {"source": url, "probe": page.evaluate(stop + ".probe"),
                     "lamp_colour": "fffaf3", "meshes": []}
            points = corners = 0
            for i in range(n):
                m = page.evaluate("(i) => " + stop + ".exportMesh(i)", i)
                entry = {k: m[k] for k in ("name", "kind", "points", "corners", "albedo", "mat")}
                for key in ("pos", "nor", "idx", "uv"):
                    if m.get(key):
                        f = "%03d-%s.bin" % (i, key)
                        (work / f).write_bytes(base64.b64decode(m[key]))
                        entry[key] = f
                scene["meshes"].append(entry)
                points += m["points"]
                corners += m["corners"]
            (work / "scene.json").write_text(json.dumps(scene, indent=1), encoding="utf-8")
            kinds = {}
            for e in scene["meshes"]:
                kinds[e["kind"]] = kinds.get(e["kind"], 0) + 1
            print("saved %s: %d entries %s, %d points, %d triangles" % (work / "scene.json", n, kinds, points, corners // 3))
        finally:
            browser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
