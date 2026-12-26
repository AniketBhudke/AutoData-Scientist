import { createContext, useCallback, useContext, useState } from "react";
import { AlertTriangle, X } from "lucide-react";

const Ctx = createContext(null);
export const useConfirm = () => useContext(Ctx);

export function ConfirmProvider({ children }) {
  const [state, setState] = useState(null);

  const confirm = useCallback((options) => {
    const opts = typeof options === "string" ? { message: options } : options;
    return new Promise((resolve) => {
      setState({
        title: opts.title || "Confirm action",
        message: opts.message || "Are you sure you want to continue?",
        confirmLabel: opts.confirmLabel || "Confirm",
        cancelLabel: opts.cancelLabel || "Cancel",
        danger: opts.danger !== false,
        resolve,
      });
    });
  }, []);

  const close = (result) => {
    if (state?.resolve) state.resolve(result);
    setState(null);
  };

  return (
    <Ctx.Provider value={confirm}>
      {children}
      {state && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="confirm-title" onClick={() => close(false)}>
          <div className="modal-card" onClick={(e) => e.stopPropagation()}>
            <div className="row between" style={{ marginBottom: 10 }}>
              <div className="row" style={{ gap: 10 }}>
                <span className={`modal-ico ${state.danger ? "danger" : ""}`}><AlertTriangle size={18} /></span>
                <h3 id="confirm-title">{state.title}</h3>
              </div>
              <button className="btn btn-ghost btn-sm" onClick={() => close(false)} aria-label="Close modal"><X size={16} /></button>
            </div>
            <p className="muted" style={{ marginBottom: 20 }}>{state.message}</p>
            <div className="row" style={{ justifyContent: "flex-end", gap: 8 }}>
              <button className="btn" onClick={() => close(false)}>{state.cancelLabel}</button>
              <button className={`btn ${state.danger ? "btn-danger-solid" : "btn-primary"}`} onClick={() => close(true)} autoFocus>
                {state.confirmLabel}
              </button>
            </div>
          </div>
        </div>
      )}
    </Ctx.Provider>
  );
}
