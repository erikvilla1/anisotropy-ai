/** Loaded before a test file (`node --import`), for tests/long-messages.test.ts: it keeps every pattern the site's code in lib/ searches a text with, however it is put
 * together, and when the file has run it tries each on long repeated text. A pattern that has not gone through all of it after its time is written to PATTERNS_OUT. */
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { QUICK, SIZES, TEXTS } from "./long-texts.mjs";

const kept = new Map(), met = new WeakSet(), P = RegExp.prototype;
let on = true;
function keep(pattern) {
  if (!on || met.has(pattern)) return;
  met.add(pattern);
  on = false;
  try {
    const flags = pattern.flags.replace(/[gd]/g, ""), key = `${flags}/${pattern.source}`;
    if (!kept.has(key)) kept.set(key, { flags, source: pattern.source, at: /\/(lib\/[\w-]+\.ts:\d+)/.exec(new Error().stack ?? "")?.[1] ?? null });
  } finally { on = true; }
}
const names = ["exec", "test", ...["match", "matchAll", "replace", "search", "split"].map((name) => Symbol[name])];
const plain = names.map((name) => [name, Object.getOwnPropertyDescriptor(P, name)]);
for (const [name, was] of plain) Object.defineProperty(P, name, { ...was, value: function (...given) { keep(this); return was.value.apply(this, given); } });

process.on("exit", () => {
  on = false;
  for (const [name, was] of plain) Object.defineProperty(P, name, was);
  const box = vm.createContext({ pattern: null, texts: Object.entries(TEXTS), sizes: SIZES, quick: QUICK, at: "", now: () => performance.now() }), slow = [];
  // a sticky pattern is asked at one place of a text, so for it the run begins there
  const search = new vm.Script(`for (const [name, long] of texts) for (const size of sizes) {
    at = size + " characters of " + name;
    const text = (pattern.sticky ? "" : "What is ") + long.slice(0, size) + " the load here?", from = now();
    text.replace(pattern, "_");
    if (size > sizes[0] && now() - from < quick) break;
  }`);
  let tried = 0, most = 0;
  for (const { flags, source, at } of kept.values()) {
    if (!at) continue; // a library's own
    if (process.env.PATTERNS_SEEN) { // one that another test file has tried is not tried again
      try { fs.writeFileSync(path.join(process.env.PATTERNS_SEEN, hash(`${flags}/${source}`)), "", { flag: "wx" }); } catch { continue; }
    }
    tried += 1;
    box.pattern = new RegExp(source, `${flags}g`);
    const limit = Number(process.env.PATTERNS_MS), from = process.cpuUsage().user; // the processor's time, so that other tests beside this one add none
    let ended = true;
    try { search.runInContext(box, { timeout: 5 * limit }); } catch { ended = false; }
    const took = (process.cpuUsage().user - from) / 1000;
    most = Math.max(most, took);
    if (process.env.PATTERNS_SAY && took > 500) console.error("PATTERN", at, Math.round(took));
    if (!ended || took > limit) slow.push({ at, text: ended ? `all, ${Math.round(took)} ms` : box.at, source: source.slice(0, 300) });
  }
  fs.writeFileSync(path.join(process.env.PATTERNS_OUT, `${process.pid}.json`), JSON.stringify({ tried, most, slow }));
});

function hash(text) { // two numbers of 32 bits, enough to tell a few thousand patterns apart
  let a = 5381, b = 52711;
  for (let i = 0; i < text.length; i++) { a = (Math.imul(a, 33) ^ text.charCodeAt(i)) >>> 0; b = (Math.imul(b, 31) + text.charCodeAt(i)) >>> 0; }
  return `${a}-${b}`;
}
