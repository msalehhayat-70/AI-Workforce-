/** Frontend ka code padh kar khatarnak aadaton ki jaanch (chalaye baghair). */
import assert from "node:assert/strict";
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, sep } from "node:path";
import { test } from "node:test";

const SRC = join(import.meta.dirname, "..", "src");
function walk(dir: string): string[] {
  return readdirSync(dir).flatMap((n) => { const p = join(dir, n); return statSync(p).isDirectory() ? walk(p) : [p]; });
}
const FILES = walk(SRC).filter((p) => /\.(ts|tsx)$/.test(p));
const read = (p: string) => readFileSync(p, "utf8");
const strip = (s: string) => s.replace(/\/\*[\s\S]*?\*\//g, "").replace(/(^|[^:])\/\/.*$/gm, "$1");
const offenders = (re: RegExp) => FILES.filter((p) => re.test(strip(read(p)))).map((p) => p.slice(SRC.length + 1));

test("there is code to scan", () => assert.ok(FILES.length > 40));

test("no way to inject HTML or run strings as code", () => {
  assert.deepEqual(offenders(/dangerouslySetInnerHTML|\.innerHTML\s*=|\.outerHTML\s*=|insertAdjacentHTML|document\.write\s*\(/), []);
  assert.deepEqual(offenders(/\beval\s*\(|new\s+Function\s*\(|setTimeout\s*\(\s*["'`]|setInterval\s*\(\s*["'`]/), []);
});

test("tokens and passwords are never put in browser storage", () => {
  const using = offenders(/\b(localStorage|sessionStorage|indexedDB)\b/);
  for (const f of using) assert.doesNotMatch(strip(read(join(SRC, f))), /(token|password|secret|credential|authorization)/i, `${f} stores something secret-looking`);
  assert.deepEqual(offenders(/document\.cookie/), []);
});

test("links that open a new tab protect the opener", () => {
  for (const p of FILES) {
    for (const m of strip(read(p)).matchAll(/<a\b[^>]*target=["']_blank["'][^>]*>/g)) assert.match(m[0], /rel=["'][^"']*noopener/, `${p}: ${m[0].slice(0, 60)}`);
  }
});

test("no hard-coded secrets or private keys", () => {
  // Comments mein bhi: chhupi hui key bhi key hai (isliye strip() nahi).
  const re = /sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|tvly-[A-Za-z0-9]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{30,}/;
  assert.deepEqual(FILES.filter((p) => re.test(read(p))).map((p) => p.slice(SRC.length + 1)), []);
});

test("the API client only talks to our own API and always includes credentials the same way", () => {
  const c = strip(read(join(SRC, "api", "client.ts")));
  assert.match(c, /credentials:\s*"include"/); assert.doesNotMatch(c, /fetch\(\s*["'`]https?:\/\//);
  assert.deepEqual(FILES.filter((p) => /\bfetch\(/.test(strip(read(p)))).map((p) => p.slice(SRC.length + 1).split(sep).join("/")).sort(), ["api/client.ts"]);
});

test("server text is shown as text (React escapes it) and never turned into a URL for navigation without a check", () => {
  assert.deepEqual(offenders(/window\.location\s*(\.href)?\s*=\s*(?!["'`]\/)/), []);
  assert.deepEqual(offenders(/href=\{[^}]*(\.url|\.link|\.href)\b[^}]*\}/), []);
});

test("index.html has no inline script, so the nginx CSP (script-src 'self') does not break the theme", () => {
  const html = readFileSync(join(import.meta.dirname, "..", "index.html"), "utf8");
  const tags = [...html.matchAll(/<script\b([^>]*)>/g)].map((m) => m[1]);
  assert.ok(tags.length >= 1);
  for (const attrs of tags) assert.match(attrs, /\bsrc=/, "an inline <script> would be blocked by the CSP");
  assert.match(html, /src="\/theme-init\.js"/);
  assert.ok(statSync(join(import.meta.dirname, "..", "public", "theme-init.js")).isFile());
});

test("nginx CSP forbids inline and eval scripts and framing", () => {
  const conf = readFileSync(join(import.meta.dirname, "..", "nginx.conf"), "utf8");
  const policies = [...conf.matchAll(/Content-Security-Policy "([^"]+)"/g)].map((m) => m[1]);
  assert.ok(policies.length >= 1);
  for (const p of policies) {
    assert.match(p, /script-src 'self'(;|$)/);
    assert.match(p, /frame-ancestors 'none'/);
    assert.doesNotMatch(p, /unsafe-eval/);
  }
});
