import axios from 'axios';
import { getApiBaseUrl } from './config';

const API_BASE_URL = getApiBaseUrl();

export const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
  // The session is an HttpOnly cookie; the browser attaches it automatically.
  // No credentials or API keys are ever stored in JavaScript.
  withCredentials: true,
});

// Response interceptor for error handling
api.interceptors.response.use(
  (response) => response,
  (error) => {
    const status = error.response?.status;
    const url = String(error.config?.url || '');
    const isAuthEndpoint = url.includes('/auth/');

    // A 401 from a normal endpoint means the session expired or is invalid.
    // Auth endpoints handle their own errors (e.g. wrong password on /login).
    if (status === 401 && !isAuthEndpoint) {
      localStorage.removeItem('auth_user');
      if (window.location.pathname !== '/login') {
        window.location.href = '/login';
      }
    }
    return Promise.reject(error);
  }
);

export default api;
