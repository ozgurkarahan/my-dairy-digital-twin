# Libraries served with the page

The twin page (`frontend/twin.html`) draws on a real map with two libraries. They are kept here,
unchanged, so that the page takes none of its code from the internet. Downloaded once, on
16 November 2026, from unpkg.com (the npm packages' published files). `twin-helper.html` uses none.

| Library | Version | Files here | Source address | Licence |
|---|---|---|---|---|
| MapLibre GL JS | 4.7.1 | `maplibre-gl-4.7.1/maplibre-gl.js`, `maplibre-gl.css`, `LICENSE.txt` | `https://unpkg.com/maplibre-gl@4.7.1/dist/maplibre-gl.js`, `.../dist/maplibre-gl.css`, `https://unpkg.com/maplibre-gl@4.7.1/LICENSE.txt` | BSD-3-Clause (`LICENSE.txt`, and the header of the `.js`) |
| deck.gl | 9.0.41 | `deck.gl-9.0.41/dist.min.js`, `LICENSE.txt` | `https://unpkg.com/deck.gl@9.0.41/dist.min.js`, `https://unpkg.com/deck.gl@9.0.41/LICENSE` | MIT (`LICENSE.txt`) |

The page asked for `deck.gl@9.0`; on the day of the download unpkg.com answered that with 9.0.41
(a redirect), so that is the version kept and named.

## SHA-256

| File | Bytes | SHA-256 |
|---|---|---|
| `maplibre-gl-4.7.1/maplibre-gl.js` | 803086 | `be9633c4d870e26fb37f1cfe5c5a77181667114003ea16207ac7850d8da8add1` |
| `maplibre-gl-4.7.1/maplibre-gl.css` | 65534 | `576b085fdd9487a65a19215328c1e086c07ce5bf6da09b666b3806d3d008dae9` |
| `maplibre-gl-4.7.1/LICENSE.txt` | 5984 | `ee5fc05a0677eaf69601d2c7db0d9ecd6cc27c3abc1d0733bc9ed34707cf8ef2` |
| `deck.gl-9.0.41/dist.min.js` | 1246248 | `82592dceef82f5dc625eab148c99c493e6f432d9e4f15a367508c1ccd821b172` |
| `deck.gl-9.0.41/LICENSE.txt` | 1055 | `e499a2c2ba3b9faabe91fdfddf43e329439263264b7148e5548d0ec605cce9f2` |

## What still comes from the internet

Only the map's background: its style (`https://tiles.openfreemap.org/styles/liberty`, a JSON file) and
what the style names (tiles, label fonts, icons, same host). It is data, not code. Without it the
page shows the drawn chain with the dairy, its records and every panel, and says
"Map background not available".

## three.js, for the dairy in 3D

`frontend/twin-dairy.html` draws with three.js r187 (`three@0.187.0`, MIT). Unlike the two map libraries, the file kept
here is **not a published file**: it is one classic script built with esbuild from the npm package and the entry file
`three-0.187.0/entry-global.js`, which names what it holds and sets `window.THREE`: the core and eleven add-ons
(OrbitControls, MapControls, RoundedBoxGeometry, CSS2DRenderer, RoomEnvironment, BufferGeometryUtils,
GTAOPass and UnrealBloomPass for contact shadows and glow, GLTFLoader and SkeletonUtils for the
ready-made people of `frontend/models/rocketbox/`, and HDRLoader, which reads the environment pictures
of the new dairy page, `frontend/twin-dairy/`; `PMREMGenerator`, which prepares them, is part of the core).
The page loads no other code and asks nothing of the internet.

To build it again: `cd tools/three_bundle && npm install && node build.mjs` (the versions of `three` and `esbuild` are
fixed in its `package.json`; `node build.mjs --check` builds in memory and compares with the file kept here). The file
is written with CRLF line ends, as git keeps this folder. Checked on 24 November 2026: built from an earlier entry
file (six add-ons), the script gives the earlier build of that entry byte for byte (797,721 bytes, sha256
`9cd5ecfd...bbae4a`), which had CRLF line ends.

| File | Bytes | SHA-256 |
|---|---|---|
| `three-0.187.0/three-r187.global.min.js` | 891020 | `55ca118d821731221eb7635e9fde2203b3965eca6745ef6e232520a25d52c88d` |
| `three-0.187.0/entry-global.js` | 1236 | `3df1dc435c6c856e0afae8a69bf224a9157caa58e95117c4fddfefcb85cfa024` |
| `three-0.187.0/LICENSE.txt` | 1102 | `5d5dad8147523d59bc15cca838ae0bdaae7075230ec49132c551a1d18e7b3412` |

## Pictures for the new dairy in 3D (not code)

The pages of `frontend/twin-dairy/` light their steel with two environment pictures and one brushed-steel
texture. All three are CC0 (public domain), chosen by me on 24 November 2026 and downloaded that day,
unchanged. Each folder holds a `LICENSE.txt`
with the CC0 statement and the source addresses. They are pictures: nothing in them is run. `look.js` falls
back to a room made in code, and to plain steel, when a file cannot be read.

| What | Source | Licence | Files here |
|---|---|---|---|
| Environment picture, neutral studio | `https://polyhaven.com/a/studio_small_08` (file `https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/studio_small_08_1k.hdr`) | CC0 1.0 | `polyhaven/studio_small_08_1k.hdr` |
| Environment picture, bright empty hall | `https://polyhaven.com/a/empty_warehouse_01` (file `https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/empty_warehouse_01_1k.hdr`) | CC0 1.0 | `polyhaven/empty_warehouse_01_1k.hdr` |
| Brushed steel, `Metal009`, 1K JPG | `https://ambientcg.com/view?id=Metal009` (archive `https://ambientcg.com/get?file=Metal009_1K-JPG.zip`, 4,767,000 bytes, sha256 `1b1970219b40fe707e7194b28702f1a65b0d227bbea56da69dfbc8d8b5cfcb5e`) | CC0 1.0 | four of the archive's eleven files, in `ambientcg-Metal009/` |

Only the 1k environment pictures are kept: they are used for reflections and light, never shown as a
background, and at 1k the reflections on the test scene (`twin-dairy/materials.html`) are not soft. Of the
texture, `look.js` uses the roughness and normal pictures; colour and metalness are kept with them as one set.

| File | Bytes | SHA-256 |
|---|---|---|
| `polyhaven/studio_small_08_1k.hdr` | 1508872 | `f6a989f89432eb4eee3191364a9c1ceed195c4ec3544173a3c04fd96cb91d0ba` |
| `polyhaven/empty_warehouse_01_1k.hdr` | 1672140 | `9b3d611cadc32c3a0c7e084ce5611c0650293881c4a041e7fa13748fe0dc6451` |
| `polyhaven/LICENSE.txt` | 1210 | `e2759437021abbccf7473028b3a72eaddb396ab967370954a1c25382fe739fd0` |
| `ambientcg-Metal009/Metal009_1K-JPG_Color.jpg` | 616678 | `e066e240ad0eaab6a73fb0f40fa7caa94365160770331babc91de2e8ce6a986f` |
| `ambientcg-Metal009/Metal009_1K-JPG_Metalness.jpg` | 4257 | `843102638fa0a5bf897888868877efab8ccdc4cb84a48e57bdb52bfb30f5e714` |
| `ambientcg-Metal009/Metal009_1K-JPG_NormalGL.jpg` | 814572 | `45c7c88685e6b44da7e8d25e2cf6d8645d42209793ccc4354e68c16cdae15d62` |
| `ambientcg-Metal009/Metal009_1K-JPG_Roughness.jpg` | 486233 | `6d06dfe8c240d3b6f33030740110284245bd8aefb2e10e8eb0c563444d9c0c5b` |
| `ambientcg-Metal009/LICENSE.txt` | 1341 | `3c86f7efb8e8af25d3e85c69a564adc37b293b5bf49bac4939b30fb3fd6b66dc` |

## Notes on the two map libraries

The deck.gl file contains addresses of other hosts (unpkg.com, cdn.jsdelivr.net, gstatic.com) for
optional loaders the page does not use (3D tiles, compressed meshes). Measured on 16 November 2026:
with unpkg.com blocked in the browser the page loads and makes no request to any of them.

`maplibre-gl.js` ends with a line naming `maplibre-gl.js.map`. That file is not kept: a browser
asks for it only when its developer tools are open, and gets "not found".
