// Tiny, safe formatter for assistant text (no HTML injection): paragraphs, "- " bullets, **bold**.
function inline(s) {
  return s.split(/(\*\*[^*]+\*\*)/g).map((p, i) => (p.startsWith("**") && p.endsWith("**") ? <strong key={i}>{p.slice(2, -2)}</strong> : p));
}
export default function RichText({ text }) {
  const lines = String(text || "").split("\n");
  const out = []; let list = [];
  const flush = () => { if (list.length) { out.push(<ul key={`u${out.length}`}>{list.map((l, i) => <li key={i}>{inline(l)}</li>)}</ul>); list = []; } };
  lines.forEach((l) => { if (/^\s*[-•]\s+/.test(l)) list.push(l.replace(/^\s*[-•]\s+/, "")); else { flush(); if (l.trim()) out.push(<p key={`p${out.length}`}>{inline(l)}</p>); } });
  flush();
  return <>{out}</>;
}
