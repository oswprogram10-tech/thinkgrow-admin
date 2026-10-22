import { initializeApp, getApps } from 'firebase/app';
import {
  getAuth,
  signInWithEmailAndPassword,
  signOut as fbSignOut,
  connectAuthEmulator,
  Auth,
} from 'firebase/auth';
import { createAdminSession, logoutAdminSession } from './api';
import { SessionResponse } from './types';

const appEnv = (import.meta.env.VITE_APP_ENV || 'development').toLowerCase();
const projectId = import.meta.env.VITE_FIREBASE_PROJECT_ID || 'demo-thinkgrow-admin';
const authDomain = import.meta.env.VITE_FIREBASE_AUTH_DOMAIN || `${projectId}.firebaseapp.com`;
const apiKey = import.meta.env.VITE_FIREBASE_API_KEY || 'demo-api-key';
const emulatorUrl = import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_URL || 'http://127.0.0.1:9099';

// Fail-closed client validation (R04)
if (appEnv === 'production') {
  if (projectId.startsWith('demo-')) {
    throw new Error('프로덕션 환경에서는 demo- Firebase 프로젝트를 사용할 수 없습니다.');
  }
}

const firebaseConfig = {
  apiKey,
  authDomain,
  projectId,
};

const app = getApps().length === 0 ? initializeApp(firebaseConfig) : getApps()[0];
export const auth: Auth = getAuth(app);

// Connect to Auth emulator only when explicitly configured for non-production environments
if (appEnv !== 'production' && emulatorUrl) {
  try {
    connectAuthEmulator(auth, emulatorUrl, { disableWarnings: true });
  } catch {
    // Emulator already connected
  }
}

export async function loginWithEmailAndPassword(
  email: string,
  pass: string
): Promise<SessionResponse> {
  const userCredential = await signInWithEmailAndPassword(auth, email, pass);
  const idToken = await userCredential.user.getIdToken(true);
  return await createAdminSession(idToken);
}

export async function logout(): Promise<void> {
  // First attempt server session revocation
  await logoutAdminSession();
  // Then sign out of Firebase client
  await fbSignOut(auth);
}
