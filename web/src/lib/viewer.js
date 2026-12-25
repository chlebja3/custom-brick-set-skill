// The 3D view: one packed LDraw model on a soft studio stage (three.js).
//
//   const viewer = createViewer(canvas, { background: null, shadows: true });
//   await viewer.loadLDraw('/project/studio/models/v1-abc.ldr', '/project/studio/models/v1-abc.index.json');
//   viewer.onPick((brick, { shift }) => ...);   // brick = the index entry {n, submodel, line, part, colour, ...} or null
//   viewer.setSelection([3, 17]);                // outline bricks by their index `n` in red (see outline.js)
//   viewer.frameBricks([3, 17]);                 // turn the camera's aim to those bricks and come closer
//   viewer.viewFrom([0, 0.3, 1]);                // look at the whole model from a direction (preset views)
//   const unlink = viewer.linkCamera(otherViewer);
//   await viewer.loadParts([{ url, matrix, fallback }], { refit: true });   // several packed files, each at a 4x4 (figures)
//   viewer.turnAround();                         // swing the camera half way round the model
//   viewer.setObject(group, { refit: true });    // show any three.js object instead (the box), owned by the viewer
//   viewer.redraw();                             // draw again after changing that object (an animation frame)
//   viewer.dispose();
//
// Packed files (tools/studio_pack.py) hold every part inline, so the loader never fetches the LDraw library. Printed
// parts (!TEXMAP) get their pictures from beside the packed file (texmap.js); when a picture does not load, the part
// shows plain, as a loader without textures draws it.

