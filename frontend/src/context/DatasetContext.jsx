import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "../api/client";
import { useAuth } from "./AuthContext";

const Ctx = createContext(null);
export const useDatasets = () => useContext(Ctx);

export function DatasetProvider({ children }) {
  const { user } = useAuth();
  const [workspaces, setWorkspaces] = useState([]);
  const [workspaceId, setWorkspaceId] = useState(null); // null = all accessible workspaces
  const [datasets, setDatasets] = useState([]);
  const [activeId, setActiveId] = useState(() => Number(localStorage.getItem("ip_dataset")) || null);
  const [loading, setLoading] = useState(true);

  const loadWorkspaces = useCallback(async () => {
    try {
      const ws = await api.get("/api/workspaces/mine");
      setWorkspaces(ws);
    } catch { /* ignore */ }
  }, []);

  const refresh = useCallback(async (selectId, overrideWsId) => {
    const ws = overrideWsId !== undefined ? overrideWsId : workspaceId;
    const list = await api.get("/api/datasets", ws ? { workspace_id: ws } : undefined);
    setDatasets(list);
    setActiveId((cur) => {
      const wanted = selectId ?? cur;
      const id = list.some((d) => d.id === wanted) ? wanted : list[0]?.id ?? null;
      if (id) localStorage.setItem("ip_dataset", String(id)); else localStorage.removeItem("ip_dataset");
      return id;
    });
    setLoading(false);
    return list;
  }, [workspaceId]);

  useEffect(() => {
    if (user) {
      loadWorkspaces();
      refresh().catch(() => setLoading(false));
    }
  }, [user, loadWorkspaces, refresh]);

  const selectWorkspace = useCallback((wsId) => {
    const next = wsId ? Number(wsId) : null;
    setWorkspaceId(next);
    refresh(null, next).catch(() => {});
  }, [refresh]);

  const select = useCallback((id) => {
    localStorage.setItem("ip_dataset", String(id));
    setActiveId(id);
  }, []);

  const active = datasets.find((d) => d.id === activeId) || null;
  const value = useMemo(() => ({
    workspaces, workspaceId, selectWorkspace, loadWorkspaces,
    datasets, active, activeId, refresh, select, loading,
  }), [workspaces, workspaceId, selectWorkspace, loadWorkspaces, datasets, active, activeId, refresh, select, loading]);

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}
