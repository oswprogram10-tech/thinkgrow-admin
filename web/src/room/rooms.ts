// Pure room math for the 3D room. No three.js here, so the unit test can run it in Node.

export type RoomId =
  | 'home'
  | 'join_requests'
  | 'school_applications'
  | 'game_reviews'
  | 'schools'
  | 'invites'
  | 'audit';

// Same order as the bottom room strip. Wall 0 is the home wall.
export const ROOM_ORDER: readonly RoomId[] = [
  'home',
  'join_requests',
  'school_applications',
  'game_reviews',
  'schools',
  'invites',
  'audit',
];

// Travel time: a short turn is quick, a half-turn is the slowest. Shorter than the
// design draft because operators move between rooms many times a day
// (next wall 620 ms, a half-turn at most 1000 ms).
export const TRAVEL_BASE_MS = 450;
export const TRAVEL_PER_STEP_MS = 170;
export const TRAVEL_MAX_MS = 1000;

// Share of the turn after which the room's paper starts to fade in. The eased turn has
// almost stopped by then, so the paper is already where it will stay.
export const REVEAL_AT = 0.85;

// Screens narrower than this width/height ratio use the tall paper layout.
export const NARROW_ASPECT = 0.85;

// The part of the wall the camera must keep in view (world units).
export const VIEW_WIDE = { width: 12.5, height: 7.6 } as const;
export const VIEW_NARROW = { width: 6.4, height: 13.9 } as const;

export function visibleRooms(canReadSchools: boolean, canReviewGames: boolean): RoomId[] {
  return ROOM_ORDER.filter((room) => {
    if (room === 'school_applications') return canReadSchools;
    if (room === 'game_reviews') return canReviewGames;
    return true;
  });
}

export function yawFor(index: number, n: number): number {
  return (index * Math.PI * 2) / n;
}

// Signed turn from one yaw to another, the short way round, in -PI..PI.
export function shortestDelta(fromYaw: number, toYaw: number): number {
  const full = Math.PI * 2;
  return ((((toYaw - fromYaw + Math.PI) % full) + full) % full) - Math.PI;
}

export function nearestIndex(yaw: number, n: number): number {
  const step = (Math.PI * 2) / n;
  return ((Math.round(yaw / step) % n) + n) % n;
}

export function travelMs(delta: number, step: number, reduceMotion: boolean): number {
  if (reduceMotion) return 0;
  return Math.min(TRAVEL_MAX_MS, TRAVEL_BASE_MS + (TRAVEL_PER_STEP_MS * Math.abs(delta)) / step);
}

export function isNarrow(w: number, h: number): boolean {
  return w / h < NARROW_ASPECT;
}

// Vertical field of view (degrees) that keeps the needed part of the wall in view.
// `apothem` is the distance from the room centre to a wall.
export function fovFor(aspect: number, narrow: boolean, apothem: number): number {
  const view = narrow ? VIEW_NARROW : VIEW_WIDE;
  const halfV = Math.max(view.width / 2 / (apothem * aspect), view.height / 2 / apothem);
  return (2 * Math.atan(halfV) * 180) / Math.PI;
}

// The paper hung on a room wall (world units): width, height and the height of its centre.
// Wide screens: a taller paper than before (its bottom just above the room strip, its top just
// under the smaller wall title), so a laptop shows more rows.
// Tall screens: the paper takes about 80% of the wall width that is in view, so on a tablet the
// paper is wider than the old fixed width and leaves room for the side arrows.
export const SHEET_WIDE = { width: 10.4, height: 5.35, centerY: 3.175 } as const;
export const SHEET_NARROW = { minWidth: 5.9, maxWidth: 9.6, viewShare: 0.8, height: 8.7, centerY: 5.05 } as const;

export function sheetSize(aspect: number, narrow: boolean, apothem: number): { width: number; height: number; centerY: number } {
  if (!narrow) return { ...SHEET_WIDE };
  const halfV = Math.tan((fovFor(aspect, true, apothem) * Math.PI) / 360);
  const visibleWidth = 2 * halfV * apothem * aspect;
  const width = Math.min(SHEET_NARROW.maxWidth, Math.max(SHEET_NARROW.minWidth, visibleWidth * SHEET_NARROW.viewShare));
  return { width, height: SHEET_NARROW.height, centerY: SHEET_NARROW.centerY };
}

// The room name above the paper: height of its centre and its size.
export function wallTitlePlace(narrow: boolean): { y: number; scale: number } {
  return narrow ? { y: 10.35, scale: 0.66 } : { y: 6.66, scale: 0.72 };
}

// Room names as written on the walls (the same words as the bottom strip).
export const ROOM_LABEL: Record<RoomId, string> = {
  home: '홈',
  join_requests: '가입 요청',
  school_applications: '학교 신청',
  game_reviews: '게임 검토',
  schools: '학교',
  invites: '초대 코드',
  audit: '감사 이력',
};

// Small spaced-out line under a wall title.
export const ROOM_SUB: Record<RoomId, string> = {
  home: '생 각 쑥 쑥   ·   오 늘 의   일',
  join_requests: '교 사   가 입   현 황',
  school_applications: '새   학 교   승 인',
  game_reviews: '공 개   전   확 인',
  schools: '등 록 된   학 교',
  invites: '학 교 별   가 입   코 드',
  audit: '바 뀐   기 록',
};

export interface RoomCounts {
  join_requests: number;
  school_applications: number;
  game_reviews: number;
  schools: number;
  invites: number;
  // Name of the school the invite count belongs to (written on the home frame).
  inviteSchool?: string;
  // Small line on the school-application board when this operator can only look.
  schoolApplicationsNote?: string;
}

// Rooms that get a hanging board on the home wall (1 to 3 of them).
export function boardRooms(rooms: readonly RoomId[]): RoomId[] {
  return rooms.filter((room) => room === 'join_requests' || room === 'school_applications' || room === 'game_reviews');
}
