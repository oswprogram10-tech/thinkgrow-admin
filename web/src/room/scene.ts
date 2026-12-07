// The 3D room: a camera in the middle of a regular polygon room that turns to face one wall.
// Ported from the design draft (docs/design/drafts/admin-room-2026-11-24.html).
// This file is only ever loaded through a dynamic import() from stage.ts, so the login
// screen and the 2D fallback never download three.js.
import * as THREE from 'three';
import {
  ROOM_LABEL,
  ROOM_ORDER,
  ROOM_SUB,
  boardRooms,
  fovFor,
  REVEAL_AT,
  sheetSize,
  wallTitlePlace,
  isNarrow,
  nearestIndex,
  shortestDelta,
  travelMs,
  yawFor,
  type RoomCounts,
  type RoomId,
} from './rooms';

export type { RoomCounts, RoomId };

export interface SheetRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface RoomHooks {
  onArrive(room: RoomId, rect: SheetRect | null): void;
  onLeave(): void;
  onPick(room: RoomId): void;
  // True while a modal, confirm dialog or menu is open: dragging and board clicks are ignored.
  isBlocked?(): boolean;
}

export interface RoomHandle {
  setRooms(rooms: readonly RoomId[]): void;
  setCounts(counts: RoomCounts): void;
  go(room: RoomId, opts?: { instant?: boolean }): void;
  step(dir: 1 | -1): void;
  applyTheme(): void;
  resize(): void;
  destroy(): void;
}

const WALL_DISTANCE = 12.5; // from the room centre to a wall
const DRAG_THRESHOLD_PX = 8;

// Same fonts as the page (--adm-serif / --adm-sans), shipped with the app.
const SERIF = '"Hahmlet Variable", "Noto Serif KR", "Batang", "바탕", serif';
const SANS = '"Noto Sans KR Variable", "Noto Sans KR", "Malgun Gothic", sans-serif';

interface Palette {
  wall: number; floor: number; sky: number; ground: number; hemi: number;
  sun: number; sunI: number; fill: number; wood: number; brass: number;
  board: number; ink: string; clay: string; muted: string; fog: number; exposure: number;
}

const PAL: { light: Palette; dark: Palette } = {
  light: { wall: 0xe9dcc6, floor: 0xcdb593, sky: 0xfff1d8, ground: 0xb08a5c, hemi: 1.3, sun: 0xffd9a0, sunI: 3.0, fill: 0.9, wood: 0x9a6a3e, brass: 0xc79a4b, board: 0xfbf5ea, ink: '#2a2119', clay: '#b4532f', muted: '#7a6a55', fog: 0xe9dcc6, exposure: 1.0 },
  dark: { wall: 0x5a4d40, floor: 0x3a2f26, sky: 0x5a6a90, ground: 0x2a2018, hemi: 0.8, sun: 0x9fb4ff, sunI: 0.6, fill: 0.2, wood: 0x7a5232, brass: 0xb88a3e, board: 0xf1e6d2, ink: '#2a2119', clay: '#b4532f', muted: '#7a6a55', fog: 0x2a241f, exposure: 1.05 },
};

const BOARD_NOTE: Partial<Record<RoomId, string>> = {
  join_requests: '학교 관리자가 처리',
  school_applications: '새 학교 승인',
  game_reviews: '공개 전 확인',
};

interface Plant { group: THREE.Group; sway: THREE.Group; phase: number }
interface Board {
  room: RoomId; pivot: THREE.Group; panel: THREE.Mesh; nail: THREE.Mesh;
  faceMat: THREE.MeshStandardMaterial; hover: number; phase: number;
}
interface Frame {
  room: RoomId; mesh: THREE.Mesh; faceMat: THREE.MeshStandardMaterial;
  label: string; unit: string; hover: number; baseX: number;
}
interface Sheet {
  k: number; title: THREE.Mesh; sheet: THREE.Mesh; sheetMat: THREE.MeshBasicMaterial;
  shadowCard: THREE.Mesh; battenTop: THREE.Mesh; battenBot: THREE.Mesh;
  strings: THREE.Mesh[]; nails: THREE.Mesh[]; plant: Plant;
}
interface TitleMesh extends THREE.Mesh { userData: { big: string; small: string } }

