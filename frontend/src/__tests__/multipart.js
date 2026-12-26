// Hand-rolled multipart/form-data encoder (jsdom and Node disagree about FormData/Blob classes).
export function multipart(parts) {
  const boundary = "----ipTest" + Math.random().toString(16).slice(2);
  const chunks = [];
  for (const p of parts) {
    const head = `--${boundary}\r\nContent-Disposition: form-data; name="${p.name}"` + (p.filename ? `; filename="${p.filename}"\r\nContent-Type: ${p.type || "application/octet-stream"}` : "") + "\r\n\r\n";
    chunks.push(Buffer.from(head), Buffer.isBuffer(p.value) ? p.value : Buffer.from(String(p.value)), Buffer.from("\r\n"));
  }
  chunks.push(Buffer.from(`--${boundary}--\r\n`));
  return { body: Buffer.concat(chunks), contentType: `multipart/form-data; boundary=${boundary}` };
}
