// Starts Paper Desk. When an update arrived in pieces, the files don't fit together: then they are all fetched again, once.
const KEY = "paper-desk-again", tried = { get: () => { try { return sessionStorage.getItem(KEY); } catch { return "no"; } }, set: (v) => { try { if (v) sessionStorage.setItem(KEY, v); else sessionStorage.removeItem(KEY); } catch { /* a private tab */ } } };
export const torn = (e) => /does ?n.t provide an export|does not provide an export|not found: |importing a module script failed|dynamically imported module|importing binding name/i.test(e?.message || ""); // how Safari, Chrome and Firefox say it
export async function mend() { // true when the page is about to load again
  if (tried.get()) { tried.set(""); return false; } tried.set("1"); try {
    const here = new URL("./", import.meta.url), page = new URL("../", here), names = [...new Set((await (await fetch(new URL("sw.js", page), { cache: "reload" })).text()).match(/paper\/[\w-]+\.(?:js|css)/g) || [])], all = await Promise.all([page, ...names.map((n) => new URL(n, page))].map((u) => fetch(u, { cache: "reload" })));
    if (!names.length || !all.every((r) => r.ok)) return false; for (const r of await navigator.serviceWorker?.getRegistrations?.() || []) if (r.scope === page.href) await r.unregister(); for (const k of await self.caches?.keys() || []) if (k.startsWith("paper-desk-") && !k.includes("-lib-")) await caches.delete(k); location.reload(); return true;
  } catch { return false; } // no connection
}
import("./app.js").then(() => setTimeout(() => tried.set(""), 20000), async (e) => {
  console.warn("Paper Desk didn't start:", e); if (await mend()) return;
  const b = document.createElement("button"), h = document.createElement("h1"), p = document.createElement("p"); h.textContent = "Paper Desk didn't start"; p.textContent = "Check the connection, then load it again. Your pages are still on this device."; b.className = "btn main"; b.textContent = "Load it again"; b.onclick = () => { tried.set(""); location.reload(); }; document.getElementById("main").replaceChildren(h, p, b);
});
