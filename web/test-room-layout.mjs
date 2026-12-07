// Unit checks for the pure room math (src/room/rooms.ts). No DOM and no three.js needed.
import assert from 'node:assert/strict';
import { readFileSync, mkdtempSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { pathToFileURL } from 'node:url';
import ts from 'typescript';

const dir = mkdtempSync(join(tmpdir(), 'room-layout-'));
const source = readFileSync(new URL('./src/room/rooms.ts', import.meta.url), 'utf8');
const js = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2020 },
}).outputText;
const file = join(dir, 'rooms.mjs');
writeFileSync(file, js);
const rooms = await import(pathToFileURL(file).href);
const {
  ROOM_ORDER, visibleRooms, yawFor, shortestDelta, nearestIndex, travelMs, isNarrow, fovFor,
  TRAVEL_MAX_MS, REVEAL_AT, boardRooms, sheetSize, wallTitlePlace, VIEW_WIDE,
} = rooms;

const near = (actual, expected, eps = 1e-9) => assert.ok(Math.abs(actual - expected) < eps, `${actual} !~ ${expected}`);

// Room order follows the bottom strip.
assert.deepEqual([...ROOM_ORDER], ['home', 'join_requests', 'school_applications', 'game_reviews', 'schools', 'invites', 'audit']);

// visibleRooms: permissions remove rooms, home stays first, 5 to 7 rooms.
assert.equal(visibleRooms(true, true).length, 7);
assert.deepEqual(visibleRooms(false, false), ['home', 'join_requests', 'schools', 'invites', 'audit']);
assert.deepEqual(visibleRooms(true, false), ['home', 'join_requests', 'school_applications', 'schools', 'invites', 'audit']);
assert.deepEqual(visibleRooms(false, true), ['home', 'join_requests', 'game_reviews', 'schools', 'invites', 'audit']);
assert.equal(visibleRooms(false, false)[0], 'home');

// Boards on the home wall: 1 to 3.
assert.equal(boardRooms(visibleRooms(false, false)).length, 1);
assert.equal(boardRooms(visibleRooms(true, true)).length, 3);

// yawFor
near(yawFor(0, 7), 0);
near(yawFor(7, 7), Math.PI * 2);

// shortestDelta: 6 -> 0 is one step forward, 0 -> 6 is one step back (7 walls).
const step = (Math.PI * 2) / 7;
near(shortestDelta(yawFor(6, 7), yawFor(0, 7)), step);
near(shortestDelta(yawFor(0, 7), yawFor(6, 7)), -step);
near(shortestDelta(0, 0), 0);
for (const [a, b] of [[0, 3], [3, 0], [1, 6], [6, 1], [2, 5], [5, 2]]) {
  const d = shortestDelta(yawFor(a, 7), yawFor(b, 7));
  assert.ok(d >= -Math.PI && d <= Math.PI, `delta out of range: ${a}->${b} ${d}`);
}
// Large yaw (many turns) still gives a short way round.
near(shortestDelta(Math.PI * 6, Math.PI * 6 + 0.5), 0.5);

// nearestIndex: rounding and wrap-around.
assert.equal(nearestIndex(0, 7), 0);
assert.equal(nearestIndex(step * 0.49, 7), 0);
assert.equal(nearestIndex(step * 0.51, 7), 1);
assert.equal(nearestIndex(step * 6.4, 7), 6);
assert.equal(nearestIndex(step * 6.6, 7), 0);
assert.equal(nearestIndex(-step * 0.6, 7), 6);
assert.equal(nearestIndex(step * 7 * 3 + step, 7), 1);

// travelMs: no motion when reduced, grows with distance, capped.
assert.equal(travelMs(step * 3, step, true), 0);
assert.equal(travelMs(0, step, false), 450);
assert.equal(travelMs(step, step, false), 620); // next wall
assert.equal(travelMs(-step, step, false), 620);
assert.equal(travelMs(Math.PI, step, false), Math.min(TRAVEL_MAX_MS, 450 + (170 * Math.PI) / step));
assert.ok(travelMs(Math.PI, step, false) <= 1000); // a half-turn stays under a second
assert.equal(travelMs(Math.PI * 100, step, false), TRAVEL_MAX_MS);
assert.ok(TRAVEL_MAX_MS <= 1000);
// The paper starts to show late in the turn, when the eased turn has nearly stopped.
assert.ok(REVEAL_AT >= 0.8 && REVEAL_AT < 1);
const easeOut = (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
assert.ok(1 - easeOut(REVEAL_AT) < 0.02, 'less than 2% of the turn left when the paper shows');

// isNarrow: aspect below 0.85.
assert.equal(isNarrow(1280, 800), false);
assert.equal(isNarrow(390, 844), true);
assert.equal(isNarrow(850, 1000), false);
assert.equal(isNarrow(849, 1000), true);

// fovFor: 1280x800 is the wide layout (width 12.5 / height 7.6), 390x844 the narrow one (6.4 / 13.9).
const A = 12.5;
const deg = (halfV) => (2 * Math.atan(halfV) * 180) / Math.PI;
const wide = fovFor(1280 / 800, false, A);
near(wide, deg(Math.max(12.5 / 2 / (A * 1.6), 7.6 / 2 / A)));
near(wide, deg(12.5 / 2 / (A * 1.6))); // at 1280x800 the width term is the larger one
near(wide, 34.708, 0.001);
const tall = fovFor(390 / 844, true, A);
near(tall, deg(Math.max(6.4 / 2 / (A * (390 / 844)), 13.9 / 2 / A)));
near(tall, deg(13.9 / 2 / A)); // the height term is (just) the larger one
near(tall, 58.15, 0.01);
assert.ok(tall > wide);
// A very wide screen is limited by the height instead.
const ultra = fovFor(3, false, A);
near(ultra, deg(7.6 / 2 / A));
const squareish = fovFor(0.9, false, A);
near(squareish, deg(12.5 / 2 / (A * 0.9)));

// sheetSize: the paper on a room wall.
// Wide: one fixed paper, inside the part of the wall that is always in view, and below the title.
const wideSheet = sheetSize(1280 / 800, false, A);
assert.deepEqual(wideSheet, sheetSize(1920 / 1080, false, A));
assert.ok(wideSheet.width < VIEW_WIDE.width);
const wideTop = wideSheet.centerY + wideSheet.height / 2;
const wideBottom = wideSheet.centerY - wideSheet.height / 2;
near(wideBottom, 0.5, 1e-9);
assert.ok(wideTop < wallTitlePlace(false).y - 0.6, 'paper stays under the room title');
assert.ok(wideTop - wideBottom > 4.55 * 1.15, 'taller than the old paper (4.55)');
// Narrow: about 80% of the wall width in view, never narrower than the old paper (5.9).
const visibleWidth = (aspect) => 2 * Math.tan((fovFor(aspect, true, A) * Math.PI) / 360) * A * aspect;
const tablet = sheetSize(768 / 1024, true, A);
near(tablet.width, visibleWidth(768 / 1024) * 0.8, 1e-9);
assert.ok(tablet.width > 8 && tablet.width < 8.5, `tablet paper ${tablet.width}`);
near(sheetSize(390 / 844, true, A).width, 5.9); // phone keeps the old width
assert.ok(sheetSize(0.849, true, A).width <= 9.6);
for (const aspect of [0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.849]) {
  const s = sheetSize(aspect, true, A);
  assert.ok(s.width <= visibleWidth(aspect) + 1e-9, `paper fits the view at ${aspect}`);
  assert.equal(s.height, 8.7);
}

console.log('room layout tests passed');
