// Vérifie les traductions : textes t()/tk()/plural() sans traduction anglaise, traductions inutilisées,
// et textes français visibles oubliés (non passés par t()).  Usage : npm run i18n:check
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../src/", import.meta.url));
const files = [];
(function walk(d) {
  for (const f of readdirSync(d)) {
    const p = join(d, f);
    if (statSync(p).isDirectory()) walk(p);
    else if (/\.(tsx?|mts)$/.test(f) && !p.includes("locales")) files.push(p);
  }
})(root);

const STR = String.raw`"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\.)*'|\x60(?:[^\x60\\$]|\\.)*\x60`;
const unq = (s) => {
  const q = s[0];
  const body = s.slice(1, -1);
  if (q === '"') return JSON.parse(s);
  return body.replace(/\\(.)/g, "$1");
};
// Noms propres et marques : jamais traduits.
const KEEP = new Set(["Sahaza Group", "-IA", "Français", "English", "sahaza-group.com", "SAH-IA OCR", "OCR Assistant"]);
const used = new Map();
const suspects = [];
for (const f of files) {
  // commentaires retirés (exemples de documentation)
  const src = readFileSync(f, "utf8")
    .split("\n")
    .map((l) => (/^\s*(\/\/|\*|\/\*)/.test(l) ? "" : l))
    .join("\n");
  const rel = relative(root, f);
  for (const m of src.matchAll(new RegExp(String.raw`\b(?:t|tk)\(\s*(${STR})`, "g"))) used.set(unq(m[1]), rel);
  for (const m of src.matchAll(new RegExp(String.raw`\bplural\(\s*[^,]+,\s*(${STR})\s*,\s*(${STR})`, "g"))) {
    used.set(unq(m[1]), rel);
    used.set(unq(m[2]), rel);
  }
  // textes probablement visibles et non traduits
  src.split("\n").forEach((line, i) => {
    if (/^\s*(\/\/|\*|\/\*|import )/.test(line) || line.includes("i18n-ignore") || /[(<]e: React\./.test(line)) return;
    const jsxText = line.match(/(?<![=-])>\s*([^<>{}]*[A-Za-zÀ-ÿ]{2,}[^<>{}]*?)\s*(<|$)/);
    const attr = line.match(/\b(?:placeholder|title|aria-label|label|alt|text|subtitle|eyebrow|hint)=\s*"([^"]*[A-Za-zÀ-ÿ]{2,}[^"]*)"/);
    const accents = line.match(/(["'`])([^"'`]*[À-ÿ][^"'`]*)\1/);
    const hit = (jsxText && !/^\s*[\w.]+\s*\)?\s*$/.test(jsxText[1]) && !/=>|&&|\|\||\?|;$/.test(jsxText[1]) && jsxText[1]) || (attr && attr[1]);
    const acc = accents && !/\bt\(|\btk\(|\bplural\(/.test(line) && accents[2];
    const txt = (hit || acc || "").trim();
    if (KEEP.has(txt) || /^\(?["'`/]/.test(txt)) return; // marque, ou appel générique api<T>("…")
    if (txt && !/\bt\(|\btk\(|\bplural\(/.test(line)) suspects.push(`${rel}:${i + 1}  ${(hit || acc).trim().slice(0, 90)}`);
  });
}

const enSrc = readFileSync(join(root, "locales", "en.ts"), "utf8");
const enKeys = new Set([...enSrc.matchAll(/^\s*("(?:[^"\\]|\\.)*")\s*:/gm)].map((m) => JSON.parse(m[1])));
const missing = [...used.keys()].filter((k) => !enKeys.has(k));
const unused = [...enKeys].filter((k) => !used.has(k));

console.log(`${used.size} textes traduisibles, ${enKeys.size} traductions anglaises.`);
if (missing.length) console.log(`\nSans traduction anglaise (${missing.length}) :\n` + missing.map((k) => `  ${JSON.stringify(k)}  (${used.get(k)})`).join("\n"));
if (unused.length) console.log(`\nTraductions inutilisées (${unused.length}) :\n` + unused.map((k) => `  ${JSON.stringify(k)}`).join("\n"));
if (suspects.length) console.log(`\nTextes peut-être oubliés (${suspects.length}) :\n` + suspects.map((s) => "  " + s).join("\n"));
process.exit(missing.length ? 1 : 0);
