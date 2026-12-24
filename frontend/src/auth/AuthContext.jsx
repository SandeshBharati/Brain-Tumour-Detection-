import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import api, { ensureCsrf, setCsrfToken, setSessionExpiredHandler } from "../api/client";

const AuthContext = createContext(null);

export const HOME_BY_ROLE = { admin: "/admin", doctor: "/doctor", patient: "/patient" };

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setSessionExpiredHandler(() => setUser(null)); // refresh failed: protected routes redirect to login
    (async () => {
      try {
        await ensureCsrf();
        const { data } = await api.get("/auth/me"); // restores the session after a page reload
        setUser(data);
      } catch {
        setUser(null);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const login = useCallback(async (email, password) => {
    await ensureCsrf();
    const { data } = await api.post("/auth/login", { email, password });
    setCsrfToken(data.csrf_token);
    setUser(data.user);
    return data.user;
  }, []);

  const logout = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } finally {
      setUser(null);
    }
  }, []);

  const value = useMemo(() => ({ user, setUser, loading, login, logout }), [user, loading, login, logout]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth() {
  return useContext(AuthContext);
}
