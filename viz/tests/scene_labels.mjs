// The labels of the 3D scenes as the page places them in a window, without WebGL
// (run by test_scenes.py):
//   node scene_labels.mjs < [{"scene": ..., "view": ..., "size": [width, height], "frame": ...}, ...]
//
// It builds the real scenes on a canvas that only records what is written on it, sends
// them the frame, and looks through the camera that app.js uses. Prints one JSON object
// per job: for each label its lines (text, color, the pixels it takes) and its box on
// the screen, and for each lamp (a mesh whose name ends in " lamp") its color, its center
// on the screen, and if a vessel's contents hide it.
import { readFileSync } from 'node:fs';
import { registerHooks } from 'node:module';

const WEB = new URL('../cherrymountain_viz/web/', import.meta.url);
// A letter is this wide in em, near DejaVu Sans: the widest of the usual system fonts.
const LETTER_EM = 0.55;

registerHooks({ // the page's import map
  resolve: (name, context, next) => next(name === 'three' ? new URL('vendor/three/three.module.js', WEB).href : name, context),
});
globalThis.document = {
  createElement: () => {
    const c = { width: 0, height: 0 };
    const letter = () => LETTER_EM * Number(/(\d+)px/.exec(ctx.font)[1]);
    const ctx = {
      font: '',
      clearRect: () => { c.box = null; c.lines = []; },
      fillRect: (x, y, w) => { c.box = [x, x + w]; },
      fillText: (text, x) => c.lines.push({ text, color: ctx.fillStyle, px: letter() / LETTER_EM, x: [x, x + ctx.measureText(text).width] }),
      measureText: (text) => ({ width: text.length * letter() }),
      createRadialGradient: () => ({ addColorStop() {} }),
    };
    c.getContext = () => ctx;
    return c;
  },
};

const THREE = await import('three');
const { buildCellar } = await import(new URL('scenes/cellar.js', WEB));
const { fitView } = await import(new URL('scenes/common.js', WEB));
const { buildPower } = await import(new URL('scenes/power.js', WEB));

function labels({ scene: name, view, size: [width, height], frame }) {
  const world = name === 'power' ? buildPower() : buildCellar();
  world.setDetail?.(name);
  world.apply(frame, view);
  world.tick(0.1, 0);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 300);
  fitView(camera, width, height);
  camera.position.set(...world.cameras[name].pos);
  camera.lookAt(...world.cameras[name].target);
  camera.updateMatrixWorld();
  world.scene.updateMatrixWorld();
  const found = [];
  world.scene.traverseVisible((o) => {
    const c = o.isSprite && o.material.map.image;
    if (!c || !c.lines) return;
    const at = o.getWorldPosition(new THREE.Vector3()).applyMatrix4(camera.matrixWorldInverse);
    // Pixels for each metre there; a screen-sized label is the same at any distance.
    const zoom = (camera.projectionMatrix.elements[5] * height) / 2 / (o.material.sizeAttenuation ? -at.z : 1);
    at.applyMatrix4(camera.projectionMatrix);
    const [x, y] = [(1 + at.x) * (width / 2), (1 - at.y) * (height / 2)];
    const px = (o.scale.x * zoom) / c.width;
    const across = (u) => x + (u - c.width / 2) * px;
    found.push({
      lines: c.lines.map((l) => ({ text: l.text, color: l.color, px: l.px * px, x: l.x.map(across) })),
      x: c.box.map(across),
      y: [y - (o.scale.y * zoom) / 2, y + (o.scale.y * zoom) / 2],
    });
  });
  const lamps = [];
  const ray = new THREE.Raycaster();
  ray.camera = camera; // a sprite asks for it
  world.scene.traverseVisible((o) => {
    if (!o.isMesh || !o.name.endsWith(' lamp')) return;
    const at = o.getWorldPosition(new THREE.Vector3());
    ray.set(camera.position, at.clone().sub(camera.position).normalize());
    ray.far = camera.position.distanceTo(at) - 0.3;
    const solid = ray.intersectObjects(world.scene.children, true)
      .some(({ object: x }) => x.isMesh && x.visible && x.material.opacity === 1);
    at.project(camera);
    lamps.push({
      name: o.name, color: `#${o.material.color.getHexString()}`, hidden: solid,
      x: (1 + at.x) * (width / 2), y: (1 - at.y) * (height / 2),
    });
  });
  return { labels: found, lamps };
}

console.log(JSON.stringify(JSON.parse(readFileSync(0, 'utf8')).map(labels)));
