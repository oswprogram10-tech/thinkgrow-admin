/* Start only the local Firebase Auth and Firestore emulator implementations. */
'use strict';

const path = require('node:path');
const readline = require('node:readline');

const toolsRoot = process.env.STAGE05_FIREBASE_TOOLS_ROOT;
if (!toolsRoot || !path.isAbsolute(toolsRoot)) {
  process.stderr.write('Stage 5 emulator helper configuration is invalid.\n');
  process.exit(2);
}

const { AuthEmulator } = require(path.join(toolsRoot, 'lib', 'emulator', 'auth'));
const { FirestoreEmulator } = require(path.join(toolsRoot, 'lib', 'emulator', 'firestoreEmulator'));

const projectId = 'demo-thinkgrow-admin';
const auth = new AuthEmulator({ host: '127.0.0.1', port: 9099, projectId, singleProjectMode: 0 });
const firestore = new FirestoreEmulator({
  host: '127.0.0.1', port: 8080, websocket_port: 9150,
  project_id: projectId, auto_download: true, single_project_mode: true,
});
let stopping = false;

async function stop(exitCode = 0) {
  if (stopping) return;
  stopping = true;
  try { await firestore.stop(); } catch (_) { /* only stop this helper's own emulator */ }
  try { await auth.stop(); } catch (_) { /* only stop this helper's own emulator */ }
  process.exit(exitCode);
}

readline.createInterface({ input: process.stdin }).on('line', (line) => {
  if (line.trim() === 'stop') void stop(0);
});
process.on('SIGINT', () => void stop(0));
process.on('SIGTERM', () => void stop(0));

(async () => {
  await auth.start();
  await firestore.start();
  process.stdout.write('STAGE05_EMULATORS_READY\n');
})().catch(async (error) => {
  process.stderr.write(`Stage 5 emulator startup failed (${error && error.name ? error.name : 'Error'}).\n`);
  await stop(1);
});
