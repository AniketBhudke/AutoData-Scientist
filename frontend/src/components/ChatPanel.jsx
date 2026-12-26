import { useEffect, useRef, useState } from "react";
import { Bot, BookOpen, Database, RefreshCw, Send, Sparkles, Table2, Code2 } from "lucide-react";
import { useChat } from "../context/ChatContext";
import { useDatasets } from "../context/DatasetContext";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { api } from "../api/client";
import { Badge, Button } from "./ui";
import { MiniChart } from "./charts";
import RichText from "./RichText";
import { DataTable } from "./ui";

function AssistantMessage({ m }) {
  const meta = m.meta || {};
  return (
    <div className="msg bot">
      <div className="bot-ico"><Bot size={17} /></div>
      <div className="bubble">
        <RichText text={m.content} />
        {meta.rows?.length > 0 && meta.chart && <div style={{ marginTop: 10 }}><MiniChart spec={meta.chart} rows={meta.rows} /></div>}
        {meta.rows?.length > 0 && (
          <details style={{ marginTop: 8 }}><summary className="small muted" style={{ cursor: "pointer" }}><Table2 size={13} style={{ verticalAlign: -2 }} /> Result table ({meta.rows.length} rows)</summary>
            <div style={{ marginTop: 6 }}><DataTable rows={meta.rows.slice(0, 50)} columns={meta.columns} /></div></details>
        )}
        {meta.sql && (
          <details style={{ marginTop: 6 }}><summary className="small muted" style={{ cursor: "pointer" }}><Code2 size={13} style={{ verticalAlign: -2 }} /> Generated SQL · validated & read-only</summary>
            <pre className="code" style={{ marginTop: 6 }}>{meta.sql}</pre>{meta.reasoning && <p className="small muted">{meta.reasoning} · planner: {meta.sql_mode}</p>}</details>
        )}
        {meta.sources?.length > 0 && (
          <details style={{ marginTop: 6 }}><summary className="small muted" style={{ cursor: "pointer" }}><BookOpen size={13} style={{ verticalAlign: -2 }} /> Knowledge used ({meta.sources.length})</summary>
            <div className="chips" style={{ marginTop: 6 }}>{meta.sources.map((s, i) => <Badge key={i} tone="brand">{s.title}</Badge>)}</div></details>
        )}
        {meta.intent && <p className="small muted" style={{ marginTop: 8 }}>intent: <span className="mono">{meta.intent}</span></p>}
      </div>
    </div>
  );
}

export default function ChatPanel({ compact = false }) {
  const { chat, ask, busy, reset, suggestions, knowledge, reloadKnowledge } = useChat();
  const { active } = useDatasets();
  const { canWrite } = useAuth();
  const toast = useToast();
  const [text, setText] = useState("");
  const endRef = useRef(null);
  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" }); }, [chat.messages.length, busy]);

  const send = (q) => { const v = (q ?? text).trim(); if (!v || busy) return; setText(""); ask(v); };
  const retrain = async () => {
    try { const r = await api.post(`/api/datasets/${active.id}/reindex`); await reloadKnowledge(); toast.success(`Knowledge base refreshed: ${r.chunks} chunks indexed.`); } catch (e) { toast.error(e.message); }
  };
  const groups = suggestions.reduce((a, s) => ({ ...a, [s.group]: [...(a[s.group] || []), s.text] }), {});
  const empty = chat.messages.length === 0;

  return (
    <div className="chat">
      <div style={{ padding: "10px 14px", borderBottom: "1px solid var(--line)", background: "#fff" }} className="row wrap between">
        <div className="small muted row" style={{ gap: 6 }}><Database size={14} />
          {knowledge ? <span>Grounded on <b>{knowledge.total}</b> knowledge chunks · engine: <b>{knowledge.llm_provider === "offline" ? "built-in analyst" : knowledge.llm_provider}</b></span> : "Loading knowledge…"}</div>
        <div className="row" style={{ gap: 6 }}>
          {canWrite && <Button size="sm" icon={RefreshCw} onClick={retrain} title="Re-profile the dataset and rebuild the chatbot's knowledge base">Retrain knowledge</Button>}
          {!empty && <Button size="sm" variant="ghost" onClick={reset}>New chat</Button>}
        </div>
      </div>
      <div className="chat-scroll">
        {empty && (
          <div className="stack">
            <div className="row" style={{ alignItems: "flex-start" }}>
              <div className="bot-ico"><Sparkles size={17} /></div>
              <div className="bubble" style={{ background: "#fff", border: "1px solid var(--line)" }}>
                <p><b>Hi! I'm your data analyst for “{active?.name}”.</b></p>
                <p className="muted small" style={{ marginTop: 4 }}>Ask in plain English. Numbers come from validated, read-only SQL on your data; definitions come from the dataset's indexed knowledge. I never guess figures.</p>
              </div>
            </div>
            {Object.entries(groups).slice(0, compact ? 3 : 6).map(([g, items]) => (
              <div key={g}><p className="small muted" style={{ fontWeight: 600, marginBottom: 6 }}>{g}</p><div className="chips">{items.map((q) => <button key={q} className="chip" onClick={() => send(q)}>{q}</button>)}</div></div>
            ))}
          </div>
        )}
        {chat.messages.map((m, i) => m.role === "user"
          ? <div key={i} className="msg user"><div className="bubble">{m.content}</div></div>
          : <AssistantMessage key={i} m={m} />)}
        {busy && <div className="msg bot"><div className="bot-ico"><Bot size={17} /></div><div className="bubble typing" style={{ width: "auto" }}><span /><span /><span /></div></div>}
        {!busy && !empty && chat.followups?.length > 0 && <div className="chips">{chat.followups.map((f) => <button key={f} className="chip" onClick={() => send(f)}>{f}</button>)}</div>}
        <div ref={endRef} />
      </div>
      <div className="chat-input">
        <textarea className="textarea" rows={1} value={text} placeholder="Ask about your data… e.g. Which region has the highest sales?" aria-label="Message"
          onChange={(e) => setText(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }} />
        <Button variant="primary" icon={Send} onClick={() => send()} disabled={busy || !text.trim()} aria-label="Send">Send</Button>
      </div>
    </div>
  );
}
