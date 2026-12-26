import { afterEach, vi } from "vitest";
import { cleanup } from "@testing-library/react";
import { fetch as ufetch } from "undici";
import { multipart } from "./multipart";

// recharts needs ResizeObserver; jsdom has no layout engine
globalThis.ResizeObserver = class { observe() {} unobserve() {} disconnect() {} };
window.HTMLElement.prototype.scrollIntoView = vi.fn();
window.scrollTo = vi.fn();
window.matchMedia = window.matchMedia || ((q) => ({ matches: false, media: q, addEventListener() {}, removeEventListener() {}, addListener() {}, removeListener() {} }));

const readBlob = (v) => new Promise((res) => { const r = new FileReader(); r.onload = () => res(Buffer.from(r.result)); r.readAsArrayBuffer(v); });

// Node's fetch cannot serialise jsdom's FormData: encode it ourselves so UI uploads work in tests
globalThis.fetch = async (url, init = {}) => {
  const b = init.body;
  if (b && b.constructor?.name === "FormData") {
    const parts = [];
    for (const [name, v] of b.entries()) parts.push(v && typeof v === "object" && "name" in v ? { name, filename: v.name, type: v.type, value: await readBlob(v) } : { name, value: v });
    const m = multipart(parts);
    init = { ...init, body: m.body, headers: { ...(init.headers || {}), "Content-Type": m.contentType } };
  }
  return ufetch(url, init);
};
afterEach(() => { cleanup(); localStorage.clear(); });
