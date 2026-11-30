# frontend

The twin's pages.

- `twin.html`: the twin screen. It holds the markup and loads three files split out of it verbatim: `twin.css` (its styles), `twin-map.js` (the map ground) and `twin-page.js` (the rest of the page, one closure). `twin-agents.js` and `twin-decisions.js` are the agents' parts and the decisions.
- `src/twin-page/`: the source of `twin-page.js`, 17 fragments (`NN-name.js`, cut on its section markers) that `python -B tools/page_build.py` joins byte for byte into `twin-page.js`; edit them, not the generated file.
- `twin-helper.html`: the helper page (lab e-mail intake, runs).
- The old 3D page (`twin-3d.html`, `twin-3d.css`, `twin-3d/`) was deleted on 26 November 2026. The dairy in 3D is `twin-dairy.html` and `twin-dairy/`; fragment `75-view-3d.js` of the twin opens it from the 2D | 3D switch.
- `data/`: copies of five data scripts the pages load (`chain.js`, `denmark-outline.js`, `geo-places.js`, `geo-routes.js`, `map-icons.js`), and `twin-routes.js`, the twin's own file: the collection rounds and the five newer customers on real roads (made once by a route script that is not part of this repository).
- `models/rocketbox/`: the people of the 3D page, Microsoft Rocketbox avatars and poses (MIT licence, `LICENSE.md` beside them; `README.md` there says what each file is and how it was made).
- `vendor/`: the two map libraries the twin screen uses (MapLibre GL JS 4.7.1, deck.gl 9.0.41), unchanged copies with their licences, and three.js r187 for the 3D page, as one file built from its npm package; see `vendor/README.md`. The pages take no code from the internet. Only the map's background (style and tiles, `tiles.openfreemap.org`) does; without it the screen shows the drawn chain and says "Map background not available".

The twin server serves this folder only. Open `http://127.0.0.1:8766/twin.html` after starting `python -B backend/twin/twin_server.py --port 8766`.
