// galaxy.js — the interactive 3D "learning galaxy" (Three.js).
// Renders an animated nebula/starfield background plus one glowing node per topic,
// arranged on tilted orbital rings. Hover highlights a node; clicking selects it.
// Node brightness reflects the learner's progress in that topic.
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

let renderer, scene, camera, controls, raycaster, pointer;
let galaxy, core, coreLight, stars, nebula;
let nodes = [];            // { topic, mesh, glow, labelEl, ring }
let labelLayer;
let onSelect = () => {};
let hovered = null;
let running = false;
let accent = new THREE.Color("#6be3d0");
let accent2 = new THREE.Color("#8b9cff");
const tmpV = new THREE.Vector3();

// Escape for HTML text context. Topic content is server-controlled today, but
// escaping systematically means this stays safe if content ever becomes editable.
function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

export function initGalaxy(topics, opts = {}) {
  onSelect = opts.onSelect || onSelect;
  const canvas = document.getElementById("bg");
  labelLayer = document.getElementById("labels");

  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.setSize(window.innerWidth, window.innerHeight);

  scene = new THREE.Scene();
  scene.fog = new THREE.FogExp2(0x0a0c12, 0.018);

  camera = new THREE.PerspectiveCamera(55, window.innerWidth / window.innerHeight, 0.1, 400);
  camera.position.set(0, 14, 34);

  controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.enablePan = false;
  controls.minDistance = 18;
  controls.maxDistance = 70;
  controls.maxPolarAngle = Math.PI * 0.85;
  controls.autoRotate = true;
  controls.autoRotateSpeed = 0.35;
  controls.target.set(0, 0, 0);

  scene.add(new THREE.AmbientLight(0x404a6b, 1.1));
  coreLight = new THREE.PointLight(accent.getHex(), 3.2, 200);
  scene.add(coreLight);

  galaxy = new THREE.Group();
  scene.add(galaxy);

  buildStars();
  buildNebula();
  buildCore();
  buildNodes(topics);

  raycaster = new THREE.Raycaster();
  pointer = new THREE.Vector2(-2, -2);
  renderer.domElement.addEventListener("pointermove", onPointerMove);
  renderer.domElement.addEventListener("pointerdown", onPointerDown);
  window.addEventListener("resize", onResize);

  running = true;
  renderer.setAnimationLoop(tick);
}

function buildStars() {
  const N = 2600;
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {
    const r = 60 + Math.random() * 260;
    const th = Math.random() * Math.PI * 2;
    const ph = Math.acos(2 * Math.random() - 1);
    pos[i * 3] = r * Math.sin(ph) * Math.cos(th);
    pos[i * 3 + 1] = r * Math.cos(ph) * 0.6;
    pos[i * 3 + 2] = r * Math.sin(ph) * Math.sin(th);
  }
  geo.setAttribute("position", new THREE.BufferAttribute(pos, 3));
  const mat = new THREE.PointsMaterial({
    color: 0xbcd0ff, size: 0.7, sizeAttenuation: true,
    transparent: true, opacity: 0.85, depthWrite: false,
  });
  stars = new THREE.Points(geo, mat);
  scene.add(stars);
}

function radialSprite(color, size, opacity) {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d");
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, color);
  grd.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  const tex = new THREE.CanvasTexture(c);
  const mat = new THREE.SpriteMaterial({
    map: tex, blending: THREE.AdditiveBlending, transparent: true,
    opacity: opacity ?? 1, depthWrite: false,
  });
  const s = new THREE.Sprite(mat);
  s.scale.set(size, size, 1);
  return s;
}

function buildNebula() {
  nebula = new THREE.Group();
  const tints = ["rgba(107,227,208,0.55)", "rgba(139,156,255,0.5)", "rgba(242,179,75,0.35)", "rgba(255,139,208,0.4)"];
  for (let i = 0; i < 5; i++) {
    const s = radialSprite(tints[i % tints.length], 90 + Math.random() * 70, 0.5);
    s.position.set((Math.random() - 0.5) * 120, (Math.random() - 0.5) * 40 - 10, -60 - Math.random() * 60);
    nebula.add(s);
  }
  scene.add(nebula);
}

function buildCore() {
  core = new THREE.Group();
  const sphere = new THREE.Mesh(
    new THREE.IcosahedronGeometry(2.1, 2),
    new THREE.MeshStandardMaterial({
      color: accent.getHex(), emissive: accent.getHex(),
      emissiveIntensity: 1.4, roughness: 0.3, metalness: 0.4, flatShading: true,
    }));
  core.add(sphere);
  const halo = radialSprite("rgba(107,227,208,0.9)", 12, 0.9);
  core.userData.halo = halo;
  core.add(halo);
  galaxy.add(core);
}

