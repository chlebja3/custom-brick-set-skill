// The red outline around selected bricks, like the outline of a part in a printed instruction booklet.
//
//   const outline = createOutline(renderer);
//   outline.setSize();                                         // after renderer.setSize / setPixelRatio
//   renderer.render(scene, camera);
//   outline.draw(scene, camera, { chosen, others, hidden });   // meshes to outline, meshes that hide them, the rest
//   outline.dispose();
//
// draw() renders a mask of the chosen meshes into a render target: red = their whole silhouette, green = the part of
// it no other brick hides. A full-screen pass then paints a solid red line just outside the visible part, with a thin
// dark halo outside it (so it reads next to red bricks), and a faint dashed line where the silhouette runs behind
// other bricks. Inner edges never show through other bricks. Both passes are clipped (scissor) to the chosen bricks'
// rectangle on screen, and the edge shader skips at once every pixel with no silhouette nearby.

import {
  Box3,
  Color,
  FrontSide,
  MeshBasicMaterial,
  ShaderMaterial,
  Vector2,
  Vector3,
  Vector4,
  WebGLRenderTarget,
} from 'three';
import { FullScreenQuad } from 'three/examples/jsm/postprocessing/Pass.js';

export const OUTLINE = {
  colour: '#e3000b',     // the red of instruction booklets
  width: 2.5,            // CSS pixels, the solid line around the visible part
  halo: 1,               // CSS pixels of dark halo outside the red line
  haloAlpha: 0.55,
  hiddenWidth: 1.5,      // CSS pixels, the dashed line where other bricks hide the part
  hiddenAlpha: 0.45,
  dash: 5,               // CSS pixels of each dash and gap
};

const MAX_RADIUS = 8;    // device pixels the shader looks around each pixel (its loop bound)

/** '#e3000b' -> [0.89, 0, 0.043]: the sRGB channels as 0..1, written to the canvas as they are. */
export function srgb(hex) {
  const value = parseInt(hex.replace('#', ''), 16);
  return [(value >> 16) & 255, (value >> 8) & 255, value & 255].map((c) => c / 255);
}

/**
 * The shader's settings for a pixel ratio: widths in device pixels, the line and its halo never wider than the shader
 * looks. `reach` is how far a pixel can be from the silhouette and still be painted.
 */
export function outlineSettings(pixelRatio, config = OUTLINE) {
  const ratio = Math.max(1, pixelRatio || 1);
  const halo = Math.min(config.halo * ratio, MAX_RADIUS - 1);
  const radius = Math.min(config.width * ratio, MAX_RADIUS - halo);
  const hiddenRadius = Math.min(config.hiddenWidth * ratio, MAX_RADIUS);
  return {
    colour: srgb(config.colour),
    radius,
    halo,
    haloAlpha: config.haloAlpha,
    hiddenRadius,
    hiddenAlpha: config.hiddenAlpha,
    dash: config.dash * ratio,
    reach: Math.max(radius + halo, hiddenRadius) + 0.5,
  };
}

const corner = new Vector3();

/**
 * The part of a width × height (CSS pixels) canvas that `box` (world space) covers on screen, widened by `margin`
 * pixels, as {x, y, width, height} with y from the bottom (as for renderer.setScissor). The whole canvas when the box
 * reaches behind the camera, null when it is off screen.
 */
export function screenRect(box, camera, width, height, margin) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (let i = 0; i < 8; i++) {
    corner.set(i & 1 ? box.max.x : box.min.x, i & 2 ? box.max.y : box.min.y, i & 4 ? box.max.z : box.min.z);
    if (corner.clone().applyMatrix4(camera.matrixWorldInverse).z > -camera.near) {
      return { x: 0, y: 0, width, height };
    }
    corner.project(camera);
    x0 = Math.min(x0, corner.x); x1 = Math.max(x1, corner.x);
    y0 = Math.min(y0, corner.y); y1 = Math.max(y1, corner.y);
  }
  const left = Math.max(0, Math.floor(((x0 + 1) / 2) * width - margin));
  const right = Math.min(width, Math.ceil(((x1 + 1) / 2) * width + margin));
  const bottom = Math.max(0, Math.floor(((y0 + 1) / 2) * height - margin));
  const top = Math.min(height, Math.ceil(((y1 + 1) / 2) * height + margin));
  if (right <= left || top <= bottom) return null;
  return { x: left, y: bottom, width: right - left, height: top - bottom };
}

