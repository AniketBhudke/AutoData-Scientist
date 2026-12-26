import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { api } from "../api/client";
import { useDatasets } from "./DatasetContext";

const Ctx = createContext(null);
export const useChat = () => useContext(Ctx);

/** Conversation state lives above the pages so the floating widget and the full Assistant page share one chat. */
export function ChatProvider({ children }) {
  const { activeId } = useDatasets();
  const [store, setStore] = useState({});            // datasetId -> {conv, messages, followups}
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [suggestions, setSuggestions] = useState([]);
  const [knowledge, setKnowledge] = useState(null);
  const storeRef = useRef(store);
  storeRef.current = store;

  const loadMeta = useCallback(async (id) => {
    if (!id) return;
    const [s, k] = await Promise.all([api.get("/api/chat/suggestions", { dataset_id: id }).catch(() => []), api.get("/api/chat/knowledge", { dataset_id: id }).catch(() => null)]);
    setSuggestions(s);
    setKnowledge(k);
  }, []);
  useEffect(() => { setSuggestions([]); setKnowledge(null); loadMeta(activeId); }, [activeId, loadMeta]);

  const chat = store[activeId] || { conv: null, messages: [], followups: [] };
  const patch = (id, fn) => setStore((s) => ({ ...s, [id]: fn(s[id] || { conv: null, messages: [], followups: [] }) }));

  const ask = useCallback(async (question) => {
    const id = activeId;
    if (!id || !question.trim()) return;
    patch(id, (c) => ({ ...c, messages: [...c.messages, { role: "user", content: question }] }));
    setBusy(true);
    try {
      const res = await api.post("/api/chat/ask", { dataset_id: id, question, conversation_id: storeRef.current[id]?.conv ?? null });
      patch(id, (c) => ({ ...c, conv: res.conversation_id, followups: res.followups || [], messages: [...c.messages, { role: "assistant", content: res.answer, meta: res }] }));
    } catch (e) {
      patch(id, (c) => ({ ...c, messages: [...c.messages, { role: "assistant", content: `Sorry, something went wrong: ${e.message}`, error: true }] }));
    } finally { setBusy(false); }
  }, [activeId]);

  const reset = useCallback(() => patch(activeId, () => ({ conv: null, messages: [], followups: [] })), [activeId]);
  return <Ctx.Provider value={{ chat, ask, busy, reset, open, setOpen, suggestions, knowledge, reloadKnowledge: () => loadMeta(activeId) }}>{children}</Ctx.Provider>;
}
