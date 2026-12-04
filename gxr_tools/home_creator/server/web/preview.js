import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const DEFAULT_VIEW = {
  position: new THREE.Vector3(0, 0, 0.4),
  target: new THREE.Vector3(0, 0, 0),
};

const state = {
  renderer: null,
  canvas: null,
  stage: null,
  observer: null,
  scene: null,
  camera: null,
  controls: null,
  clock: null,
  raf: 0,
  token: 0,
  panoMesh: null,
};

function ensureRenderer() {
  if (state.renderer) return true;
  try {
    const renderer = new THREE.WebGLRenderer({
      antialias: true,
      alpha: false,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.domElement.className = "preview-canvas";
    state.renderer = renderer;
    state.canvas = renderer.domElement;
    state.clock = new THREE.Clock();
    return true;
  } catch (error) {
    console.warn("creator preview: WebGL unavailable", error);
    return false;
  }
}

function disposeMaterial(material) {
  if (!material) return;
  for (const value of Object.values(material)) {
    if (value && value.isTexture) value.dispose();
  }
  material.dispose();
}

function disposeObject(object) {
  if (!object) return;
  object.traverse(child => {
    if (child.geometry) child.geometry.dispose();
    const materials = Array.isArray(child.material)
      ? child.material
      : child.material
        ? [child.material]
        : [];
    materials.forEach(disposeMaterial);
  });
}

function clearScene() {
  if (state.raf) {
    cancelAnimationFrame(state.raf);
    state.raf = 0;
  }
  state.controls?.dispose();
  state.controls = null;
  state.panoMesh = null;
  if (state.scene) {
    disposeObject(state.scene);
    state.scene = null;
  }
  state.camera = null;
  if (state.renderer && state.canvas) {
    state.renderer.setClearColor(0x05080c, 1);
    state.renderer.clear();
  }
}

function resize() {
  if (!state.renderer || !state.stage) return;
  const width = Math.max(1, state.stage.clientWidth);
  const height = Math.max(1, state.stage.clientHeight);
  state.renderer.setSize(width, height, false);
  if (state.camera) {
    state.camera.aspect = width / height;
    state.camera.updateProjectionMatrix();
  }
}

function frame() {
  state.raf = 0;
  if (!state.renderer || !state.scene || !state.camera) return;
  const delta = state.clock ? state.clock.getDelta() : 0;
  state.controls?.update(delta);
  state.renderer.render(state.scene, state.camera);
  state.raf = requestAnimationFrame(frame);
}

function startLoop() {
  if (!state.raf) {
    if (state.clock) state.clock.getDelta();
    state.raf = requestAnimationFrame(frame);
  }
}

function beginScene(fov, position, target) {
  clearScene();
  state.scene = new THREE.Scene();
  state.scene.background = new THREE.Color(0x05080c);
  const width = state.stage ? Math.max(1, state.stage.clientWidth) : 1;
  const height = state.stage ? Math.max(1, state.stage.clientHeight) : 1;
  state.camera = new THREE.PerspectiveCamera(fov, width / height, 0.01, 500);
  state.camera.position.copy(position);
  state.controls = new OrbitControls(state.camera, state.canvas);
  state.controls.target.copy(target);
  state.controls.enableDamping = true;
  state.controls.dampingFactor = 0.08;
  state.controls.screenSpacePanning = true;
  state.controls.update();
}

function attach(stage) {
  if (!ensureRenderer() || !stage) return false;
  if (state.stage !== stage) {
    if (state.observer) state.observer.disconnect();
    state.stage = stage;
    state.observer = new ResizeObserver(() => resize());
    state.observer.observe(stage);
  }
  if (state.canvas.parentElement !== stage) {
    stage.appendChild(state.canvas);
  }
  resize();
  return true;
}

function detach() {
  if (state.canvas && state.canvas.parentElement) {
    state.canvas.parentElement.removeChild(state.canvas);
  }
  if (state.observer) {
    state.observer.disconnect();
    state.observer = null;
  }
  state.stage = null;
}

function panoramaYaw(yaw) {
  return THREE.MathUtils.degToRad(Number(yaw) || 0) - Math.PI / 2;
}

async function showPanorama(url, yaw) {
  if (!ensureRenderer()) return false;
  const token = ++state.token;
  const texture = await new THREE.TextureLoader().loadAsync(url);
  if (token !== state.token) {
    texture.dispose();
    return false;
  }
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = Math.min(8, state.renderer.capabilities.getMaxAnisotropy());
  beginScene(74, DEFAULT_VIEW.position, DEFAULT_VIEW.target);
  state.renderer.toneMapping = THREE.NoToneMapping;
  const geometry = new THREE.SphereGeometry(100, 96, 64);
  geometry.scale(-1, 1, 1);
  const material = new THREE.MeshBasicMaterial({ map: texture });
  const sphere = new THREE.Mesh(geometry, material);
  sphere.rotation.y = panoramaYaw(yaw);
  state.scene.add(sphere);
  state.panoMesh = sphere;
  state.controls.enableZoom = false;
  state.controls.enablePan = false;
  state.controls.rotateSpeed = -0.32;
  state.controls.minPolarAngle = 0.12;
  state.controls.maxPolarAngle = Math.PI - 0.12;
  state.controls.update();
  startLoop();
  return true;
}

function setPanoramaYaw(yaw) {
  if (state.panoMesh) {
    state.panoMesh.rotation.y = panoramaYaw(yaw);
  }
}

function resetPanoramaView() {
  if (!state.camera || !state.controls) return;
  state.camera.position.copy(DEFAULT_VIEW.position);
  state.controls.target.copy(DEFAULT_VIEW.target);
  state.controls.update();
}

function stop() {
  state.token += 1;
  clearScene();
}

window.GXRCreatorPreview = {
  attach,
  detach,
  showPanorama,
  setPanoramaYaw,
  resetPanoramaView,
  stop,
  get available() {
    return ensureRenderer();
  },
};
window.dispatchEvent(new Event("gxr-preview-ready"));
