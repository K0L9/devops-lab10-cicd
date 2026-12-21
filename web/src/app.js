// Logika panelu w przeglądarce. Wszystkie wywołania idą przez bramkę nginx (ten sam host),
// więc nie trzeba CORS: /api/monolith/* -> monolit, /api/orders/* i /api/payments/* -> mikroserwisy.
import { COMPONENTS, escapeHtml, formatMoney, healthState, overallState, validateOrder } from "./lib.js";

const $ = (sel) => document.querySelector(sel);

async function getJson(url, options = {}) {
  const resp = await fetch(url, { headers: { "Content-Type": "application/json" }, ...options });
  let body = null;
  try { body = await resp.json(); } catch { /* np. 502 z bramki – brak JSON */ }
  return { status: resp.status, body, headers: resp.headers };
}

// ---------------------------------------------------------------- stan komponentów
async function refreshHealth() {
  const results = await Promise.all(COMPONENTS.map(async (c) => {
    try {
      const { status, body } = await getJson(`${c.base}/health`);
      return { ...c, state: healthState(status, body), body };
    } catch {
      return { ...c, state: "down", body: null };
    }
  }));

  $("#cards").innerHTML = results.map((r) => `
    <article class="card ${r.state}">
      <h3>${escapeHtml(r.name)}</h3>
      <p class="badge ${r.state}">${r.state}</p>
      <p>wersja <b>${escapeHtml(r.body?.version ?? "–")}</b></p>
      <p class="small">${escapeHtml(r.body?.hostname ?? "")}</p>
    </article>`).join("");

  const overall = overallState(results.map((r) => r.state));
  $("#overall").textContent = overall;
  $("#overall").className = `badge ${overall}`;
  $("#env").textContent = results.find((r) => r.body?.app_env)?.body.app_env ?? "?";
}

// ---------------------------------------------------------------- notatki (monolit)
async function loadNotes() {
  const { status, body } = await getJson("/api/monolith/api/notes");
  if (status !== 200) return;
  $("#notes").innerHTML = body.slice(-8).reverse()
    .map((n) => `<li>#${n.id} ${escapeHtml(n.text)}</li>`).join("");
}

$("#note-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const text = $("#note-text").value.trim();
  if (!text) return;
  await getJson("/api/monolith/api/notes", { method: "POST", body: JSON.stringify({ text }) });
  $("#note-text").value = "";
  loadNotes();
});

// ---------------------------------------------------------------- zamówienie + płatność (mikroserwisy)
function renderOrder(order, cache) {
  $("#order").innerHTML = `
    <p>Zamówienie <b>#${order.id}</b>: ${escapeHtml(order.product)} – ${formatMoney(order.amount)}</p>
    <p>status: <span class="badge">${escapeHtml(order.status)}</span>
       ${cache ? `<span class="small">(X-Cache: ${escapeHtml(cache)})</span>` : ""}</p>
    ${order.status === "new" ? '<button id="pay">Zapłać BLIK</button>' : ""}`;
  $("#pay")?.addEventListener("click", () => pay(order));
}

async function pay(order) {
  await getJson("/api/payments/payments", {
    method: "POST",
    body: JSON.stringify({ order_id: order.id, amount: order.amount, method: "blik" }),
  });
  const { body, headers } = await getJson(`/api/orders/orders/${order.id}`);
  renderOrder(body, headers.get("X-Cache"));
}

$("#order-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(event.target));
  const errors = validateOrder(data);
  $("#order-errors").textContent = errors.join(" · ");
  if (errors.length) return;
  const { status, body } = await getJson("/api/orders/orders", {
    method: "POST",
    body: JSON.stringify({ ...data, quantity: 1, amount: Number(data.amount) }),
  });
  if (status === 201) renderOrder(body);
  else $("#order-errors").textContent = body?.error ?? `błąd ${status}`;
});

// ---------------------------------------------------------------- start
refreshHealth();
loadNotes();
setInterval(refreshHealth, 10000);

// Service worker = tryb offline i możliwość instalacji jako aplikacja mobilna (PWA)
if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("sw.js").catch(() => {});
}
