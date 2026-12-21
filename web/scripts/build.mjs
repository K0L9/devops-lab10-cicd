// Build frontendu: src/ -> dist/ z wstawioną wersją i commitem.
//   APP_VERSION=1.2.0 GIT_SHA=abc123 npm run build
// Wynik (dist/) to artefakt: trafia do obrazu nginx i jako web-dist.zip do GitHub Release.
import { cpSync, mkdirSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const version = process.env.APP_VERSION || "dev";
const sha = (process.env.GIT_SHA || "local").slice(0, 7);
const src = "src";
const dist = "dist";

rmSync(dist, { recursive: true, force: true });
mkdirSync(dist);
cpSync(src, dist, { recursive: true });

// podmiana znaczników __APP_VERSION__ i __GIT_SHA__ w plikach tekstowych
for (const file of readdirSync(dist)) {
  if (!/\.(html|js)$/.test(file)) continue;
  const path = join(dist, file);
  const text = readFileSync(path, "utf8")
    .replaceAll("__APP_VERSION__", version)
    .replaceAll("__GIT_SHA__", sha);
  writeFileSync(path, text);
}

// version.json – po wdrożeniu skrypt deploy sprawdza, czy bramka serwuje właściwą wersję
const info = { component: "web", version, commit: sha, built_at: new Date().toISOString() };
writeFileSync(join(dist, "version.json"), JSON.stringify(info, null, 2) + "\n");

console.log(`Zbudowano dist/ (wersja ${version}, commit ${sha}):`);
for (const file of readdirSync(dist)) console.log("  " + file);