const VERTEX = /* glsl */ `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = vec4(position.xy, 0.0, 1.0);
  }
`;

const FRAGMENT = /* glsl */ `
  #define MAX_RADIUS ${MAX_RADIUS}
  uniform sampler2D mask;
  uniform vec2 texel;
  uniform vec3 colour;
  uniform float radius;
  uniform float halo;
  uniform float haloAlpha;
  uniform float hiddenRadius;
  uniform float hiddenAlpha;
  uniform float dash;
  uniform float reach;
  varying vec2 vUv;

  void main() {
    vec2 here = texture2D(mask, vUv).rg;
    if (here.g > 0.99) discard;                  // inside the visible part: never a line

    // Quick test: bilinear samples two texels apart each average a 2x2 block, so together they see every texel within
    // reach. No silhouette there means nothing to paint.
    float r = ceil(reach);
    float near = 0.0;
    for (int j = 0; j <= MAX_RADIUS; j++) {
      float oy = -r + 0.5 + 2.0 * float(j);
      if (oy > r + 1.0) break;
      for (int i = 0; i <= MAX_RADIUS; i++) {
        float ox = -r + 0.5 + 2.0 * float(i);
        if (ox > r + 1.0) break;
        near = max(near, texture2D(mask, vUv + vec2(ox, oy) * texel).r);
      }
    }
    if (near < 0.001) discard;

    float seen = 1000.0;     // distance to the nearest pixel of the visible part
    float full = 1000.0;     // ... of the whole silhouette, hidden or not
    for (int y = -MAX_RADIUS; y <= MAX_RADIUS; y++) {
      for (int x = -MAX_RADIUS; x <= MAX_RADIUS; x++) {
        float d = length(vec2(float(x), float(y)));
        if (d > reach) continue;
        vec2 m = texture2D(mask, vUv + vec2(float(x), float(y)) * texel).rg;
        if (m.g > 0.5) seen = min(seen, d);
        if (m.r > 0.5) full = min(full, d);
      }
    }
    float open = 1.0 - here.g;
    float red = (1.0 - smoothstep(radius - 0.5, radius + 0.5, seen)) * open;
    float edge = (1.0 - smoothstep(radius + halo - 0.5, radius + halo + 0.5, seen)) * open;
    float dark = max(edge - red, 0.0) * haloAlpha;
    float solid = red + dark;
    float stripe = step(0.5, fract((gl_FragCoord.x + gl_FragCoord.y) / (2.0 * dash)));
    float hidden = (1.0 - smoothstep(hiddenRadius - 0.5, hiddenRadius + 0.5, full)) * (1.0 - here.r) * stripe * hiddenAlpha;
    if (max(solid, hidden) <= 0.0) discard;
    gl_FragColor = solid >= hidden ? vec4(colour * red / solid, solid) : vec4(colour, hidden);
  }
`;

function maskMaterial(colour, depthTest) {
  return new MeshBasicMaterial({ color: colour, depthTest, depthWrite: depthTest, side: FrontSide, toneMapped: false });
}

