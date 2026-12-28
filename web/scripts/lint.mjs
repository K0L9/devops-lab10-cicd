// Prosty lint bez zewnętrznych pakietów:
//  1) `node --check` – błędy składni w każdym pliku .js/.mjs,
//  2) poprawność JSON manifestu PWA,
//  3) zakaz `innerHTML` z niezabezpieczonymi danymi jest trudny do wykrycia –
//     dlatego wymagamy, by app.js importował escapeHtml (ochrona przed XSS).
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";

let errors = 0;
const files = ["src", "scripts", "test"].flatMap((dir) =>
  readdirSync(dir).filter((f) => /\.(m?js)$/.test(f)).map((f) => join(dir, f)));

for (const file of files) {
  try {
    execFileSync(process.execPath, ["--check", file], { stdio: "pipe" });
    console.log(`ok    ${file}`);
  } catch (err) {
    errors++;
    console.error(`BŁĄD  ${file}\n${err.stderr}`);
  }
}

try {
  JSON.parse(readFileSync("src/manifest.webmanifest", "utf8"));
  console.log("ok    src/manifest.webmanifest (JSON)");
} catch (err) {
  errors++;
  console.error(`BŁĄD  manifest.webmanifest: ${err.message}`);
}

if (!readFileSync("src/app.js", "utf8").includes("escapeHtml")) {
  errors++;
  console.error("BŁĄD  app.js nie używa escapeHtml – ryzyko XSS");
}

// formularze z danymi osobowymi nie mogą używać GET (bez JS dane trafiłyby do URL – alert ZAP 10024)
const html = readFileSync("src/index.html", "utf8");
for (const form of html.match(/<form[^>]*>/g) ?? []) {
  if (!/method="post"/.test(form)) {
    errors++;
    console.error(`BŁĄD  index.html: ${form} – brak method="post"`);
  }
}

if (errors) {
  console.error(`\nLint: ${errors} błąd(ów)`);
  process.exit(1);
}
console.log(`\nLint: ${files.length + 1} plików bez błędów`);
