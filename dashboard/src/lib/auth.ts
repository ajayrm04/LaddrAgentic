import api from './api';

/**
 * Dashboard authentication.
 *
 * The browser never sees the backend API key. Credentials are validated by the
 * API server, which issues a signed, HttpOnly session cookie. JavaScript can
 * only read the *username* for display purposes.
 */

const USER_KEY = 'auth_user';

export interface AuthUser {
  username: string;
  authenticated: boolean;
}

export interface LoginResult {
  ok: boolean;
  error?: string;
}

function errorMessage(err: unknown): string {
  const anyErr = err as { response?: { status?: number; data?: { detail?: string } } };
  const status = anyErr?.response?.status;
  if (status === 401) return 'Invalid username or password';
  if (status === 429) return 'Too many attempts. Please wait a minute and try again.';
  if (status === 503) return 'Dashboard login is not configured on the server.';
  const detail = anyErr?.response?.data?.detail;
  return typeof detail === 'string' ? detail : 'Unable to sign in. Please try again.';
}

export const login = async (username: string, password: string): Promise<LoginResult> => {
  try {
    const response = await api.post('/api/auth/login', { username, password });
    const name = response.data?.username || username;
    localStorage.setItem(USER_KEY, name);
    return { ok: true };
  } catch (err) {
    return { ok: false, error: errorMessage(err) };
  }
};

export const logout = async (): Promise<void> => {
  try {
    await api.post('/api/auth/logout');
  } catch {
    // Even if the request fails, drop local state so the UI cannot pretend
    // the user is still signed in.
  }
  localStorage.removeItem(USER_KEY);
};

/** Ask the server whether the current session cookie is valid. */
export const getSession = async (): Promise<AuthUser | null> => {
  try {
    const response = await api.get('/api/auth/session');
    if (response.data?.authenticated) {
      const username = response.data.username || 'user';
      localStorage.setItem(USER_KEY, username);
      return { username, authenticated: true };
    }
  } catch {
    // fall through
  }
  localStorage.removeItem(USER_KEY);
  return null;
};

/** Synchronous display-only helper (never used for access control). */
export const getCurrentUser = (): AuthUser | null => {
  const username = localStorage.getItem(USER_KEY);
  if (!username) return null;
  return { username, authenticated: true };
};
