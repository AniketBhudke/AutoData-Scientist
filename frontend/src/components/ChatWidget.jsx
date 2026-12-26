import { Maximize2, MessageCircle, Sparkles, X } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { useChat } from "../context/ChatContext";
import { useDatasets } from "../context/DatasetContext";
import ChatPanel from "./ChatPanel";

/** Floating assistant available on every page (hidden on the full Assistant page). */
export default function ChatWidget() {
  const { open, setOpen } = useChat();
  const { active } = useDatasets();
  const { pathname } = useLocation();
  if (!active || pathname === "/assistant") return null;
  return (
    <>
      {open && (
        <div className="widget" role="dialog" aria-label="AI assistant">
          <div className="widget-head"><Sparkles size={18} color="#5eead4" /><b className="grow">AI Analyst</b>
            <Link to="/assistant" onClick={() => setOpen(false)} style={{ color: "#c8d6e2" }} title="Open full page"><Maximize2 size={16} /></Link>
            <button onClick={() => setOpen(false)} aria-label="Close assistant" style={{ background: "none", border: 0, color: "#c8d6e2" }}><X size={18} /></button></div>
          <div style={{ flex: 1, minHeight: 0 }}><ChatPanel compact /></div>
        </div>
      )}
      <button className="fab" onClick={() => setOpen(!open)} aria-label={open ? "Close AI assistant" : "Open AI assistant"}>{open ? <X size={24} /> : <MessageCircle size={26} />}</button>
    </>
  );
}
