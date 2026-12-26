/** End-to-end smoke test: renders the real React app against a live backend (set E2E_API=http://localhost:8000). */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { beforeAll, describe, expect, it } from "vitest";
import { fetch as ufetch } from "undici";
import { multipart } from "./multipart";
import App from "../App";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";

const API = process.env.E2E_API;
const SAMPLES = join(process.cwd(), "..", "data", "sample");
const j = async (path, { method = "GET", body, token } = {}) => {
  const r = await ufetch(API + path, { method, headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) }, body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error(`${path} -> ${r.status} ${await r.text()}`);
  return r.json();
};
const up = async (file, name, token) => { const m = multipart([{ name: "file", filename: file, type: "text/csv", value: readFileSync(join(SAMPLES, file)) }, { name: "name", value: name }]);
  const r = await ufetch(API + "/api/datasets/upload", { method: "POST", body: m.body, headers: { Authorization: `Bearer ${token}`, "Content-Type": m.contentType } }); if (!r.ok) throw new Error(await r.text()); return r.json(); };

let token, sales;
beforeAll(async () => {
  await ufetch(API + "/api/auth/register", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name: "E2E Admin", email: "e2e@example.com", password: "Password123" }) });
  token = (await j("/api/auth/login", { method: "POST", body: { email: "e2e@example.com", password: "Password123" } })).access_token;
  sales = await up("company_sales_sample.csv", "company_sales", token);
  await j("/api/ml/train", { method: "POST", token, body: { dataset_id: sales.id, task: "regression", target: "profit", tune: false } });
  await j("/api/ml/train", { method: "POST", token, body: { dataset_id: sales.id, task: "forecasting", target: "sales", date_column: "order_date", horizon: 3 } });
  const churn = await up("telco_churn_sample.csv", "telco_churn", token);
  await j("/api/ml/train", { method: "POST", token, body: { dataset_id: churn.id, task: "classification", target: "churn", tune: false } });
  await j("/api/anomalies/detect", { method: "POST", token, body: { dataset_id: sales.id } });
  await j(`/api/recommendations/generate?dataset_id=${sales.id}`, { method: "POST", token, body: {} });
  await j("/api/reports/generate", { method: "POST", token, body: { dataset_id: sales.id, format: "pdf" } });
}, 180000);

const mount = (route, signedIn = true) => {
  if (signedIn) localStorage.setItem("ip_token", token);
  localStorage.setItem("ip_dataset", String(sales.id));
  return render(<MemoryRouter initialEntries={[route]}><ToastProvider><AuthProvider><App /></AuthProvider></ToastProvider></MemoryRouter>);
};
const noErrors = () => expect(document.body.textContent).not.toMatch(/Could not|went wrong|Cannot reach|Unexpected Application Error/);