export function createOutline(renderer) {
  const target = new WebGLRenderTarget(1, 1, { samples: 4, depthBuffer: true });
  const occluder = new MeshBasicMaterial({ colorWrite: false, side: FrontSide });
  const whole = maskMaterial(0xff0000, false);           // red: the whole silhouette, hidden parts too
  const visible = maskMaterial(0xffff00, true);          // red + green: where nothing is in front
  const material = new ShaderMaterial({
    uniforms: {
      mask: { value: target.texture },
      texel: { value: new Vector2(1, 1) },
      colour: { value: new Vector3(...srgb(OUTLINE.colour)) },
      radius: { value: 1 },
      halo: { value: 1 },
      haloAlpha: { value: OUTLINE.haloAlpha },
      hiddenRadius: { value: 1 },
      hiddenAlpha: { value: OUTLINE.hiddenAlpha },
      dash: { value: 4 },
      reach: { value: 2 },
    },
    vertexShader: VERTEX,
    fragmentShader: FRAGMENT,
    transparent: true,
    depthTest: false,
    depthWrite: false,
    toneMapped: false,
  });
  const quad = new FullScreenQuad(material);
  const clearColour = new Color();
  const size = new Vector2();
  const savedScissor = new Vector4();
  const boxes = new WeakMap();          // chosen meshes -> their box in world space (the model does not move)
  let pixelRatio = 1;

  function boxOf(chosen) {
    if (!boxes.has(chosen)) {
      const box = new Box3();
      for (const mesh of chosen) box.expandByObject(mesh);
      boxes.set(chosen, box);
    }
    return boxes.get(chosen);
  }

  return {
    /** Match the mask to the renderer's drawing buffer (call after renderer.setSize or setPixelRatio). */
    setSize() {
      renderer.getDrawingBufferSize(size);
      pixelRatio = renderer.getPixelRatio();
      target.setSize(size.x, size.y);
      const settings = outlineSettings(pixelRatio);
      const u = material.uniforms;
      u.texel.value.set(1 / size.x, 1 / size.y);
      u.colour.value.set(...settings.colour);
      for (const key of ['radius', 'halo', 'haloAlpha', 'hiddenRadius', 'hiddenAlpha', 'dash', 'reach']) {
        u[key].value = settings[key];
      }
    },

    /** Paint the outline of `chosen` over what the renderer just drew. `others` may hide it; `hidden` never does. */
    draw(scene, camera, { chosen, others, hidden }) {
      if (!chosen.length) return;
      const width = size.x / pixelRatio;
      const height = size.y / pixelRatio;
      const margin = material.uniforms.reach.value / pixelRatio + 2;
      const rect = screenRect(boxOf(chosen), camera, width, height, margin);
      if (!rect) return;

      const autoClear = renderer.autoClear;
      const shadows = renderer.shadowMap.autoUpdate;
      const override = scene.overrideMaterial;
      const background = scene.background;
      const clearAlpha = renderer.getClearAlpha();
      const scissorTest = renderer.getScissorTest();
      renderer.getScissor(savedScissor);
      renderer.getClearColor(clearColour);
      renderer.autoClear = false;
      renderer.shadowMap.autoUpdate = false;
      scene.background = null;
      const was = new Map();
      for (const node of [...hidden, ...chosen, ...others]) was.set(node, node.visible);
      const show = (nodes, on) => { for (const node of nodes) node.visible = on && was.get(node); };
      const pass = (override_) => { scene.overrideMaterial = override_; renderer.render(scene, camera); };

      target.scissorTest = false;               // the whole mask is cleared: the shader reads around the rectangle
      renderer.setRenderTarget(target);
      renderer.setClearColor(0x000000, 0);
      renderer.clear(true, true, false);
      target.scissor.set(rect.x, rect.y, rect.width, rect.height).multiplyScalar(pixelRatio).round();
      target.scissorTest = true;                // a render target's scissor is its own, in its pixels
      renderer.setRenderTarget(target);
      show(hidden, false);
      show(chosen, false);
      pass(occluder);                           // the depth of every other brick
      show(others, false);
      show(chosen, true);
      pass(whole);
      pass(visible);
      for (const [node, visibleBefore] of was) node.visible = visibleBefore;

      renderer.setRenderTarget(null);
      renderer.setScissor(rect.x, rect.y, rect.width, rect.height);
      renderer.setScissorTest(true);
      quad.render(renderer);

      renderer.setScissor(savedScissor);
      renderer.setScissorTest(scissorTest);
      scene.overrideMaterial = override;
      scene.background = background;
      renderer.setClearColor(clearColour, clearAlpha);
      renderer.shadowMap.autoUpdate = shadows;
      renderer.autoClear = autoClear;
    },

    dispose() {
      target.dispose();
      for (const m of [occluder, whole, visible, material]) m.dispose();
      quad.dispose();
    },
  };
}