function buildNodes(topics) {
  const ringRadius = (orbit) => 8 + orbit * 5.4;
  const perOrbit = {};
  topics.forEach((t) => { perOrbit[t.orbit] = (perOrbit[t.orbit] || 0) + 1; });
  const seen = {};

  topics.forEach((t) => {
    const count = perOrbit[t.orbit];
    const idx = seen[t.orbit] = (seen[t.orbit] || 0);
    seen[t.orbit] = idx + 1;
    const angle = (idx / count) * Math.PI * 2 + t.orbit * 0.6;
    const r = ringRadius(t.orbit);
    const tilt = 0.18 * t.orbit;
    const pos = new THREE.Vector3(
      Math.cos(angle) * r,
      Math.sin(angle) * r * Math.sin(tilt) + Math.sin(t.orbit) * 1.5,
      Math.sin(angle) * r * Math.cos(tilt));

    const col = new THREE.Color(t.color || "#6be3d0");
    const mesh = new THREE.Mesh(
      new THREE.IcosahedronGeometry(1.15, 1),
      new THREE.MeshStandardMaterial({
        color: col, emissive: col, emissiveIntensity: 0.35,
        roughness: 0.35, metalness: 0.3, flatShading: true,
      }));
    mesh.position.copy(pos);
    mesh.userData.topic = t;
    mesh.userData.baseEmissive = 0.35;

    const glow = radialSprite(`#${col.getHexString()}`, 5.5, 0.0);
    mesh.add(glow);

    // faint orbit ring
    const ring = new THREE.Mesh(
      new THREE.RingGeometry(r - 0.03, r + 0.03, 96),
      new THREE.MeshBasicMaterial({ color: 0x2a3350, side: THREE.DoubleSide, transparent: true, opacity: 0.28 }));
    ring.rotation.x = Math.PI / 2 - tilt;
    galaxy.add(ring);

    const labelEl = document.createElement("button");
    labelEl.className = "node-label";
    labelEl.type = "button";
    labelEl.innerHTML = `<span class="ico">${esc(t.icon || "◆")}</span><span class="tt">${esc(t.title)}</span><span class="pct"></span>`;
    labelEl.addEventListener("click", (e) => { e.stopPropagation(); onSelect(t.id); });
    labelLayer.appendChild(labelEl);

    galaxy.add(mesh);
    nodes.push({ topic: t, mesh, glow, labelEl, ring, baseColor: col });
  });
}

// Update node visuals from progress state ({ solvedByTopic: {id: {done,total}} }).
export function updateGalaxyProgress(map) {
  nodes.forEach((n) => {
    const p = map[n.topic.id] || { done: 0, total: n.topic.item_count };
    const frac = p.total ? p.done / p.total : 0;
    n.mesh.material.emissiveIntensity = 0.3 + frac * 1.1;
    n.mesh.userData.baseEmissive = 0.3 + frac * 1.1;
    n.glow.material.opacity = frac * 0.6;
    const done = frac >= 1;
    n.labelEl.classList.toggle("complete", done);
    const pctEl = n.labelEl.querySelector(".pct");
    pctEl.textContent = done ? "✓" : (p.done ? `${p.done}/${p.total}` : "");
  });
}

export function setTheme(a, b) {
  accent = new THREE.Color(a);
  accent2 = new THREE.Color(b);
  if (coreLight) coreLight.color = accent;
  if (core) {
    core.children[0].material.color = accent;
    core.children[0].material.emissive = accent;
  }
}

export function focusTopic(id) {
  const n = nodes.find((x) => x.topic.id === id);
  if (n) n.mesh.getWorldPosition(controls.target);
}

function onResize() {
  camera.aspect = window.innerWidth / window.innerHeight;
  camera.updateProjectionMatrix();
  renderer.setSize(window.innerWidth, window.innerHeight);
}

function onPointerMove(e) {
  pointer.x = (e.clientX / window.innerWidth) * 2 - 1;
  pointer.y = -(e.clientY / window.innerHeight) * 2 + 1;
}

function onPointerDown() {
  if (hovered) onSelect(hovered.userData.topic.id);
}

function tick(time) {
  if (!running) return;
  const t = time * 0.001;
  galaxy.rotation.y = t * 0.04;
  if (stars) stars.rotation.y = t * 0.006;
  if (nebula) nebula.rotation.z = t * 0.01;
  if (core) {
    core.children[0].rotation.x = t * 0.3;
    core.children[0].rotation.y = t * 0.4;
    const pulse = 1 + Math.sin(t * 2) * 0.06;
    core.userData.halo.scale.set(12 * pulse, 12 * pulse, 1);
  }

  nodes.forEach((n, i) => {
    n.mesh.rotation.y = t * 0.6 + i;
    n.mesh.position.y += Math.sin(t * 1.2 + i) * 0.002;
  });

  // hover test
  raycaster.setFromCamera(pointer, camera);
  const hits = raycaster.intersectObjects(nodes.map((n) => n.mesh), false);
  const hit = hits.length ? hits[0].object : null;
  if (hit !== hovered) {
    if (hovered) {
      hovered.material.emissiveIntensity = hovered.userData.baseEmissive;
      hovered.scale.setScalar(1);
      const hn = nodes.find((n) => n.mesh === hovered);
      if (hn) hn.labelEl.classList.remove("hover");
    }
    hovered = hit;
    document.body.style.cursor = hit ? "pointer" : "default";
    if (hovered) {
      hovered.material.emissiveIntensity = hovered.userData.baseEmissive + 0.8;
      hovered.scale.setScalar(1.35);
      const hn = nodes.find((n) => n.mesh === hovered);
      if (hn) hn.labelEl.classList.add("hover");
    }
  }

  // project labels to screen
  nodes.forEach((n) => {
    n.mesh.getWorldPosition(tmpV);
    tmpV.project(camera);
    const behind = tmpV.z > 1;
    const x = (tmpV.x * 0.5 + 0.5) * window.innerWidth;
    const y = (-tmpV.y * 0.5 + 0.5) * window.innerHeight;
    n.labelEl.style.transform = `translate(-50%,-140%) translate(${x}px, ${y}px)`;
    n.labelEl.style.opacity = behind ? "0" : "1";
    n.labelEl.style.pointerEvents = behind ? "none" : "auto";
  });

  controls.update();
  renderer.render(scene, camera);
}

export function stopGalaxy() {
  running = false;
  if (renderer) renderer.setAnimationLoop(null);
}
