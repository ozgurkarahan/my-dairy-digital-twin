/* Builds the one classic script the 3D page loads: window.THREE with the core and the add-ons named in
   frontend/vendor/three-0.187.0/entry-global.js (three.js r187, MIT).
     cd tools/three_bundle && npm install && node build.mjs            writes the file and prints its size and SHA-256
     node build.mjs --check                                             builds in memory and compares with the file kept
   The file is written with CRLF line ends, as git keeps the vendor folder; the checksum in
   frontend/vendor/README.md is of that file. */
import { build } from 'esbuild';
import { createHash } from 'node:crypto';
import { copyFileSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const vendor = join(here, '..', '..', 'frontend', 'vendor', 'three-0.187.0');
const out = join(vendor, 'three-r187.global.min.js');
/* the entry is copied beside this script for the build, so that esbuild resolves three from this folder's node_modules
   and reads this folder's package.json ("type": "commonjs", as in the folder of the first build: with it the output of
   the first entry file is the same, byte for byte, as the file first kept, sha256 9cd5ecfd...) */
const tmp = join(here, '.entry-global.js');
copyFileSync(join(vendor, 'entry-global.js'), tmp);
let r;
try { r = await build({ entryPoints: [tmp], bundle: true, minify: true, format: 'iife', write: false, logLevel: 'error' }); } finally { rmSync(tmp, { force: true }); }
const text = Buffer.from(r.outputFiles[0].contents).toString('utf8').replace(/\r?\n/g, '\r\n');
const bytes = Buffer.from(text, 'utf8');
const sha = (b) => createHash('sha256').update(b).digest('hex');
if (process.argv.includes('--check')) {
  const kept = readFileSync(out);
  const same = sha(kept) === sha(bytes);
  console.log((same ? 'same' : 'DIFFERENT') + ': built ' + bytes.length + ' bytes ' + sha(bytes) + ', kept ' + kept.length + ' bytes ' + sha(kept));
  process.exit(same ? 0 : 1);
}
writeFileSync(out, bytes);
console.log(out + ': ' + bytes.length + ' bytes, sha256 ' + sha(bytes));