export function createRoom(canvas: HTMLCanvasElement, hooks: RoomHooks, init?: { rooms?: readonly RoomId[]; counts?: RoomCounts }): RoomHandle {
  const isDark = () => document.documentElement.dataset.theme === 'dark';
  const cssVar = (name: string) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const reduced = () => matchMedia('(prefers-reduced-motion: reduce)').matches;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 2));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(40, 1, 0.1, 120);
  const A = WALL_DISTANCE;
  const C = new THREE.Vector3(0, 0, A); // room centre (wall 0 is at z = 0)
  let P: Palette = isDark() ? PAL.dark : PAL.light;

  /* lights */
  const hemi = new THREE.HemisphereLight(P.sky, P.ground, P.hemi);
  scene.add(hemi);
  const SUN_DIR = new THREE.Vector3(8.5, 6.3, 9).normalize();
  const sun = new THREE.DirectionalLight(P.sun, P.sunI);
  sun.target.position.set(0, 2, A * 0.6);
  sun.position.copy(sun.target.position).addScaledVector(SUN_DIR, 30);
  sun.castShadow = true;
  sun.shadow.mapSize.set(2048, 2048);
  Object.assign(sun.shadow.camera, { left: -22, right: 22, top: 22, bottom: -22, near: 1, far: 70 });
  sun.shadow.bias = -0.0004;
  sun.shadow.normalBias = 0.02;
  sun.shadow.radius = 4;
  scene.add(sun, sun.target);
  const fill = new THREE.DirectionalLight(0xfff0dc, P.fill);
  fill.position.set(-6, 10, A + 25);
  fill.target.position.copy(C);
  scene.add(fill, fill.target);
  const lamp = new THREE.PointLight(0xffb46a, 0, 16, 1.5);
  scene.add(lamp);

  /* Korean web fonts arrive in many small files, one per range of characters.
     A canvas draws with whatever is already loaded and never fetches the
     missing pieces itself, so every text drawn on a texture is noted here;
     when some of its characters are not loaded yet they are fetched and the
     textures are painted again once (each font+text is asked for only once). */
  const askedGlyphs = new Set<string>();
  let glyphLoads: Promise<unknown>[] = [];
  const noteGlyphs = (font: string, text: string) => {
    if (!text || !document.fonts) return;
    const key = `${font}|${text}`;
    if (askedGlyphs.has(key)) return;
    askedGlyphs.add(key);
    try {
      if (!document.fonts.check(font, text)) glyphLoads.push(document.fonts.load(font, text));
    } catch { /* an odd font string: draw with what there is */ }
  };
  let repaintAfterFonts: () => void = () => {};
  const flushGlyphLoads = () => {
    if (glyphLoads.length === 0) return;
    const loads = glyphLoads;
    glyphLoads = [];
    Promise.allSettled(loads).then(() => repaintAfterFonts());
  };

  /* materials and textures shared by every wall */
  const canvasTex = (w: number, h: number, draw: (x: CanvasRenderingContext2D, w: number, h: number) => void) => {
    const c = document.createElement('canvas');
    c.width = w;
    c.height = h;
    const x = c.getContext('2d');
    if (x) {
      const fillText = x.fillText.bind(x);
      x.fillText = (text: string, px: number, py: number, maxWidth?: number) => {
        noteGlyphs(x.font, text);
        if (maxWidth === undefined) fillText(text, px, py); else fillText(text, px, py, maxWidth);
      };
      draw(x, w, h);
    }
    const t = new THREE.CanvasTexture(c);
    t.colorSpace = THREE.SRGBColorSpace;
    t.anisotropy = 8;
    return t;
  };
  const plasterTexture = () => {
    const t = canvasTex(1024, 1024, (x, w, h) => {
      x.fillStyle = '#fff';
      x.fillRect(0, 0, w, h);
      for (let i = 0; i < 2600; i++) {
        const r = Math.random() * 40 + 6;
        const g = x.createRadialGradient(0, 0, 0, 0, 0, r);
        g.addColorStop(0, `rgba(${Math.random() < 0.5 ? '255,255,255' : '150,120,90'},${Math.random() * 0.045})`);
        g.addColorStop(1, 'rgba(0,0,0,0)');
        x.save();
        x.translate(Math.random() * w, Math.random() * h);
        x.fillStyle = g;
        x.fillRect(-r, -r, r * 2, r * 2);
        x.restore();
      }
    });
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(2, 3);
    return t;
  };
  const floorTexture = () => {
    const t = canvasTex(1024, 1024, (x, w, h) => {
      x.fillStyle = '#fff';
      x.fillRect(0, 0, w, h);
      const n = 8;
      for (let r = 0; r < n; r++) {
        for (let c = 0; c < n; c++) {
          x.fillStyle = `rgba(150,110,70,${0.04 + Math.random() * 0.08})`;
          x.fillRect((c * w) / n + 2, (r * h) / n + 2, w / n - 4, h / n - 4);
        }
      }
      x.strokeStyle = 'rgba(110,80,50,.35)';
      x.lineWidth = 3;
      for (let i = 0; i <= n; i++) {
        x.beginPath(); x.moveTo((i * w) / n, 0); x.lineTo((i * w) / n, h); x.stroke();
        x.beginPath(); x.moveTo(0, (i * h) / n); x.lineTo(w, (i * h) / n); x.stroke();
      }
    });
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(8, 8);
    return t;
  };

  const wallMat = new THREE.MeshStandardMaterial({ color: P.wall, roughness: 0.95, map: plasterTexture() });
  const floorMat = new THREE.MeshStandardMaterial({ color: P.floor, roughness: 0.85, map: floorTexture() });
  const woodMat = new THREE.MeshStandardMaterial({ color: P.wood, roughness: 0.6 });
  const brassMat = new THREE.MeshStandardMaterial({ color: P.brass, roughness: 0.35, metalness: 0.75 });
  const strMat = new THREE.MeshStandardMaterial({ color: 0x5b4632, roughness: 1 });
  const shared = new Set<THREE.Material>([wallMat, floorMat, woodMat, brassMat, strMat]);

  const floor = new THREE.Mesh(new THREE.CircleGeometry(A * 1.2, 64), floorMat);
  floor.rotation.x = -Math.PI / 2;
  floor.position.set(C.x, 0, C.z);
  floor.receiveShadow = true;
  scene.add(floor);

  /* window frame shadow: invisible, only its shadow falls on wall 0 */
  const winFrame = new THREE.Group();
  const ghost = new THREE.MeshBasicMaterial({ colorWrite: false, depthWrite: false });
  const bar = (w: number, h: number, x: number, y: number) => {
    const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, 0.05), ghost);
    m.position.set(x, y, 0);
    m.castShadow = true;
    winFrame.add(m);
  };
  for (const ox of [-2.4, 2.4]) {
    bar(0.12, 4.2, ox - 1.8, 0); bar(0.12, 4.2, ox + 1.8, 0); bar(3.7, 0.12, ox, 2.1); bar(3.7, 0.12, ox, -2.1);
    bar(0.06, 4.2, ox, 0); bar(3.7, 0.06, ox, 0.7); bar(3.7, 0.06, ox, -0.7);
  }
  bar(1.1, 4.4, 0, 0); bar(14, 5, 0, 4.6); bar(14, 5, 0, -4.6); bar(4, 14, -6.3, 0); bar(4, 14, 6.3, 0);
  const winAim = new THREE.Vector3(-1, 2.2, 0);
  winFrame.position.copy(winAim).addScaledVector(SUN_DIR, 5.5);
  winFrame.lookAt(winAim);
  scene.add(winFrame);

  /* ── per-room content, rebuilt when the set of rooms changes ── */
  let rooms: RoomId[] = [...(init?.rooms ?? ROOM_ORDER)];
  const counts: RoomCounts = { join_requests: 0, school_applications: 0, game_reviews: 0, schools: 0, invites: 0, ...(init?.counts ?? {}) };
  let N = rooms.length;
  let STEP = (Math.PI * 2) / N;
  let SIDE = 2 * A * Math.tan(Math.PI / N);

  let content = new THREE.Group();
  scene.add(content);
  let walls: THREE.Group[] = [];
  let titles: TitleMesh[] = [];
  let boards: Board[] = [];
  let frames: Frame[] = [];
  let clickables: THREE.Mesh[] = [];
  let sheets = new Map<RoomId, Sheet>();
  let homePlants: Plant[] = [];
  let allPlants: Plant[] = [];
  let railParts: THREE.Object3D[] = [];
  let homeTitle: TitleMesh | null = null;
  let lampGroup = new THREE.Group();
  const RAIL_Y = 4.6;
  const RAIL_Z = 0.55;

  function makePlant(parent: THREE.Object3D, x: number, y: number, z: number, s: number): Plant {
    const g = new THREE.Group();
    const potMat = new THREE.MeshStandardMaterial({ color: 0xb4623c, roughness: 0.8 });
    const pot = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.19, 0.42, 24), potMat);
    pot.position.y = 0.21; pot.castShadow = true; pot.receiveShadow = true; g.add(pot);
    const rim = new THREE.Mesh(new THREE.TorusGeometry(0.26, 0.035, 8, 24), potMat);
    rim.rotation.x = Math.PI / 2; rim.position.y = 0.42; g.add(rim);
    const soil = new THREE.Mesh(new THREE.CircleGeometry(0.24, 20), new THREE.MeshStandardMaterial({ color: 0x4a3524, roughness: 1 }));
    soil.rotation.x = -Math.PI / 2; soil.position.y = 0.4; g.add(soil);
    const leafMat = new THREE.MeshStandardMaterial({ color: 0x6f9a4a, roughness: 0.65, side: THREE.DoubleSide });
    const stem = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.024, 0.42, 8), new THREE.MeshStandardMaterial({ color: 0x5f8a3c, roughness: 0.7 }));
    stem.position.y = 0.6; stem.castShadow = true; g.add(stem);
    const sway = new THREE.Group();
    sway.position.y = 0.8;
    g.add(sway);
    for (const side of [-1, 1]) {
      const sh = new THREE.Shape();
      sh.moveTo(0, 0);
      sh.bezierCurveTo(0.12, 0.16, 0.38, 0.2, 0.52, 0.06);
      sh.bezierCurveTo(0.38, -0.08, 0.12, -0.06, 0, 0);
      const leaf = new THREE.Mesh(new THREE.ShapeGeometry(sh, 12), leafMat);
      leaf.scale.setScalar(side < 0 ? 0.95 : 1.1);
      leaf.rotation.set(0.15, side < 0 ? Math.PI : 0, side < 0 ? -0.25 : 0.25);
      leaf.castShadow = true;
      sway.add(leaf);
    }
    g.position.set(x, y, z);
    g.scale.setScalar(s);
    parent.add(g);
    const plant = { group: g, sway, phase: Math.random() * 6 };
    allPlants.push(plant);
    return plant;
  }

  function wallTitle(k: number, big: string, small: string): TitleMesh {
    const mat = new THREE.MeshStandardMaterial({ transparent: true, roughness: 1 });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(7.2, 1.8), mat) as unknown as TitleMesh;
    const holder = k === 0 ? content : walls[k];
    m.position.set(0, 6.35, k === 0 ? 0.01 : -A + 0.01);
    m.userData = { big, small };
    holder.add(m);
    titles.push(m);
    return m;
  }

  function disposeContent(group: THREE.Object3D) {
    group.traverse((o) => {
      const mesh = o as THREE.Mesh;
      mesh.geometry?.dispose();
      const mats = Array.isArray(mesh.material) ? mesh.material : mesh.material ? [mesh.material] : [];
      for (const m of mats) {
        if (shared.has(m)) continue;
        const std = m as THREE.MeshStandardMaterial;
        std.map?.dispose();
        m.dispose();
      }
    });
  }

  function build() {
    scene.remove(content);
    disposeContent(content);
    content = new THREE.Group();
    scene.add(content);
    walls = []; titles = []; boards = []; frames = []; clickables = []; sheets = new Map();
    homePlants = []; allPlants = []; railParts = []; homeTitle = null;
    N = rooms.length;
    STEP = (Math.PI * 2) / N;
    SIDE = 2 * A * Math.tan(Math.PI / N);

    /* the N walls */
    rooms.forEach((_room, k) => {
      const g = new THREE.Group();
      g.position.copy(C);
      g.rotation.y = -k * STEP;
      content.add(g);
      const plaster = new THREE.Mesh(new THREE.PlaneGeometry(SIDE + 0.02, 26), wallMat);
      plaster.position.set(0, 9, -A); plaster.receiveShadow = true; g.add(plaster);
      const skirt = new THREE.Mesh(new THREE.BoxGeometry(SIDE, 0.22, 0.06), woodMat);
      skirt.position.set(0, 0.11, -A + 0.03); skirt.receiveShadow = true; g.add(skirt);
      const post = new THREE.Mesh(new THREE.BoxGeometry(0.28, 26, 0.28), wallMat);
      post.position.set(SIDE / 2, 9, -A); post.rotation.y = STEP / 2; post.castShadow = true; post.receiveShadow = true; g.add(post);
      walls.push(g);
    });

    /* wall 0: home */
    const rail = new THREE.Mesh(new THREE.CylinderGeometry(0.045, 0.045, 9.4, 20), brassMat);
    rail.rotation.z = Math.PI / 2; rail.position.set(0, RAIL_Y, RAIL_Z); rail.castShadow = true; content.add(rail);
    railParts.push(rail);
    for (const x of [-4.5, 4.5]) {
      const arm = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, RAIL_Z, 12), brassMat);
      arm.rotation.x = Math.PI / 2; arm.position.set(x, RAIL_Y, RAIL_Z / 2); arm.castShadow = true; content.add(arm); railParts.push(arm);
      const plate = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.09, 0.03, 20), brassMat);
      plate.rotation.x = Math.PI / 2; plate.position.set(x, RAIL_Y, 0.015); content.add(plate); railParts.push(plate);
    }
    homeTitle = wallTitle(0, '관리실', ROOM_SUB.home);

    boards = boardRooms(rooms).map((room) => {
      const pivot = new THREE.Group();
      content.add(pivot);
      const hook = new THREE.Mesh(new THREE.TorusGeometry(0.1, 0.014, 8, 24, Math.PI * 1.35), brassMat);
      hook.rotation.z = -Math.PI * 0.18; hook.position.y = 0.02; hook.castShadow = true; pivot.add(hook);
      const nail = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.035, RAIL_Z + 0.1, 10), brassMat);
      nail.rotation.x = Math.PI / 2; nail.position.set(0, 0.1, -RAIL_Z / 2); nail.visible = false; pivot.add(nail);
      for (const sx of [-0.62, 0.62]) {
        const len = Math.hypot(sx, 0.5);
        const s = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, len, 6), strMat);
        s.position.set(sx / 2, -0.31, 0); s.rotation.z = Math.atan2(sx, 0.5); s.castShadow = true; pivot.add(s);
      }
      const W = 1.85;
      const H = 2.15;
      const faceMat = new THREE.MeshStandardMaterial({ roughness: 0.9 });
      const panel = new THREE.Mesh(new THREE.BoxGeometry(W, H, 0.06), [woodMat, woodMat, woodMat, woodMat, faceMat, woodMat]);
      panel.position.y = -0.56 - H / 2; panel.castShadow = true; panel.receiveShadow = true;
      panel.userData = { room };
      pivot.add(panel);
      clickables.push(panel);
      return { room, pivot, panel, nail, faceMat, hover: 0, phase: Math.random() * 6.28 };
    });

    const shelfTop = new THREE.Mesh(new THREE.BoxGeometry(6.4, 0.1, 0.7), woodMat);
    shelfTop.position.set(0, 0.72, 0.5); shelfTop.castShadow = true; shelfTop.receiveShadow = true; content.add(shelfTop);
    for (const x of [-2.9, 2.9]) {
      const leg = new THREE.Mesh(new THREE.BoxGeometry(0.1, 0.72, 0.6), woodMat);
      leg.position.set(x, 0.36, 0.5); leg.castShadow = true; content.add(leg);
    }
    const stats: { room: RoomId; label: string; unit: string }[] = [
      { room: 'schools', label: '등록 학교', unit: '곳' },
      { room: 'invites', label: '쓰는 초대 코드', unit: '개' },
    ];
    frames = stats.map((s, i) => {
      const faceMat = new THREE.MeshStandardMaterial({ roughness: 0.9 });
      const m = new THREE.Mesh(new THREE.BoxGeometry(1.25, 0.92, 0.05), [woodMat, woodMat, woodMat, woodMat, faceMat, woodMat]);
      m.position.set(i ? 1.45 : -1.45, 1.23, 0.48); m.rotation.x = -0.1; m.rotation.y = i ? -0.14 : 0.14;
      m.castShadow = true; m.receiveShadow = true; m.userData = { room: s.room };
      content.add(m);
      clickables.push(m);
      return { room: s.room, mesh: m, faceMat, label: s.label, unit: s.unit, hover: 0, baseX: m.position.x };
    });

    homePlants.push(makePlant(content, 2.7, 0.77, 0.5, 0.7));
    homePlants.push(makePlant(content, -4.7, 0, 1.3, 1.35));
    homePlants.push(makePlant(content, 4.8, 0, 1.0, 1.1));

    /* evening lamp (right of wall 0) */
    lampGroup = new THREE.Group();
    const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 2.4, 6), new THREE.MeshStandardMaterial({ color: 0x2a2119 }));
    cord.position.set(4.3, 7.0, 2.4); lampGroup.add(cord);
    const shade = new THREE.Mesh(new THREE.ConeGeometry(0.42, 0.36, 32, 1, true), new THREE.MeshStandardMaterial({ color: 0xc79a4b, metalness: 0.6, roughness: 0.4, side: THREE.DoubleSide }));
    shade.position.set(4.3, 5.75, 2.4); lampGroup.add(shade);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.09, 16, 12), new THREE.MeshBasicMaterial({ color: 0xffe2b0 }));
    bulb.position.set(4.3, 5.58, 2.4); lampGroup.add(bulb);
    content.add(lampGroup);

    /* walls 1..N-1: room name + hanging paper */
    rooms.forEach((room, k) => {
      if (!k) return;
      const title = wallTitle(k, ROOM_LABEL[room], ROOM_SUB[room]);
      const holder = new THREE.Object3D();
      holder.position.set(0, 0, -A);
      walls[k].add(holder);
      const sheetMat = new THREE.MeshBasicMaterial({ toneMapped: false });
      const sheet = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), sheetMat);
      sheet.position.z = 0.07; holder.add(sheet);
      const shadowCard = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshStandardMaterial({ colorWrite: false }));
      shadowCard.castShadow = true; shadowCard.position.z = 0.09; holder.add(shadowCard);
      const battenTop = new THREE.Mesh(new THREE.BoxGeometry(1, 0.12, 0.1), woodMat);
      const battenBot = new THREE.Mesh(new THREE.BoxGeometry(1, 0.1, 0.09), woodMat);
      battenTop.castShadow = battenBot.castShadow = true;
      holder.add(battenTop, battenBot);
      const strings = [-1, 1].map(() => {
        const s = new THREE.Mesh(new THREE.CylinderGeometry(0.008, 0.008, 1, 6), strMat);
        s.castShadow = true; holder.add(s); return s;
      });
      const nails = [-1, 1].map(() => {
        const n = new THREE.Mesh(new THREE.CylinderGeometry(0.04, 0.04, 0.14, 10), brassMat);
        n.rotation.x = Math.PI / 2; holder.add(n); return n;
      });
      const plant = makePlant(walls[k], (k % 2 ? 1 : -1) * (SIDE / 2 - 1.1), 0, -A + 1.0, 1.0 + (k % 3) * 0.12);
      sheets.set(room, { k, title, sheet, sheetMat, shadowCard, battenTop, battenBot, strings, nails, plant });
    });
  }

  function layoutSheets() {
    sheet = sheetSize(camera.aspect, narrow, A);
    const place = wallTitlePlace(narrow);
    sheets.forEach((s) => {
      const { width: W, height: H, centerY: cy } = sheet;
      s.sheet.scale.set(W, H, 1); s.sheet.position.y = cy;
      s.shadowCard.scale.set(W, H, 1); s.shadowCard.position.y = cy;
      s.battenTop.scale.x = W + 0.3; s.battenTop.position.set(0, cy + H / 2 + 0.02, 0.1);
      s.battenBot.scale.x = W + 0.3; s.battenBot.position.set(0, cy - H / 2 - 0.02, 0.1);
      // Two nails above the paper's ends; the strings hang straight so they never cover the title.
      const top = cy + H / 2 + 0.08;
      const nailY = top + 0.32;
      s.strings.forEach((str, i) => {
        const sx = (i ? 1 : -1) * (W / 2 - 0.35);
        s.nails[i].position.set(sx, nailY, 0.07);
        str.scale.y = nailY - top; str.position.set(sx, (top + nailY) / 2, 0.1); str.rotation.z = 0;
      });
      s.title.position.y = place.y;
      s.title.scale.setScalar(place.scale);
      s.plant.group.visible = !narrow;
    });
  }

  /* ── textures drawn from real names and counts ── */
  const hex = (n: number) => '#' + n.toString(16).padStart(6, '0');

  function paintTitles() {
    titles.forEach((m) => {
      const mat = m.material as THREE.MeshStandardMaterial;
      mat.map?.dispose();
      mat.map = canvasTex(2048, 512, (x, w, h) => {
        x.fillStyle = isDark() ? 'rgba(248,236,214,.92)' : 'rgba(62,46,30,.92)';
        x.textAlign = 'center';
        x.textBaseline = 'middle';
        const big = m.userData.big;
        x.font = `700 ${big.length > 3 ? 190 : 230}px ${SERIF}`;
        x.fillText(big, w / 2, h * 0.47);
        // The small line under the title: large and dark enough to read on the patterned wall.
        x.font = `600 72px ${SERIF}`;
        x.globalAlpha = 0.86;
        x.fillText(m.userData.small, w / 2, h * 0.88);
      });
      mat.emissiveMap = mat.map;
      mat.emissive.setHex(isDark() ? 0xffe6c0 : 0x000000);
      mat.emissiveIntensity = isDark() ? 0.55 : 0;
      mat.needsUpdate = true;
    });
  }

  function paintBoard(b: Board) {
    const count = counts[b.room as keyof RoomCounts] ?? 0;
    b.faceMat.map?.dispose();
    b.faceMat.map = canvasTex(760, 920, (x, w, h) => {
      x.fillStyle = hex(P.board); x.fillRect(0, 0, w, h);
      for (let i = 0; i < 900; i++) { x.fillStyle = `rgba(120,90,50,${Math.random() * 0.035})`; x.fillRect(Math.random() * w, Math.random() * h, 2, 2); }
      x.strokeStyle = 'rgba(90,64,40,.25)'; x.lineWidth = 3; x.strokeRect(34, 34, w - 68, h - 68);
      x.textAlign = 'center';
      x.fillStyle = P.ink; x.globalAlpha = 0.78; x.font = `600 54px ${SANS}`;
      x.fillText((b.room === 'school_applications' && counts.schoolApplicationsNote) || BOARD_NOTE[b.room] || '', w / 2, 140);
      x.globalAlpha = 1;
      x.fillStyle = P.ink; x.font = `700 92px ${SERIF}`; x.fillText(ROOM_LABEL[b.room], w / 2, 250);
      x.fillStyle = count ? P.clay : P.muted; x.font = `700 300px ${SERIF}`; x.fillText(String(count), w / 2, 590);
      x.fillStyle = P.ink; x.font = `600 52px ${SANS}`; x.fillText(count ? '건 대기' : '대기 없음', w / 2, 680);
      x.strokeStyle = 'rgba(90,64,40,.3)'; x.beginPath(); x.moveTo(140, 760); x.lineTo(w - 140, 760); x.stroke();
      x.fillStyle = P.ink; x.font = `600 46px ${SANS}`; x.fillText('열어 보기  →', w / 2, 838);
    });
    b.faceMat.needsUpdate = true;
  }

  // One line of text, shrunk a little (down to 85%) and then cut with "…" so it stays inside maxWidth.
  // The suffix (e.g. " 사용 중") is always kept; only the text before it is cut.
  function fitText(x: CanvasRenderingContext2D, text: string, suffix: string, cx: number, y: number, maxWidth: number, weight: number, size: number) {
    let px = size;
    x.font = `${weight} ${px}px ${SANS}`;
    const width = (t: string) => x.measureText(t + suffix).width;
    while (width(text) > maxWidth && px > size * 0.85) { px -= 2; x.font = `${weight} ${px}px ${SANS}`; }
    let body = text;
    while (width(body) > maxWidth && body.length > 2) body = `${body.replace(/…$/, '').slice(0, -1)}…`;
    x.fillText(body + suffix, cx, y);
  }

  function paintFrame(f: Frame) {
    const count = counts[f.room as keyof RoomCounts] ?? 0;
    f.faceMat.map?.dispose();
    f.faceMat.map = canvasTex(540, 400, (x, w, h) => {
      x.fillStyle = hex(P.board); x.fillRect(0, 0, w, h);
      x.textAlign = 'center';
      const school = f.room === 'invites' ? counts.inviteSchool : '';
      x.fillStyle = P.ink; x.globalAlpha = 0.78;
      if (school) fitText(x, school, ' 사용 중', w / 2, 92, w - 50, 600, 46);
      else fitText(x, f.label, '', w / 2, 92, w - 50, 600, 46);
      x.globalAlpha = 1;
      x.fillStyle = P.ink; x.font = `700 170px ${SERIF}`; x.fillText(String(count), w / 2 - 30, 280);
      x.font = `600 48px ${SANS}`; x.fillText(f.unit, w / 2 + 90, 280);
      x.fillStyle = P.ink; x.font = `600 42px ${SANS}`; x.fillText('목록 보기 →', w / 2, 362);
    });
    f.faceMat.needsUpdate = true;
  }

  // Texture size with the paper's shape (rounded to 20px so dragging a window edge does not repaint each step).
  function sheetTexSize(): [number, number] {
    const r = (v: number) => Math.round(v / 20) * 20;
    return narrow ? [r((880 * sheet.width) / sheet.height), 880] : [1040, r((1040 * sheet.height) / sheet.width)];
  }

  // The 3D paper has the same ground colour as the HTML paper; from far away it shows only faint lines.
  function paintSheets() {
    const paper = cssVar('--adm-surface');
    const line = cssVar('--adm-line');
    const ink = cssVar('--adm-muted');
    sheets.forEach((s) => {
      s.sheetMat.map?.dispose();
      const [w, h] = sheetTexSize(); // same shape as the paper, so the lines are not stretched
      s.sheetMat.map = canvasTex(w, h, (x) => {
        x.fillStyle = paper; x.fillRect(0, 0, w, h);
        x.fillStyle = ink; x.globalAlpha = 0.3;
        x.fillRect(26, 28, w * 0.42, 10);
        x.globalAlpha = 1; x.fillStyle = line;
        for (let y = 84; y < h - 20; y += 44) x.fillRect(26, y, w - 52, 2);
        x.globalAlpha = 0.16; x.fillStyle = ink;
        for (let y = 100; y < h - 30; y += 44) {
          x.fillRect(26, y + 8, w * 0.18, 8);
          x.fillRect(26 + w * 0.3, y + 8, w * 0.14, 8);
          x.fillRect(w - 26 - w * 0.12, y + 4, w * 0.12, 16);
        }
      });
      s.sheetMat.needsUpdate = true;
    });
  }

  function paintAll() {
    paintTitles();
    boards.forEach(paintBoard);
    frames.forEach(paintFrame);
    paintSheets();
    flushGlyphLoads();
  }

  /* ── theme ── */
  let needRender = true;
  function applyTheme() {
    P = isDark() ? PAL.dark : PAL.light;
    wallMat.color.setHex(P.wall); floorMat.color.setHex(P.floor);
    hemi.color.setHex(P.sky); hemi.groundColor.setHex(P.ground); hemi.intensity = P.hemi;
    sun.color.setHex(P.sun); sun.intensity = P.sunI; fill.intensity = P.fill;
    lamp.intensity = isDark() ? 26 : 0;
    woodMat.color.setHex(P.wood); brassMat.color.setHex(P.brass);
    scene.background = new THREE.Color(P.fog);
    scene.fog = new THREE.Fog(P.fog, 22, 40);
    renderer.toneMappingExposure = P.exposure;
    paintAll();
    lampGroup.visible = isDark() && !narrow;
    needRender = true;
  }

  /* ── screen size ── */
  let narrow = false;
  let sheet = sheetSize(16 / 10, false, A);
  let camY = 3.6;
  let lookY = 3.35;
  function resize() {
    const w = innerWidth;
    const h = innerHeight;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    const wasNarrow = narrow;
    narrow = isNarrow(w, h);
    railParts.forEach((m) => { m.visible = !narrow; });
    const m = boards.length;
    boards.forEach((b, i) => {
      b.nail.visible = narrow;
      if (narrow) b.pivot.position.set(0, 9.7 - i * 2.55, RAIL_Z);
      else b.pivot.position.set((i - (m - 1) / 2) * 2.75, RAIL_Y, RAIL_Z);
    });
    if (homeTitle) homeTitle.visible = !narrow;
    frames.forEach((f) => { f.mesh.position.x = narrow ? Math.sign(f.baseX) * 1.0 : f.baseX; });
    homePlants.forEach((p) => { p.group.visible = !narrow; });
    const texBefore = sheetTexSize().join('x');
    layoutSheets();
    if (narrow !== wasNarrow || sheetTexSize().join('x') !== texBefore) paintSheets();
    camera.fov = fovFor(camera.aspect, narrow, A);
    camY = narrow ? 5.6 : 3.6;
    lookY = narrow ? 5.4 : 3.35;
    camera.updateProjectionMatrix();
    lampGroup.visible = isDark() && !narrow;
    needRender = true;
    if (!moving) {
      placeCamera();
      if (arrived) announceArrival();
    }
  }

  /* ── turning the body ── */
  let yaw = 0;
  let from = 0;
  let to = 0;
  let tStart = 0;
  let dur = 0;
  let moving = false;
  let travelIndex = 0;
  let targetRoom: RoomId = 'home';
  let arrived: RoomId | null = null;
  let dolly = 0;
  const par = new THREE.Vector2();
  const pointer = new THREE.Vector2(9, 9);
  const ease = (p: number) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
  const indexAt = (y: number) => nearestIndex(y, N);

  function placeCamera() {
    const fwd = new THREE.Vector3(Math.sin(yaw), 0, -Math.cos(yaw));
    const right = new THREE.Vector3(Math.cos(yaw), 0, Math.sin(yaw));
    camera.position.set(C.x, camY, C.z).addScaledVector(fwd, -dolly).addScaledVector(right, par.x * 0.5);
    camera.position.y += par.y * 0.22;
    camera.lookAt(C.x + fwd.x * A, lookY, C.z + fwd.z * A);
    camera.updateMatrixWorld();
    // The evening lamp follows the wall being looked at.
    lamp.position.set(C.x, 5.4, C.z).addScaledVector(fwd, A - 2.6).addScaledVector(right, rooms[indexAt(yaw)] === 'home' && !narrow ? 4.3 : 0);
  }

  function beginTravel(k: number, instant: boolean) {
    const d = shortestDelta(yaw, yawFor(k, N));
    from = yaw;
    to = yaw + d;
    dur = travelMs(d, STEP, instant || reduced());
    travelIndex = k;
    tStart = performance.now();
    moving = true;
    needRender = true;
    if (dur === 0) finishTravel();
  }

  function finishTravel() {
    moving = false;
    dolly = 0;
    yaw = yawFor(travelIndex, N);
    par.set(0, 0);
    placeCamera();
    renderer.render(scene, camera);
    needRender = false;
    announceArrival();
  }

  // Tell the page which room is in front and where its paper is on screen. `atIndex` is the wall
  // being turned to: near the end of a turn the paper is announced early, measured from where
  // the camera will stop, so the HTML paper can start fading in before the turn ends.
  function announceArrival(atIndex = indexAt(yaw)) {
    const room = rooms[atIndex];
    arrived = room;
    if (room === 'home') {
      hooks.onArrive('home', null);
      return;
    }
    const s = sheets.get(room);
    if (!s) {
      hooks.onArrive(room, null);
      return;
    }
    // Project the paper's four corners to screen pixels from the resting camera in front of that wall.
    const saved = { yaw, dolly, x: par.x, y: par.y };
    yaw = yawFor(atIndex, N); dolly = 0; par.set(0, 0);
    placeCamera();
    s.sheet.updateWorldMatrix(true, false);
    let l = 1e9;
    let t = 1e9;
    let r = -1e9;
    let b = -1e9;
    for (const [x, y] of [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]]) {
      const v = new THREE.Vector3(x, y, 0).applyMatrix4(s.sheet.matrixWorld).project(camera);
      const px = ((v.x + 1) / 2) * innerWidth;
      const py = ((1 - v.y) / 2) * innerHeight;
      l = Math.min(l, px); r = Math.max(r, px); t = Math.min(t, py); b = Math.max(b, py);
    }
    yaw = saved.yaw; dolly = saved.dolly; par.set(saved.x, saved.y);
    placeCamera();
    hooks.onArrive(room, { left: Math.round(l), top: Math.round(t), width: Math.round(r - l), height: Math.round(b - t) });
  }

  function go(room: RoomId, opts?: { instant?: boolean }) {
    const k = rooms.indexOf(room);
    if (k < 0) return;
    targetRoom = room;
    if (drag?.moved) return;
    if (!moving && arrived === room) {
      announceArrival(); // already standing there: only fit the paper again
      return;
    }
    if (moving && travelIndex === k && !opts?.instant) return;
    arrived = null;
    hooks.onLeave();
    beginTravel(k, !!opts?.instant);
  }

  function step(dir: 1 | -1) {
    const current = rooms.indexOf(targetRoom);
    const next = rooms[(current + dir + N) % N];
    hooks.onPick(next);
  }

  /* ── pointer: press a board, drag to turn ── */
  const ray = new THREE.Raycaster();
  let drag: { x: number; yaw: number; moved: boolean; id: number } | null = null;
  const toNdc = (e: PointerEvent) => new THREE.Vector2((e.clientX / innerWidth) * 2 - 1, -(e.clientY / innerHeight) * 2 + 1);
  const blocked = () => !!hooks.isBlocked?.();

  const onPointerDown = (e: PointerEvent) => {
    if (blocked() || (e.pointerType === 'mouse' && e.button !== 0)) return;
    drag = { x: e.clientX, yaw, moved: false, id: e.pointerId };
  };
  const onPointerMove = (e: PointerEvent) => {
    if (e.target === canvas) { pointer.copy(toNdc(e)); needRender = true; }
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x;
    if (!drag.moved && Math.abs(dx) > DRAG_THRESHOLD_PX) {
      drag.moved = true;
      try { canvas.setPointerCapture(drag.id); } catch { /* the pointer may already be gone */ }
      canvas.classList.add('grabbing');
      if (arrived !== null) { arrived = null; hooks.onLeave(); }
    }
    if (drag.moved) {
      moving = false;
      yaw = drag.yaw - (dx / (innerWidth * 0.55)) * STEP;
      dolly = Math.min(1, Math.abs(dx) / innerWidth * 3) * 0.8;
      needRender = true;
    }
  };
  const onPointerUp = (e: PointerEvent) => {
    if (!drag || e.pointerId !== drag.id) return;
    const d = drag;
    drag = null;
    canvas.classList.remove('grabbing');
    if (d.moved) {
      const k = indexAt(yaw);
      if (rooms[k] === targetRoom) beginTravel(k, false);
      else hooks.onPick(rooms[k]);
      return;
    }
    if (blocked() || arrived !== 'home') return;
    ray.setFromCamera(toNdc(e), camera);
    const hit = ray.intersectObjects(clickables, false)[0];
    if (hit) hooks.onPick(hit.object.userData.room as RoomId);
  };
  const onPointerLeave = () => { pointer.set(9, 9); };
  canvas.addEventListener('pointerdown', onPointerDown);
  addEventListener('pointermove', onPointerMove);
  addEventListener('pointerup', onPointerUp);
  canvas.addEventListener('pointerleave', onPointerLeave);

  /* ── drawing: only when something changed ── */
  let raf = 0;
  const t0 = performance.now();
  let hovered: THREE.Object3D | null = null;
  function frame(now: number) {
    raf = requestAnimationFrame(frame);
    const t = (now - t0) / 1000;
    const reduceMotion = reduced();
    const atHome = !moving && !drag?.moved && indexAt(yaw) === 0 && Math.abs(yaw - Math.round(yaw / STEP) * STEP) < 1e-3;
    if (moving) {
      const p = dur ? Math.min(1, (now - tStart) / dur) : 1;
      yaw = from + (to - from) * ease(p);
      dolly = Math.sin(p * Math.PI) * Math.min(1.6, (Math.abs(to - from) / STEP) * 0.9);
      if (p >= 1) { finishTravel(); return; }
      if (p >= REVEAL_AT && arrived === null) announceArrival(travelIndex);
      needRender = true;
    }
    if (atHome) {
      // Home only: boards sway, the view follows the mouse a little.
      ray.setFromCamera(pointer, camera);
      const hit = pointer.x < 5 && !blocked() ? ray.intersectObjects(clickables, false)[0] : null;
      hovered = hit ? hit.object : null;
      canvas.style.cursor = hovered ? 'pointer' : 'grab';
      boards.forEach((b) => {
        b.hover += ((hovered === b.panel ? 1 : 0) - b.hover) * 0.12;
        const wind = reduceMotion ? 0 : Math.sin(t * 0.9 + b.phase) * 0.018;
        b.pivot.rotation.z = wind + (reduceMotion ? 0 : Math.sin(t * 6) * 0.03 * b.hover);
        b.pivot.rotation.x = -0.05 - b.hover * 0.16;
      });
      frames.forEach((f) => { f.hover += ((hovered === f.mesh ? 1 : 0) - f.hover) * 0.15; f.mesh.position.y = 1.23 + f.hover * 0.08; });
      if (!reduceMotion && pointer.x < 5) par.lerp(pointer, 0.04);
      else par.lerp(new THREE.Vector2(), 0.08);
      needRender = needRender || !reduceMotion || Math.abs(par.x) + Math.abs(par.y) > 1e-3;
    } else {
      canvas.style.cursor = drag?.moved ? 'grabbing' : 'grab';
      // Away from home the camera stays put so the HTML paper keeps its place.
      par.set(0, 0);
    }
    if (!reduceMotion && atHome) allPlants.forEach((s) => { s.sway.rotation.z = Math.sin(t * 1.3 + s.phase) * 0.06; });
    if (!needRender) return;
    needRender = false;
    placeCamera();
    renderer.render(scene, camera);
  }

  const onResize = () => resize();
  const onVisibility = () => {
    cancelAnimationFrame(raf);
    if (!document.hidden) { needRender = true; raf = requestAnimationFrame(frame); }
  };
  addEventListener('resize', onResize);
  document.addEventListener('visibilitychange', onVisibility);

  let destroyed = false;

  /* ── first build ── */
  build();
  applyTheme();
  resize();
  yaw = 0;
  placeCamera();
  raf = requestAnimationFrame(frame);
  // Draw the text again once the font pieces noted while painting have arrived.
  repaintAfterFonts = () => { if (!destroyed) { paintAll(); needRender = true; } };
  flushGlyphLoads();

  return {
    setRooms(next) {
      const same = next.length === rooms.length && next.every((r, i) => r === rooms[i]);
      if (same) return;
      rooms = [...next];
      build();
      applyTheme();
      resize();
      const k = rooms.indexOf(targetRoom);
      yaw = yawFor(Math.max(0, k), N);
      moving = false;
      arrived = null;
      placeCamera();
      needRender = true;
    },
    setCounts(next) {
      const keys = Object.keys(next) as (keyof RoomCounts)[];
      if (keys.every((key) => counts[key] === next[key])) return;
      Object.assign(counts, next);
      boards.forEach(paintBoard);
      frames.forEach(paintFrame);
      flushGlyphLoads();
      needRender = true;
    },
    go,
    step,
    applyTheme,
    resize,
    destroy() {
      destroyed = true;
      cancelAnimationFrame(raf);
      canvas.removeEventListener('pointerdown', onPointerDown);
      canvas.removeEventListener('pointerleave', onPointerLeave);
      removeEventListener('pointermove', onPointerMove);
      removeEventListener('pointerup', onPointerUp);
      removeEventListener('resize', onResize);
      document.removeEventListener('visibilitychange', onVisibility);
      disposeContent(scene);
      renderer.dispose();
      renderer.forceContextLoss();
      canvas.classList.remove('grabbing');
      canvas.style.cursor = '';
    },
  };
}
