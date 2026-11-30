/* Makes the people of the 3D page from the Microsoft Rocketbox files (MIT, github.com/microsoft/Microsoft-Rocketbox):
   three avatars and six pose clips, read as FBX and written as GLB into frontend/models/rocketbox/.
     cd tools/three_bundle && npm install && node people.mjs <folder with the FBX files>
   An avatar keeps its mesh, its skeleton and the names of its materials; the pictures stay beside it as JPG and PNG and
   are set by the page (frontend/twin-dairy/stop-kit.js). The mesh is turned upright and given an index. poses.glb holds one
   skeleton and the six clips, each cut to the stretch the page plays (from its start second, at most 8 s, 15 keys a second), with the
   walk across the floor taken out so that a figure stays on its spot. */
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

/* the loader and the exporter expect a browser: the little they touch */
globalThis.self = globalThis; globalThis.window = globalThis;
globalThis.document = { createElementNS: () => ({ addEventListener() {}, removeEventListener() {}, style: {} }), createElement: () => ({ getContext: () => null, style: {} }) };
globalThis.FileReader = class { readAsArrayBuffer(b) { b.arrayBuffer().then((r) => { this.result = r; this.onloadend && this.onloadend(); }); } readAsDataURL(b) { b.arrayBuffer().then((r) => { this.result = 'data:' + b.type + ';base64,' + Buffer.from(r).toString('base64'); this.onloadend && this.onloadend(); }); } };
const T = await import('three');
const { FBXLoader } = await import('three/addons/loaders/FBXLoader.js');
const { GLTFExporter } = await import('three/addons/exporters/GLTFExporter.js');
const { mergeVertices } = await import('three/addons/utils/BufferGeometryUtils.js');

const here = dirname(fileURLToPath(import.meta.url));
const src = process.argv[2];
if (!src) { console.error('usage: node people.mjs <folder with the Rocketbox FBX files>'); process.exit(2); }
const out = join(here, '..', '..', 'frontend', 'models', 'rocketbox');
mkdirSync(out, { recursive: true });
const read = (f) => { const b = readFileSync(join(src, f)); return new FBXLoader().parse(b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength), ''); };
const glb = (scene, animations) => new Promise((ok, no) => new GLTFExporter().parse(scene, (r) => ok(Buffer.from(r)), no, { binary: true, animations: animations || [], onlyVisible: false }));
const strip = (o) => { for (const c of [...o.children]) if (!c.isBone && !c.isSkinnedMesh) o.remove(c); };

/* ---------- avatars ---------- */
for (const name of ['Chef_Female_01', 'Medical_Male_01', 'Medical_Female_01']) {
  const o = read(name + '.fbx'); strip(o); o.name = name; o.animations = [];
  o.updateMatrixWorld(true);
  o.traverse((c) => {
    if (!c.isSkinnedMesh) return;
    const g = c.geometry; g.deleteAttribute('color'); g.applyMatrix4(c.bindMatrix);
    const groups = g.groups.map((x) => ({ ...x })); c.geometry = mergeVertices(g, 1e-5); c.geometry.groups = groups;
    c.position.set(0, 0, 0); c.quaternion.identity(); c.scale.set(1, 1, 1); c.updateMatrix(); c.bindMatrix.identity(); c.bindMatrixInverse.identity();
    const old = Array.isArray(c.material) ? c.material : [c.material];
    c.material = old.map((m) => new T.MeshStandardMaterial({ name: m.name, color: '#ffffff', roughness: 0.8, metalness: 0 }));
  });
  const b = await glb(o); writeFileSync(join(out, name + '.glb'), b); console.log(name + '.glb: ' + b.length + ' bytes');
}

/* ---------- poses: [file, the second the page starts at, seconds kept] ---------- */
const POSES = [['m_idle_look_around_01', 1.0, 8], ['f_walk_neutral', 0.35, 0], ['f_documents_idle', 3.0, 8], ['m_gestic_talk_neutral_01', 2.0, 8], ['f_idle_neutral_01', 0.5, 8], ['m_idle_neutral_01', 0.5, 8]];
const FPS = 15; let rig = null; const clips = [];
for (const [name, t0, keep] of POSES) {
  const o = read(name + '.fbx'); const clip = o.animations[0];
  if (!rig) { strip(o); o.name = 'poses'; rig = o; }
  const len = Math.max(0, Math.min(keep, clip.duration - t0 - 0.2)), n = Math.max(1, Math.round(len * FPS)), tracks = [];
  for (const tr of clip.tracks) {
    const kind = tr.name.split('.').pop(); if (kind === 'scale' || !rig.getObjectByName(tr.name.slice(0, tr.name.lastIndexOf('.')))) continue;
    const size = tr.getValueSize(), ip = tr.createInterpolant(), times = new Float32Array(n + 1), values = new Float32Array((n + 1) * size);
    for (let i = 0; i <= n; i++) { times[i] = len ? (i / n) * len : i * 0.1; values.set(ip.evaluate(t0 + (len ? (i / n) * len : 0)), i * size); }
    /* the figure stays on its spot: the root's travel across the floor is taken out, its bob is kept */
    if (tr.name === 'Bip01.position') for (let i = 1; i <= n; i++) { values[i * 3] = values[0]; values[i * 3 + 2] = values[2]; }
    /* a bone that keeps its length in the clip needs one key, not one per frame */
    if (kind === 'position') { let d = 0; for (let i = 3; i < values.length; i++) d = Math.max(d, Math.abs(values[i] - values[i % 3])); if (d < 0.02) for (let i = 3; i < values.length; i++) values[i] = values[i % 3]; }
    const nt = kind === 'quaternion' ? new T.QuaternionKeyframeTrack(tr.name, times, values) : new T.VectorKeyframeTrack(tr.name, times, values);
    nt.optimize(); tracks.push(nt);
  }
  clips.push(new T.AnimationClip(name, len || 0.1, tracks));
  console.log(name + ': ' + clip.duration.toFixed(2) + ' s read, ' + (len || 0.1).toFixed(2) + ' s kept, ' + tracks.length + ' tracks');
}
const b = await glb(rig, clips); writeFileSync(join(out, 'poses.glb'), b); console.log('poses.glb: ' + b.length + ' bytes');
