// One classic script: window.THREE with the core and the add-ons the 3D page uses (three.js r187, MIT).
// Built by tools/three_bundle/build.mjs.
import * as CORE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { MapControls } from 'three/addons/controls/MapControls.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { CSS2DRenderer, CSS2DObject } from 'three/addons/renderers/CSS2DRenderer.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import * as BufferGeometryUtils from 'three/addons/utils/BufferGeometryUtils.js';
import { GTAOPass } from 'three/addons/postprocessing/GTAOPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import * as SkeletonUtils from 'three/addons/utils/SkeletonUtils.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
window.THREE = Object.assign({}, CORE, { OrbitControls, MapControls, RoundedBoxGeometry, CSS2DRenderer, CSS2DObject, RoomEnvironment, BufferGeometryUtils, GTAOPass, UnrealBloomPass, GLTFLoader, SkeletonUtils, HDRLoader });