describe.skipIf(!API)("React app against the live backend", () => {
  it("shows the login screen and signs in", async () => {
    mount("/", false);
    expect(await screen.findByText(/Turn raw data into decisions/)).toBeTruthy();
    fireEvent.change(screen.getByLabelText("Email"), { target: { value: "e2e@example.com" } });
    fireEvent.change(screen.getByLabelText("Password"), { target: { value: "Password123" } });
    fireEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("Auto-generated dashboard", {}, { timeout: 20000 })).toBeTruthy();
  });

  it("dashboard builds multiple charts automatically", async () => {
    const { container } = mount("/dashboard");
    await screen.findByText("What stands out", {}, { timeout: 30000 });
    await waitFor(() => expect(container.querySelectorAll(".chart-card").length).toBeGreaterThanOrEqual(9));
    expect(screen.getByText("Records")).toBeTruthy(); expect(screen.getByText(/Sales Over Time/i)).toBeTruthy(); expect(screen.getByText(/Seasonality/)).toBeTruthy();
    fireEvent.click(screen.getByRole("tab", { name: "Distributions" }));
    await waitFor(() => expect(container.querySelectorAll(".chart-card").length).toBeGreaterThanOrEqual(2));
    noErrors();
  });

  it.each([
    ["/datasets", "Your datasets"], ["/quality", "Validation findings"], ["/explore", "Automatically generated insights"], ["/ml", "Experiment history"],
    ["/predictions", "Predictions"], ["/anomalies", "Flagged records"], ["/recommendations", "Recommendations"], ["/reports", "Generated reports"],
    ["/monitor", "Model registry"], ["/settings", "Users & roles"],
  ])("renders %s", async (route, text) => {
    mount(route);
    expect((await screen.findAllByText(text, {}, { timeout: 30000 })).length).toBeGreaterThan(0);
    noErrors();
  });

  it("ML Studio trains a model and shows the leaderboard", async () => {
    mount("/ml");
    await screen.findByText("Experiment history", {}, { timeout: 30000 });
    fireEvent.change(screen.getByLabelText("Task"), { target: { value: "regression" } });
    fireEvent.change(screen.getByLabelText(/Target \/ measure/), { target: { value: "profit" } });
    fireEvent.change(screen.getByLabelText("Hyper-parameter tuning"), { target: { value: "off" } });
    fireEvent.click(screen.getByRole("button", { name: /Train & compare models/ }));
    expect(await screen.findByText("Model leaderboard", {}, { timeout: 150000 })).toBeTruthy();
    expect(screen.getByText(/Approve & promote/)).toBeTruthy();
  }, 180000);

  it("predictions page explains a single prediction", async () => {
    const models = await j(`/api/ml/models?dataset_id=${sales.id}`, { token });
    const reg = models.find((m) => m.task_type === "regression");
    mount("/predictions");
    await screen.findByLabelText("Model", {}, { timeout: 30000 });
    fireEvent.change(screen.getByLabelText("Model"), { target: { value: String(reg.id) } });
    await screen.findByText("Input record", {}, { timeout: 30000 });
    fireEvent.click(screen.getByRole("button", { name: /Predict & explain/ }));
    expect(await screen.findByText("Why this prediction?", {}, { timeout: 30000 })).toBeTruthy();
  });

  it("the assistant answers a data question with SQL, and the floating widget works everywhere", async () => {
    mount("/assistant");
    await screen.findByText(/Grounded on/, {}, { timeout: 30000 });
    fireEvent.click(await screen.findByText("Which region has the highest sales?"));
    expect(await screen.findByText(/West ranks first/, {}, { timeout: 30000 })).toBeTruthy();
    expect(screen.getByText(/Generated SQL/)).toBeTruthy();
    const box = screen.getByLabelText("Message");
    fireEvent.change(box, { target: { value: "Predict next month's sales" } });
    fireEvent.click(screen.getByRole("button", { name: "Send" }));
    expect(await screen.findByText(/Forecast for/, {}, { timeout: 60000 })).toBeTruthy();
  });

  it("floating chat widget opens on the dashboard", async () => {
    mount("/dashboard");
    await screen.findByText("What stands out", {}, { timeout: 30000 });
    fireEvent.click(screen.getByLabelText("Open AI assistant"));
    const dlg = await screen.findByRole("dialog", { name: "AI assistant" });
    expect(within(dlg).getByText(/Hi! I'm your data analyst/)).toBeTruthy();
  });

  it("uploading a file creates a dataset and lands on its dashboard", async () => {
    mount("/datasets");
    await screen.findByText("Upload a file", {}, { timeout: 30000 });
    const input = screen.getByTestId("file-input");
    const csv = "region,amount,day\n" + Array.from({ length: 80 }, (_, i) => `${["N", "S", "E"][i % 3]},${100 + i * 3},2025-01-${String((i % 28) + 1).padStart(2, "0")}`).join("\n");
    fireEvent.change(input, { target: { files: [new File([csv], "tiny.csv", { type: "text/csv" })] } });
    fireEvent.click(await screen.findByRole("button", { name: /Upload & analyse/ }));
    expect(await screen.findByText("Auto-generated dashboard", {}, { timeout: 40000 })).toBeTruthy();
    expect((await screen.findAllByText("tiny", {}, { timeout: 20000 })).length).toBeGreaterThan(0);
  });
});
