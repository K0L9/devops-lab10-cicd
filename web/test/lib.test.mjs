// Testy jednostkowe frontendu – wbudowany runner Node (node --test), bez zależności npm.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { COMPONENTS, escapeHtml, formatMoney, healthState, overallState, validateOrder } from "../src/lib.js";

describe("healthState", () => {
  it("200 + status ok -> ok", () => assert.equal(healthState(200, { status: "ok" }), "ok"));
  it("503 z treścią -> degraded (serwis żyje, baza nie)", () =>
    assert.equal(healthState(503, { status: "degraded" }), "degraded"));
  it("502 z bramki bez JSON -> down", () => assert.equal(healthState(502, null), "down"));
  it("brak odpowiedzi -> down", () => assert.equal(healthState(0, null), "down"));
});

describe("overallState", () => {
  it("wszystko ok -> ok", () => assert.equal(overallState(["ok", "ok", "ok"]), "ok"));
  it("najgorszy stan wygrywa", () => {
    assert.equal(overallState(["ok", "degraded"]), "degraded");
    assert.equal(overallState(["ok", "degraded", "down"]), "down");
  });
  it("pusta lista -> down", () => assert.equal(overallState([]), "down"));
});

describe("formatMoney", () => {
  it("separator tysięcy i przecinek", () => assert.equal(formatMoney(1234.5), "1 234,50 zł"));
  it("niepoprawna wartość", () => assert.equal(formatMoney("abc"), "–"));
});

describe("validateOrder", () => {
  const good = { customer: "Jan", email: "jan@example.com", product: "Mysz", amount: "10" };
  it("poprawne dane", () => assert.deepEqual(validateOrder(good), []));
  it("zły e-mail i kwota", () =>
    assert.deepEqual(validateOrder({ ...good, email: "jan", amount: "0" }),
      ["Niepoprawny e-mail", "Kwota musi być większa od zera"]));
});

describe("escapeHtml", () => {
  it("neutralizuje znaczniki", () =>
    assert.equal(escapeHtml('<img src=x onerror="alert(1)">'),
      "&lt;img src=x onerror=&quot;alert(1)&quot;&gt;"));
});

describe("COMPONENTS", () => {
  it("każdy komponent ma ścieżkę w bramce /api/...", () =>
    COMPONENTS.forEach((c) => assert.match(c.base, /^\/api\/[a-z]+$/)));
});
