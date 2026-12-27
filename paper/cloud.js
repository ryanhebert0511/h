// In the copy on claude.ai: Claude itself, Google Calendar and Google Drive, each only when a button is tapped.
// On the public page none of this exists and nothing leaves the phone.
export const cloud = { claude: null, pictures: false, mcp: null, downloads: null, inClaude: false };
const plain = (e) => e?.code === "not_granted" ? "You said no to that, so nothing was sent." : e?.code === "rate_limited" ? "Claude is busy. Wait a minute and try again." : e?.code === "server_not_connected" || /not.?connected/i.test(e?.message || "") ? "That connector isn't connected in your Claude settings yet." : (e?.message || String(e)).slice(0, 300);
export async function begin(changed) {
  if (!self.claude?.use) return; cloud.inClaude = true; changed();
  const take = async (name, then) => { try { const x = await self.claude.use(name); if (x) { await then(x); changed(); } } catch { /* stays off */ } };
  take("downloads", (d) => { cloud.downloads = d; }); take("mcp", (m) => { cloud.mcp = m; }); take("sample", async (s) => { cloud.claude = s; try { cloud.pictures = !!(await s.limits()).images; } catch { cloud.pictures = false; } });
}
export async function ask(prompt, { images = [], onText, signal } = {}) { if (!cloud.claude) throw new Error("Claude isn't available on this page."); try { const r = await cloud.claude([{ role: "user", content: prompt }], { modelTier: "default", ...(images.length && cloud.pictures ? { images } : {}), onText: (x) => onText?.(x.text), signal }); return r.text; } catch (e) { throw new Error(plain(e)); } }
// A whole day begins at midnight; its reminder comes at nine in the morning instead.
export async function addToCalendar(e, remind) {
  const next = (iso) => { const [y, m, d] = iso.split("-").map(Number); return new Date(Date.UTC(y, m - 1, d + 1)).toISOString().slice(0, 10); }, end = e.time ? (() => { const [h, m] = e.time.split(":"); return h === "23" ? `${next(e.iso)}T00:${m}:00` : `${e.iso}T${String(+h + 1).padStart(2, "0")}:${m}:00`; })() : "";
  const args = { summary: e.title.slice(0, 250), description: (e.note || "").slice(0, 2000), ...(e.time ? { startTime: `${e.iso}T${e.time}:00`, endTime: end } : { allDay: true, startTime: `${e.iso}T00:00:00`, endTime: `${next(e.iso)}T00:00:00` }), ...(remind > 0 ? { overrideReminders: [{ method: "popup", minutes: remind * 1440 - (e.time ? 0 : 540) }] } : {}) };
  try { await cloud.mcp.callTool("Google Calendar", "create_event", args); } catch (x) { throw new Error(plain(x)); }
}
export async function toDrive(name, blob) { const b = new Uint8Array(await blob.arrayBuffer()); if (b.length > 7e6) throw new Error("This file is too big to send to Drive from here. Save it, then add it in the Drive app."); let s = ""; for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768)); try { await cloud.mcp.callTool("Google Drive", "create_file", { title: name, base64Content: btoa(s), contentMimeType: blob.type || "application/octet-stream", disableConversionToGoogleType: true }); } catch (x) { throw new Error(plain(x)); } }
