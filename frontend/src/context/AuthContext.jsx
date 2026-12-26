import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api, getToken, setToken, setUnauthorizedHandler } from "../api/client";

const Ctx = createContext(null);
export const useAuth = () => useContext(Ctx);

const clearSessionStorage = () => {
  localStorage.removeItem("ip_dataset");
};

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [loading, setLoading] = useState(!!getToken());

  const logout = useCallback(async () => {
    try { if (getToken()) await api.post("/api/auth/logout"); } catch { /* token may already be invalid */ }
    setToken(null);
    clearSessionStorage();
    setUser(null);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      clearSessionStorage();
      setUser(null);
    });
    if (!getToken()) return;
    api.get("/api/auth/me")
      .then(setUser)
      .catch(() => { setToken(null); clearSessionStorage(); })
      .finally(() => setLoading(false));
  }, []);

  const login = useCallback(async (email, password, accountType = "user", totpCode = "") => {
    const path = accountType === "admin" ? "/api/auth/login/admin" : "/api/auth/login/user";
    clearSessionStorage();
    const payload = { email, password, ...(totpCode ? { totp_code: totpCode } : {}) };
    const res = await api.post(path, payload);
    setToken(res.access_token);
    setUser(res.user);
    return res.user;
  }, []);

  const refreshUser = useCallback(async () => {
    const me = await api.get("/api/auth/me");
    setUser(me);
    return me;
  }, []);

  const register = useCallback((name, email, password) => api.post("/api/auth/register", { name, email, password }), []);
  const forgotPassword = useCallback((email) => api.post("/api/auth/forgot-password", { email }), []);
  const resetPassword = useCallback((token, password) => api.post("/api/auth/reset-password", { token, password }), []);

  const value = useMemo(() => ({
    user, loading, login, logout, register, forgotPassword, resetPassword, refreshUser,
    isAdmin: user?.role === "admin",
    isViewer: user?.role === "viewer",
    canWrite: user?.role === "analyst",
  }), [user, loading, login, logout, register, forgotPassword, resetPassword, refreshUser]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
