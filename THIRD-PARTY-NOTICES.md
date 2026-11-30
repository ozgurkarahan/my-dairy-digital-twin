# Third-party notices

The code and the documents of My Dairy Digital Twin are under the MIT licence ([LICENSE](LICENSE)).
The components and data listed here come from others and keep their own terms. Their authors do not
endorse this project. Licence metadata was read from the files themselves, from PyPI and from the
providers' own pages in November 2026.

## 1. Libraries served with the pages (`frontend/vendor/`)

Kept unchanged, each with its licence text beside it. Details and SHA-256: [frontend/vendor/README.md](frontend/vendor/README.md).

| Component | Version | Files | Licence | Copyright |
|---|---|---|---|---|
| MapLibre GL JS | 4.7.1 | `frontend/vendor/maplibre-gl-4.7.1/` | BSD-3-Clause (`LICENSE.txt`), including code from mapbox-gl-js v1.13 and earlier under BSD-3-Clause | Copyright (c) 2023, MapLibre contributors; Copyright (c) 2020, Mapbox |
| deck.gl | 9.0.41 | `frontend/vendor/deck.gl-9.0.41/` | MIT (`LICENSE.txt`) | Copyright Vis.gl contributors |
| three.js | r187 (npm package `three` 0.187.0) | `frontend/vendor/three-0.187.0/` | MIT (`LICENSE.txt`) | Copyright © 2010-2026 three.js authors |

The three.js file is one script bundled from the npm package by `tools/three_bundle/` with esbuild
0.28.2 (MIT, Copyright (c) 2020 Evan Wallace); esbuild itself is not shipped.

## 2. 3D models, environment pictures and textures

| Component | Files | Licence | Source |
|---|---|---|---|
| Microsoft Rocketbox avatars and animations (three avatars, six pose clips, their pictures) | `frontend/models/rocketbox/` | MIT (`LICENSE.md` there), Copyright (c) 2020 Microsoft | <https://github.com/microsoft/Microsoft-Rocketbox>. Converted from FBX to GLB, clips cut, pictures reduced to 1024 px, one picture lightened: [frontend/models/rocketbox/README.md](frontend/models/rocketbox/README.md) |
| Poly Haven environment pictures `studio_small_08` and `empty_warehouse_01` (1k HDR) | `frontend/vendor/polyhaven/` | CC0 1.0 (`LICENSE.txt` there) | <https://polyhaven.com/license>; unchanged |
| ambientCG material `Metal009` (1K JPG, four of its files) | `frontend/vendor/ambientcg-Metal009/` | CC0 1.0 (`LICENSE.txt` there) | <https://docs.ambientcg.com/license/>; unchanged |

## 3. Map, roads and places

- **Map style and tiles: OpenFreeMap** (<https://openfreemap.org>), style `liberty` on
  `tiles.openfreemap.org`. The browser fetches them at run time; they are not shipped. The public
  instance is free, provided as is, without warranty, and may be discontinued
  ([Terms of Service](https://openfreemap.org/tos/)). Attribution, which MapLibre shows from the style:
  "OpenFreeMap © OpenMapTiles Data from OpenStreetMap". The label fonts and icons of the map come from
  the same host; no font file is shipped in this repository.
- **OpenStreetMap data:** © OpenStreetMap contributors, available under the Open Database License
  (ODbL) 1.0 (<https://www.openstreetmap.org/copyright>).
- **Road lines:** `frontend/data/geo-routes.js`, `frontend/data/twin-routes.js`, `deck/data/geo-routes.js`,
  `deck/sim/geo-legs.json`, and the road distances and times in `backend/twin/twin_assumptions.json`,
  were fetched from the public OSRM demo server (`router.project-osrm.org`, supported by FOSSGIS) when
  the files were built, then simplified. The server's usage policy allows reasonable, non-commercial use
  at no more than one request per second, with no guarantee
  (<https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server>). The pages never call it. These
  lines are derived from OpenStreetMap data and are made available under the ODbL 1.0, not under this
  repository's MIT licence.
- **Village names and centres:** the villages of `backend/twin/twin_assumptions.json`
  (`farms.villages`, retrieved on 15 November 2026), and the places, addresses and farmstead positions
  of `frontend/data/geo-places.js`, come from OpenStreetMap through Nominatim
  (<https://nominatim.openstreetmap.org>; usage policy:
  <https://operations.osmfoundation.org/policies/nominatim/>). © OpenStreetMap contributors, ODbL 1.0.
  The farms placed there, their names, herds and records, are invented.
- **Coastlines:** `frontend/data/denmark-outline.js`, from Natural Earth 1:10m, clipped and simplified;
  public domain (<https://www.naturalearthdata.com/about/terms-of-use/>).

## 4. Python packages

Not shipped: you install them from the requirements files.

| Package | Requirements file | Licence |
|---|---|---|
| `mcp` | `requirements.txt` | MIT |
| `jsonschema` | `requirements.txt`, `requirements-agents.txt` | MIT |
| `github-copilot-sdk` 1.0.31 | `requirements-agents.txt` | MIT |
| `playwright` | `requirements-dev.txt` | Apache-2.0 |
| `python-docx` | `requirements-dev.txt` | MIT |
| `pypdf` | `requirements-dev.txt` | BSD-3-Clause |
| `pillow` | `requirements-dev.txt` | MIT-CMU |
| `ruff` | `requirements-dev.txt` | MIT |

- `github-copilot-sdk` downloads the GitHub Copilot CLI runtime at first use. The runtime is not part
  of this repository and comes with its own terms.
- `python -m playwright install chromium` downloads a browser that comes with its own licences.
- The Teams door also uses the Microsoft 365 Agents SDK for Python
  (`microsoft-agents-hosting-core`, `microsoft-agents-hosting-aiohttp`,
  `microsoft-agents-authentication-msal`, `microsoft-agents-activity`: MIT),
  `microsoft-agents-a365-notifications` (MIT) and `aiohttp` (Apache-2.0 and MIT). They are listed,
  with the versions tested, in `requirements-doors.txt`.

## 5. Microsoft product icons in the drawings

The architecture drawings (`docs/assets/*.svg` and `docs/assets/*.png`) embed unmodified official
Microsoft product icons, each next to the product's name, from Microsoft's icon packs: Azure
Architecture Icons, Microsoft Fabric icons, Dynamics 365 icons, Power Platform icons, Microsoft Entra
architecture icons and Microsoft 365 architecture icons. They are used under Microsoft's terms for
architecture diagrams and documentation, which each pack's page states; in the words of the Azure pack's
page (<https://learn.microsoft.com/azure/architecture/icons/>): "Microsoft permits the use of these icons
in architectural diagrams, training materials, or documentation. You can copy, distribute, and display
the icons only for the permitted use unless granted explicit permission by Microsoft. Microsoft reserves
all other rights." The separate icon files are not distributed in this repository. Products without an
official icon, and systems that are not Microsoft products, are drawn with generic glyphs from Fluent UI
System Icons (<https://github.com/microsoft/fluentui-system-icons>), MIT, Copyright (c) 2020 Microsoft
Corporation, each with its name.

## 6. Trademarks

Microsoft, Azure, Microsoft Fabric, Microsoft Foundry, Microsoft Teams, Microsoft 365, Microsoft 365
Copilot, Dynamics 365, Microsoft Entra, Power Platform, GitHub and GitHub Copilot are trademarks of the
Microsoft group of companies. SAP, GS1, OpenStreetMap and the other names used in this repository are
trademarks of their owners. This is a personal open-source sample: it is not affiliated with,
sponsored by or endorsed by Microsoft, GitHub or any other owner named here.
