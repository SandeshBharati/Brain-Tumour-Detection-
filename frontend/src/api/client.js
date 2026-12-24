/**
 * Central Axios client.
 *  - withCredentials: the browser sends the HttpOnly auth cookies; JavaScript never sees the tokens.
 *  - CSRF: state-changing requests carry the X-CSRF-Token header (double-submit with the csrf_token cookie).
 *  - Refresh: on 401 the client calls /auth/refresh once and retries. Concurrent 401s share ONE refresh
 *    request, because the backend treats a second use of the same refresh token as theft.
 */
import axios from "axios";

export const API_URL = import.meta.env.VITE_API_URL || "http://localhost:8000";

const api = axios.create({ baseURL: API_URL, withCredentials: true });

let csrfToken = null; // fallback copy; the cookie is preferred because it is shared by all tabs

function readCookie(name) {
  const match = document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)"));
  return match ? decodeURIComponent(match[1]) : null;
}

export function setCsrfToken(token) {
  csrfToken = token;
}

/** Make sure a CSRF token exists before the first POST (e.g. on the login page). */
export async function ensureCsrf() {
  if (readCookie("csrf_token") || csrfToken) return;
  const { data } = await api.get("/auth/csrf");
  csrfToken = data.csrf_token;
}

api.interceptors.request.use((config) => {
  const method = (config.method || "get").toLowerCase();
  if (!["get", "head", "options"].includes(method)) {
    const token = readCookie("csrf_token") || csrfToken;
    if (token) config.headers["X-CSRF-Token"] = token;
  }
  return config;
});

let refreshPromise = null;
let onSessionExpired = () => {};

export function setSessionExpiredHandler(handler) {
  onSessionExpired = handler;
}

export function refreshSession() {
  if (!refreshPromise) {
    refreshPromise = api
      .post("/auth/refresh", null, { skipRefresh: true })
      .then(({ data }) => {
        setCsrfToken(data.csrf_token);
        return data.user;
      })
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

const NO_REFRESH = ["/auth/login", "/auth/refresh", "/auth/logout", "/auth/register/patient", "/auth/register/doctor"];

api.interceptors.response.use(
  (response) => response,
  async (error) => {
    const { config, response } = error;
    if (response?.status === 401 && config && !config.skipRefresh && !config.retried && !NO_REFRESH.includes(config.url)) {
      config.retried = true;
      try {
        await refreshSession();
        return api(config);
      } catch {
        onSessionExpired();
      }
    }
    return Promise.reject(error);
  }
);

/** A readable message from an API error. */
export function errorMessage(error, fallback = "Something went wrong. Please try again.") {
  const detail = error?.response?.data?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => `${d.loc?.[d.loc.length - 1]}: ${d.msg}`).join("; ");
  if (error?.message === "Network Error") return "Cannot reach the server. Is the backend running?";
  return fallback;
}

export default api;