import {
  Box3,
  BufferGeometry,
  CanvasTexture,
  Color,
  DoubleSide,
  Float32BufferAttribute,
  DirectionalLight,
  Group,
  HemisphereLight,
  Matrix4,
  Mesh,
  MeshStandardMaterial,
  NeutralToneMapping,
  PCFShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  PMREMGenerator,
  Raycaster,
  SRGBColorSpace,
  Scene,
  ShadowMaterial,
  Sphere,
  Vector2,
  Vector3,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';
import { LDrawLoader } from 'three/examples/jsm/loaders/LDrawLoader.js';
import { LDrawConditionalLineMaterial } from 'three/examples/jsm/materials/LDrawConditionalLineMaterial.js';
import { mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import { createOutline } from './outline.js';
import { BORDER_PX, borderedUv, prepareTexmaps, textureUrl } from './texmap.js';

const VIEW_DIRECTION = [1, 0.8, 1.35];      // a three-quarter view from the front right, from above (three.js axes)
const UP = new Vector3(0, 1, 0);
const SPIN_STEP = 0.14;                                         // radians per frame of turnAround()
const CLICK_SLOP_PX = 5;

let webglChecked = null;

/** True when the browser can draw WebGL (if not, show the tab's newest still image instead). Probed once. */
export function hasWebGL() {
  if (webglChecked === null) {
    try {
      const canvas = document.createElement('canvas');
      const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
      webglChecked = Boolean(gl);
      gl?.getExtension('WEBGL_lose_context')?.loseContext();     // free the probe's context at once
    } catch {
      webglChecked = false;
    }
  }
  return webglChecked;
}

function lower(name) {
  return String(name ?? '').toLowerCase().replaceAll('\\', '/');
}

/**
 * The brick groups of a loaded model in placement order, the order of the packer's index: walk the model and its
 * submodels depth first; every other placed group is one brick (parts are not walked into).
 */
export function brickGroups(root, submodels) {
  const names = new Set([...submodels].map(lower));
  const isContainer = (group) => names.has(lower(group.userData.fileName)) ||
    (!/part/i.test(group.userData.type ?? '') && !lower(group.userData.fileName).endsWith('.dat'));
  const bricks = [];
  const walk = (group) => {
    for (const child of group.children) {
      if (!child.isGroup) continue;
      if (isContainer(child)) walk(child);
      else bricks.push(child);
    }
  };
  walk(root);
  return bricks;
}

/**
 * {name: name} for every embedded `0 FILE` of a packed model. Given to LDrawLoader.setFileMap, it stops the loader
 * from rewriting `s/x.dat` to `parts/s/x.dat` (and `48/` to `p/48/`) and then fetching a library that is not there.
 */
export function embeddedFileMap(text) {
  const map = {};
  for (const match of text.matchAll(/^0 FILE (.+?)\s*$/gm)) map[match[1]] = match[1];
  return map;
}

/** Free every geometry, material and texture below `object` once. */
export function disposeTree(object) {
  const resources = new Set();
  object.traverse((node) => {
    if (node.geometry) resources.add(node.geometry);
    for (const material of [node.material].flat()) {
      if (!material) continue;
      resources.add(material);
      for (const texture of [material.map, material.alphaMap]) if (texture) resources.add(texture);
    }
  });
  for (const resource of resources) resource.dispose();
}

/**
 * What the outline needs for the bricks numbered `ns`: their meshes (`chosen`), the meshes of every other brick, which
 * may hide them (`others`), and what is set aside while the mask is drawn (`hidden`): edge lines, and see-through
 * bricks, so a part behind clear glass keeps its solid line. Null when nothing is chosen.
 */
const clear = (mesh) => [mesh.material].flat().some((material) => material?.transparent);

export function outlineParts(bricks, ns) {
  const wanted = new Set(ns);
  const parts = { chosen: [], others: [], hidden: [] };
  for (const brick of bricks) {
    const on = wanted.has(brick.userData.brick?.n);
    brick.traverse((node) => {
      if (node.isMesh) (on ? parts.chosen : clear(node) ? parts.hidden : parts.others).push(node);
      else if (node.isLine || node.isPoints) parts.hidden.push(node);
    });
  }
  return parts.chosen.length ? parts : null;
}

async function fetchText(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url} answered ${response.status}`);
  return response.text();
}

/** Parse LDraw text with three.js's loader into a group in LDraw axes (y down). */
async function parsePlain(text, shadows) {
  const loader = new LDrawLoader();
  loader.setConditionalLineMaterial(LDrawConditionalLineMaterial);
  loader.smoothNormals = true;
  loader.setFileMap(embeddedFileMap(text));
  const group = await new Promise((resolve, reject) => loader.parse(text, resolve, reject));
  group.traverse((node) => {
    if (node.isMesh) {
      node.castShadow = shadows;
      node.receiveShadow = shadows;
    }
  });
  return group;
}

/** A picture as a texture with a transparent BORDER_PX frame: {texture, width, height}; rejects when it does not load. */
async function loadPicture(url) {
  const image = new Image();
  image.src = url;
  await image.decode();
  const canvas = document.createElement('canvas');
  canvas.width = image.naturalWidth + 2 * BORDER_PX;
  canvas.height = image.naturalHeight + 2 * BORDER_PX;
  canvas.getContext('2d').drawImage(image, BORDER_PX, BORDER_PX);
  const texture = new CanvasTexture(canvas);
  texture.colorSpace = SRGBColorSpace;
  texture.anisotropy = 4;
  return { texture, width: image.naturalWidth, height: image.naturalHeight };
}

/**
 * Meshes of printed faces (prepareTexmaps().prints) with their loaded pictures ({texture, width, height} in the same
 * order): drawn over the part's own faces (which the loader draws in the part's colour), so transparent picture pixels
 * and the picture's border show the part's colour.
 */
export function printMeshes(prints, pictures) {
  return prints.map((print, i) => {
    const { texture, width, height } = pictures[i];
    const uvs = [];
    for (let k = 0; k < print.uvs.length; k += 2) uvs.push(...borderedUv([print.uvs[k], print.uvs[k + 1]], width, height));
    let geometry = new BufferGeometry();
    geometry.setAttribute('position', new Float32BufferAttribute(print.positions, 3));
    geometry.setAttribute('uv', new Float32BufferAttribute(uvs, 2));
    geometry = mergeVertices(geometry, 1e-3);      // shared corners, so a round head or torso shades smoothly
    geometry.computeVertexNormals();
    const material = new MeshStandardMaterial({
      map: texture, transparent: true, roughness: 0.3, metalness: 0, side: DoubleSide,
      polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
    });
    const mesh = new Mesh(geometry, material);
    mesh.name = `print ${print.texture}`;
    mesh.receiveShadow = true;
    return mesh;
  });
}

/**
 * Parse a packed LDraw text into a group in LDraw axes (y down), with its prints when the pictures load (from beside
 * `url`). When one does not, the group is drawn as without textures and `userData.printsMissing` is true.
 */
async function parseLDraw(text, shadows, url) {
  const prepared = prepareTexmaps(text);
  let pictures = null;
  if (prepared.prints.length) {
    pictures = await Promise.all(prepared.prints.map((print) => loadPicture(textureUrl(print.texture, url))))
      .catch((error) => {
        console.warn(`A print of ${url} did not load; the part shows plain.`, error);
        return null;
      });
  }
  const group = await parsePlain(pictures ? prepared.text : text, shadows);
  if (pictures) group.add(...printMeshes(prepared.prints, pictures));
  group.userData.printsMissing = Boolean(prepared.prints.length && !pictures);
  return group;
}

/**
 * `view`: the direction [x, y, z] the camera looks from at the model's centre, in three.js axes (y up).
 * `fitRoom`: how far the camera stands back when it fits the model (1 = the model's bounding sphere just fills the view).
 * `fitWidth`: fit the narrower of height and width (for stages that may be taller than wide), not only the height.
 */
export function createViewer(canvas, { background = null, shadows = true, view = VIEW_DIRECTION, fitRoom = 0.9,
                                       fitWidth = false } = {}) {
  const viewDirection = new Vector3(...view).normalize();
  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: background === null });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.toneMapping = NeutralToneMapping;
  renderer.shadowMap.enabled = shadows;
  renderer.shadowMap.type = PCFShadowMap;

  const scene = new Scene();
  if (background !== null) scene.background = new Color(background);
  const pmrem = new PMREMGenerator(renderer);
  const room = new RoomEnvironment();
  const environment = pmrem.fromScene(room, 0.04).texture;
  room.dispose();
  scene.environment = environment;
  scene.environmentIntensity = 0.85;

  const camera = new PerspectiveCamera(32, 1, 1, 200000);
  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.screenSpacePanning = true;

  const key = new DirectionalLight(0xffffff, 1.5);
  key.castShadow = shadows;
  key.shadow.mapSize.set(2048, 2048);
  key.shadow.radius = 6;
  key.shadow.bias = -0.0004;
  scene.add(key, key.target, new HemisphereLight(0xffffff, 0xd9d5cc, 0.35));

  const ground = new Mesh(new PlaneGeometry(1, 1), new ShadowMaterial({ opacity: 0.16 }));
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  ground.visible = false;
  scene.add(ground);

  const holder = new Group();
  scene.add(holder);

  let model = null;
  let bricks = [];
  let pickables = [];                   // the bricks' meshes, listed once per model: a click tests only these
  let home = null;
  let dirty = true;
  let frame = 0;
  let linking = false;
  let spin = 0;
  let partsToken = 0;
  const partCache = new Map();          // url -> Promise<group>, for loadParts (groups are reused, not cloned)
  const links = new Set();
  const pickListeners = new Set();
  const outline = createOutline(renderer);
  let outlined = null;                  // outlineParts() of the selection, or null

  function render() {
    frame = requestAnimationFrame(render);
    if (spin) {
      const step = Math.sign(spin) * Math.min(Math.abs(spin), SPIN_STEP);
      const offset = camera.position.clone().sub(controls.target).applyAxisAngle(UP, step);
      camera.position.copy(controls.target).add(offset);
      spin -= step;
      dirty = true;
    }
    if (controls.update() || dirty) {
      dirty = false;
      renderer.render(scene, camera);
      if (outlined) outline.draw(scene, camera, { ...outlined, hidden: [...outlined.hidden, ground] });
    }
  }

  function resize() {
    const width = canvas.clientWidth;
    const height = canvas.clientHeight;
    if (!width || !height) return;
    renderer.setSize(width, height, false);
    outline.setSize();
    camera.aspect = width / height;
    camera.updateProjectionMatrix();
    dirty = true;
  }
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(canvas);

  controls.addEventListener('change', () => {
    dirty = true;
    if (linking) return;
    linking = true;
    for (const other of links) other._follow(camera, controls.target);
    linking = false;
  });

  function fit() {
    const box = new Box3().setFromObject(holder);
    if (box.isEmpty()) return;
    const sphere = box.getBoundingSphere(new Sphere());
    const radius = Math.max(sphere.radius, 1);
    const halfHeight = (camera.fov * Math.PI) / 360;
    const half = fitWidth ? Math.min(halfHeight, Math.atan(Math.tan(halfHeight) * camera.aspect)) : halfHeight;
    const distance = (radius / Math.sin(half)) * fitRoom;
    controls.target.copy(sphere.center);
    camera.position.copy(sphere.center).addScaledVector(viewDirection, distance);
    camera.near = distance / 100;
    camera.far = distance * 20;
    camera.updateProjectionMatrix();
    controls.minDistance = radius * 0.3;
    controls.maxDistance = distance * 4;

    ground.position.set(sphere.center.x, box.min.y - 0.5, sphere.center.z);
    ground.scale.setScalar(radius * 12);
    ground.visible = shadows;
    key.position.copy(sphere.center).add(new Vector3(-0.6, 1.6, 0.9).multiplyScalar(radius * 2));
    key.target.position.copy(sphere.center);
    const shadowCamera = key.shadow.camera;
    shadowCamera.left = shadowCamera.bottom = -radius * 1.6;
    shadowCamera.right = shadowCamera.top = radius * 1.6;
    shadowCamera.near = radius * 0.5;
    shadowCamera.far = radius * 8;
    shadowCamera.updateProjectionMatrix();

    home = { position: camera.position.clone(), target: controls.target.clone() };
    controls.update();
    dirty = true;
  }

  function dropModel() {
    outlined = null;
    if (!model) return;
    holder.remove(model);
    if (model.userData.parts) model.clear();     // loadParts groups stay cached until dispose()
    else disposeTree(model);
    model = null;
  }

  /**
   * Show one packed model, with its brick index for picking. Resolves to {bricks, index, main} (the number of pickable
   * bricks, the index when picking works, else null, and the main model's file name), or to false when a newer load started meanwhile (this one then changes nothing).
   */
  async function loadLDraw(url, indexUrl = null) {
    const token = ++partsToken;          // a newer model or figure wins over this one while it loads
    const [text, index] = await Promise.all([
      fetchText(url),
      indexUrl ? fetch(indexUrl).then((r) => (r.ok ? r.json() : null)) : null,
    ]);
    if (token !== partsToken) return false;
    const group = await parseLDraw(text, shadows, url);
    if (token !== partsToken) {
      disposeTree(group);
      return false;
    }
    group.rotation.x = Math.PI;          // LDraw's y axis points down
    dropModel();
    model = group;
    holder.add(group);

    bricks = [];
    pickables = [];
    if (index) {
      const found = brickGroups(group, index.map((entry) => entry.submodel));
      if (found.length === index.length) {
        found.forEach((brick, i) => { brick.userData.brick = index[i]; });
        bricks = found;
        for (const brick of bricks) brick.traverse((node) => { if (node.isMesh) pickables.push(node); });
      } else {
        console.warn(`The model has ${found.length} bricks but its index lists ${index.length}; clicking bricks is off.`);
      }
    }
    fit();
    return { bricks: bricks.length, index: bricks.length ? index : null, main: /^0 FILE (.+?)\s*$/m.exec(text)?.[1] ?? null };
  }

  function part(url) {
    if (!partCache.has(url)) {
      const loading = fetchText(url).then((text) => parseLDraw(text, shadows, url));
      loading.catch(() => partCache.delete(url));        // let a later call try again
      partCache.set(url, loading);
    }
    return partCache.get(url);
  }

  /**
   * Show several packed files together, each placed by a row-major 4x4 in LDraw units and axes; a part whose print
   * does not load is replaced by its `fallback` file when it has one (a plain stand-in). Parsed files are kept,
   * so switching back to a part is instant. The camera stays where the user turned it unless `refit`. When a newer
   * call (or loadLDraw) starts before this one has loaded, this one changes nothing and resolves to false.
   */
  async function loadParts(parts, { refit = false } = {}) {
    const token = ++partsToken;
    const groups = await Promise.all(parts.map(async (p) => {
      const group = await part(p.url);
      return group.userData.printsMissing && p.fallback ? part(p.fallback) : group;
    }));
    if (token !== partsToken) return false;
    const figure = new Group();
    figure.userData.parts = true;
    figure.rotation.x = Math.PI;          // LDraw's y axis points down
    groups.forEach((group, i) => {
      group.matrixAutoUpdate = false;
      group.matrix.copy(new Matrix4().set(...parts[i].matrix));
      group.matrixWorldNeedsUpdate = true;
      figure.add(group);
    });
    dropModel();
    bricks = [];
    pickables = [];
    model = figure;
    holder.add(figure);
    if (refit || !home) fit();
    dirty = true;
    return true;
  }

  /**
   * Show `object` (three.js axes, y up) in place of the model. The viewer owns it from now on and frees it when it
   * shows something else. The camera is fitted to it with `refit` (and always for the first thing shown).
   */
  function setObject(object, { refit = false } = {}) {
    ++partsToken;                        // a model still loading must not replace it
    dropModel();
    bricks = [];
    pickables = [];
    model = object;
    holder.add(object);
    if (refit || !home) fit();
    dirty = true;
  }

  function turnAround() {
    spin += Math.PI;
  }

  /** Outline the bricks numbered `ns` (their faces keep their colours); [] clears the outline. */
  function setSelection(ns) {
    outlined = outlineParts(bricks, ns);
    dirty = true;
  }

  /**
   * Aim the camera at the bricks numbered `ns` from where it looks now, and come closer when they are small in the
   * view (never further away than now). Linked cameras follow.
   */
  function frameBricks(ns) {
    const wanted = new Set(ns);
    const box = new Box3();
    for (const brick of bricks) if (wanted.has(brick.userData.brick.n)) box.expandByObject(brick);
    if (box.isEmpty() || !home) return;
    spin = 0;
    const sphere = box.getBoundingSphere(new Sphere());
    const offset = camera.position.clone().sub(controls.target);
    const now = offset.length();
    const room = (Math.max(sphere.radius, 1) / Math.sin((camera.fov * Math.PI) / 360)) * 3;
    const homeDistance = home.position.distanceTo(home.target);
    const distance = Math.min(now, Math.max(room, homeDistance * 0.45));
    controls.target.copy(sphere.center);
    camera.position.copy(sphere.center).addScaledVector(offset.normalize(), distance);
    controls.update();
    dirty = true;
  }

  const raycaster = new Raycaster();
  let down = null;
  function onPointerDown(event) {
    down = { x: event.clientX, y: event.clientY };
  }
  // Picking runs on a click only (never on pointer moves), against the meshes listed at load time.
  function onPointerUp(event) {
    if (!down || !pickListeners.size) return;
    const moved = Math.hypot(event.clientX - down.x, event.clientY - down.y);
    down = null;
    if (moved > CLICK_SLOP_PX) return;
    const rect = canvas.getBoundingClientRect();
    const pointer = new Vector2(((event.clientX - rect.left) / rect.width) * 2 - 1,
                                -((event.clientY - rect.top) / rect.height) * 2 + 1);
    raycaster.setFromCamera(pointer, camera);
    let brick = null;
    const hit = pickables.length ? raycaster.intersectObjects(pickables, false)[0] : null;
    for (let node = hit?.object; node && !brick; node = node.parent) brick = node.userData.brick ?? null;
    for (const listener of pickListeners) listener(brick, { shift: event.shiftKey });
  }
  canvas.addEventListener('pointerdown', onPointerDown);
  canvas.addEventListener('pointerup', onPointerUp);

  function onPick(callback) {
    pickListeners.add(callback);
    return () => pickListeners.delete(callback);
  }

  /** Back to the first view, fitted again to the stage as it is now (it may have changed size since loading). */
  function goHome() {
    spin = 0;
    if (home) fit();
  }

  /** Look at the whole model from `direction` ([x, y, z], three.js axes), as far away as the fitted view. */
  function viewFrom(direction) {
    spin = 0;
    if (!home) return;
    const distance = home.position.distanceTo(home.target);
    camera.position.copy(home.target).addScaledVector(new Vector3(...direction).normalize(), distance);
    controls.target.copy(home.target);
    controls.update();
    dirty = true;
  }

  const viewer = {
    loadLDraw,
    viewFrom,
    loadParts,
    setObject,
    redraw() { dirty = true; },
    turnAround,
    setSelection,
    frameBricks,
    onPick,
    resetView: goHome,
    linkCamera(other) {
      links.add(other);
      other._links.add(viewer);
      other._follow(camera, controls.target);
      return () => {
        links.delete(other);
        other._links.delete(viewer);
      };
    },
    dispose() {
      cancelAnimationFrame(frame);
      resizeObserver.disconnect();
      canvas.removeEventListener('pointerdown', onPointerDown);
      canvas.removeEventListener('pointerup', onPointerUp);
      for (const other of links) other._links.delete(viewer);
      controls.dispose();
      dropModel();
      disposeTree(scene);
      for (const loading of partCache.values()) loading.then(disposeTree, () => {});
      partCache.clear();
      outline.dispose();
      environment.dispose();
      pmrem.dispose();
      renderer.dispose();
      renderer.forceContextLoss();       // tab switches remount viewers; never pile up live contexts
    },
    _links: links,
    _follow(otherCamera, target) {
      if (linking) return;
      linking = true;
      camera.position.copy(otherCamera.position);
      controls.target.copy(target);
      controls.update();
      linking = false;
      dirty = true;
    },
  };

  resize();
  render();
  return viewer;
}
