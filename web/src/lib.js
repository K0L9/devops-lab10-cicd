// Czyste funkcje pomocnicze panelu (bez DOM i sieci) – dzięki temu da się je
// przetestować jednostkowo w Node (`npm test`) i użyć w przeglądarce (app.js).

/** Komponenty systemu: nazwa wyświetlana + ścieżka w bramce nginx. */
export const COMPONENTS = [
  { id: "monolith", name: "Monolit (notatki)", base: "/api/monolith" },
  { id: "orders", name: "Mikroserwis: zamówienia", base: "/api/orders" },
  { id: "payments", name: "Mikroserwis: płatności", base: "/api/payments" },
];

/** Odpowiedź /health -> stan karty: "ok" | "degraded" | "down". */
export function healthState(httpStatus, body) {
  if (!httpStatus || (httpStatus >= 500 && !body)) return "down";
  if (httpStatus === 200 && body && body.status === "ok") return "ok";
  return "degraded";
}

/** Stan całego systemu = najgorszy stan składowych. */
export function overallState(states) {
  if (states.length === 0) return "down";
  if (states.includes("down")) return "down";
  if (states.includes("degraded")) return "degraded";
  return "ok";
}

/** Kwota w złotych z dwoma miejscami po przecinku: 1234.5 -> "1 234,50 zł". */
export function formatMoney(amount) {
  const value = Number(amount);
  if (!Number.isFinite(value)) return "–";
  const [int, frac] = value.toFixed(2).split(".");
  return `${int.replace(/\B(?=(\d{3})+(?!\d))/g, " ")},${frac} zł`;
}

/** Walidacja formularza zamówienia – zwraca listę błędów (pusta = OK). */
export function validateOrder({ customer, email, product, amount }) {
  const errors = [];
  if (!customer || !customer.trim()) errors.push("Podaj imię i nazwisko");
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email || "")) errors.push("Niepoprawny e-mail");
  if (!product || !product.trim()) errors.push("Podaj produkt");
  if (!(Number(amount) > 0)) errors.push("Kwota musi być większa od zera");
  return errors;
}

/** Bezpieczne wstawianie tekstu do HTML (ochrona przed XSS w liście notatek). */
export function escapeHtml(text) {
  return String(text)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
