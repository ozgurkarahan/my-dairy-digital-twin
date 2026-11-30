"""How the headless browser of the checks draws WebGL (the map, the 3D dairy) (#282).

Default: in software on the CPU (SwiftShader), the same on every machine, with or without a graphics card.
TWIN_TEST_GPU=1: on the machine's graphics card (ANGLE over Direct3D 11), so a laptop with a GPU stays usable
while the browser checks run. The checks compare reads and lot lists, not pixels: both modes give the same
results; only the timings differ, so the benchmark keeps a separate series for each mode (LABEL).
"""
import os

GPU = os.environ.get("TWIN_TEST_GPU", "").strip() not in ("", "0")
CHROMIUM = (["--use-gl=angle", "--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"] if GPU
            else ["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
LABEL = "chromium headless, gpu (d3d11)" if GPU else "chromium headless, swiftshader"
