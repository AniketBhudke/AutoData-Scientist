import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { BarChart3, Bot, Radar, ShieldCheck, Sparkles } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { Alert, Button, Field, Input } from "../components/ui";

export default function Login() {
  const { login, register, forgotPassword, resetPassword } = useAuth();
  const navigate = useNavigate();
  const [accountType, setAccountType] = useState("user");
  const [mode, setMode] = useState("login");
  const [f, setF] = useState({ name: "", email: "", password: "", confirmPassword: "", totp: "" });
  const [need2fa, setNeed2fa] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [err, setErr] = useState(""); const [ok, setOk] = useState(""); const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setF({ ...f, [k]: e.target.value });
  const changeAccountType = (type) => {
    setAccountType(type);
    setMode("login");
    setErr("");
    setOk("");
  };
  const submit = async (e) => {
    e.preventDefault(); setErr(""); setOk(""); setBusy(true);
    try {
      if (mode === "register") {
        await register(f.name, f.email, f.password);
        const signedIn = await login(f.email, f.password, "user");
        navigate(signedIn.role === "admin" ? "/admin/dashboard" : "/dashboard", { replace: true });
      } else if (mode === "forgot") {
        const response = await forgotPassword(f.email);
        if (response.reset_token) {
          setResetToken(response.reset_token);
          setMode("reset");
          setOk("A local reset token was created. Enter your new password.");
        } else {
          setOk(response.message);
        }
      } else if (mode === "reset") {
        if (f.password !== f.confirmPassword) throw new Error("Passwords do not match");
        await resetPassword(resetToken, f.password);
        setMode("login");
        setOk("Password updated. You can now sign in.");
        setF({ name: "", email: f.email, password: "", confirmPassword: "" });
      } else {
        const signedIn = await login(f.email, f.password, accountType, f.totp);
        navigate(signedIn.role === "admin" ? "/admin/dashboard" : "/dashboard", { replace: true });
      }
    } catch (x) {
      if (String(x.message).toLowerCase().includes("2fa")) setNeed2fa(true);
      setErr(x.message);
    } finally { setBusy(false); }
  };
  const title = mode === "register" ? "Create your user account"
    : mode === "forgot" ? "Forgot your password?"
    : mode === "reset" ? "Reset your password"
    : accountType === "admin" ? "Administrator login" : "Welcome back";
  const subtitle = mode === "register" ? "Create a user account to sign in."
    : mode === "forgot" ? "Enter your email to create a password reset request."
    : mode === "reset" ? "Choose a new password for your account."
    : accountType === "admin" ? "Sign in with an administrator account." : "Sign in to continue.";
  const actionLabel = mode === "register" ? "Create account"
    : mode === "forgot" ? "Request reset"
    : mode === "reset" ? "Update password"
    : "Sign in";
  return (
    <div className="auth">
      <section className="auth-art">
        <div className="brand" style={{ padding: 0 }}><div className="brand-mark"><Radar size={19} color="#fff" /></div>IntelliPulse AI</div>
        <h1>Turn raw data into decisions you can trust.</h1>
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          <li><BarChart3 size={16} style={{ verticalAlign: -3 }} /> Upload a file and get an instant multi-chart dashboard</li>
          <li><Sparkles size={16} style={{ verticalAlign: -3 }} /> AutoML for prediction, forecasting and segmentation</li>
          <li><Bot size={16} style={{ verticalAlign: -3 }} /> An AI analyst that answers with validated, read-only SQL</li>
          <li><ShieldCheck size={16} style={{ verticalAlign: -3 }} /> Explainable models, anomaly review and drift monitoring</li>
        </ul>
      </section>
      <section className="auth-form">
        <form onSubmit={submit} className="stack" aria-label={actionLabel}>
          <div><h1 style={{ fontSize: "1.5rem" }}>{title}</h1><p className="muted">{subtitle}</p></div>
          {mode === "login" && <div className="auth-switch" role="group" aria-label="Account type">
            <button type="button" className={accountType === "user" ? "active" : ""} onClick={() => changeAccountType("user")}>User</button>
            <button type="button" className={accountType === "admin" ? "active" : ""} onClick={() => changeAccountType("admin")}>Admin</button>
          </div>}
          {mode === "register" && <Field label="Full name"><Input value={f.name} onChange={set("name")} required minLength={2} autoComplete="name" /></Field>}
          {mode !== "reset" && <Field label="Email"><Input type="email" value={f.email} onChange={set("email")} required autoComplete="email" /></Field>}
          {(mode === "login" || mode === "register" || mode === "reset") && <Field label="Password" hint={mode !== "login" ? "At least 8 characters with letters and digits." : undefined}>
            <Input type="password" value={f.password} onChange={set("password")} required minLength={8} autoComplete={mode === "login" ? "current-password" : "new-password"} />
          </Field>}
          {mode === "reset" && <Field label="Confirm password"><Input type="password" value={f.confirmPassword} onChange={set("confirmPassword")} required minLength={8} autoComplete="new-password" /></Field>}
          {mode === "login" && need2fa && <Field label="2FA Verification Code" hint="Enter the 6-digit code from your authenticator app."><Input value={f.totp} onChange={set("totp")} maxLength={6} placeholder="123456" autoFocus /></Field>}
          {err && <Alert tone="danger">{err}</Alert>}{ok && <Alert tone="success">{ok}</Alert>}
          <Button variant="primary" type="submit" loading={busy}>{actionLabel}</Button>
          <p className="small muted" style={{ textAlign: "center" }}><Link to="/">Home</Link> · <Link to="/status">System status</Link></p>
          {mode === "login" && accountType === "user" && <p className="small muted" style={{ textAlign: "center" }}>
            <a href="#" onClick={(e) => { e.preventDefault(); setMode("forgot"); setErr(""); setOk(""); }}>Forgot password?</a>
          </p>}
          {mode === "login" && accountType === "user" && <p className="small muted" style={{ textAlign: "center" }}>
            New here? <a href="#" onClick={(e) => { e.preventDefault(); setMode("register"); setErr(""); setOk(""); }}>Create an account</a>
          </p>}
          {mode !== "login" && <p className="small muted" style={{ textAlign: "center" }}>
            <a href="#" onClick={(e) => { e.preventDefault(); setMode("login"); setErr(""); setOk(""); }}>Back to sign in</a>
          </p>}
        </form>
      </section>
    </div>
  );
}
