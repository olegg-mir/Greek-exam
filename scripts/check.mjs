import assert from "node:assert/strict";
import {createServer} from "node:http";
import {readFile, stat} from "node:fs/promises";
import {resolve, sep} from "node:path";
import {chromium, devices} from "playwright";

const root = resolve("docs");
const types = {html: "text/html;charset=UTF-8", js: "text/javascript;charset=UTF-8", css: "text/css",
  json: "application/json", webmanifest: "application/manifest+json", png: "image/png", mp3: "audio/mpeg",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"};
const server = createServer(async (req, res) => {
  try {
    const url = new URL(req.url, "http://localhost");
    const route = decodeURIComponent(url.pathname.replace(/^\/Greek-exam\//, ""));
    const target = resolve(root, route && !route.endsWith("/") ? route : route + "index.html");
    if (!target.startsWith(root + sep)) throw new Error("Invalid route");
    res.setHeader("Content-Type", types[target.split(".").at(-1)] ?? "application/octet-stream");
    res.end(await readFile(target));
  } catch {
    res.writeHead(404);
    res.end("Not found");
  }
});
server.listen(0, "127.0.0.1");
await new Promise((resolveListen) => server.once("listening", resolveListen));
const address = `http://127.0.0.1:${server.address().port}/Greek-exam/`;
const load = async (name) => JSON.parse(await readFile(`docs/data/${name}.json`, "utf8"));
const [words, phrases, practice, audio, coverage] = await Promise.all(["words", "phrases", "practice", "audio", "coverage"].map(load));
for (const level of ["A2", "B1"]) {
  const ranked = words.map((w) => w.ranks[level]).filter(Boolean).toSorted((a, b) => a - b);
  assert.equal(ranked.length, 1250);
  ranked.forEach((rank, index) => assert.equal(rank, index + 1));
}
assert.equal(new Set(words.map((w) => w.id)).size, words.length);
const traced = new Set(coverage.map((file) => file.variant));
const ids = [...words, ...phrases, ...practice.filter((p) => p.skill === "listening")].map((x) => x.id);
assert.equal(new Set(ids).size, ids.length);
for (const id of ids) {
  const [file, start, duration] = audio[id];
  assert.match(file, /^el-[0-9a-f]{14}\.mp3$/);
  assert(Number.isFinite(start) && start >= 0);
  assert(Number.isFinite(duration) && duration > .1);
}
for (const file of new Set(Object.values(audio).map(([name]) => name))) assert((await stat(`docs/audio/${file}`)).size > 1000);
for (const word of words) {
  assert.match(word.en, /[a-z]/i, word.el + " English");
  assert.match(word.ru, /[а-яё]/i, word.el + " Russian");
  assert(word.example.el && word.example.en && word.example.ru, word.el + " example");
  for (const level of ["A2", "B1"]) {
    const f = word.freq[level];
    assert.equal(f.exams + f.samples + f.legacy, f.variants.length);
    assert(f.variants.every((source) => traced.has(source)));
  }
}
assert.equal(words.find((w) => w.el === "γράφω").forms.find((f) =>
  f[1] === "active" && f[2] === "futureSimple")[4][4], "θα γράψετε");
assert.equal(words.find((w) => w.el === "μέρα" && w.pos === "noun").forms.find((f) =>
  f[3] === "accusative")[4][0], "τη μέρα");

const browser = await chromium.launch({channel: "chrome", headless: true, args: ["--autoplay-policy=no-user-gesture-required"]});
try {
  const context = await browser.newContext({...devices["iPhone 13"], acceptDownloads: true});
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(address);
  await page.locator(".flash-action").waitFor();
  assert.equal(await page.locator(".levels button[aria-pressed=true]").innerText(), "A2");
  const firstWord = await page.locator(".headword").innerText();
  await page.locator(".flash-action").click();
  assert(await page.locator(".translation").isVisible());
  await page.locator(".form-section summary").first().click();
  assert(await page.locator(".form-table").first().isVisible());
  await page.locator("#known").click();
  assert.equal(await page.locator(".progress-number").innerText(), "1 / 1 250");
  await page.reload();
  await page.locator(".flash-action").waitFor();
  assert.notEqual(await page.locator(".headword").innerText(), firstWord);
  await page.locator("#language").click();
  assert.equal(await page.locator("#study-title").innerText(), "Study words");
  await page.locator("#part").selectOption("verb");
  assert.equal(await page.locator(".flash-part").innerText(), "Verb");
  await page.locator(".levels button").filter({hasText: "New B1 only"}).click();
  assert.equal(await page.locator(".flash-meta .badge").innerText(), "B1");
  await page.getByRole("link", {name: "Phrases", exact: true}).click();
  await page.locator("#phrase-search").fill("invitation");
  await page.locator("#phrase-search").fill("permission");
  assert.equal(await page.locator(".phrase-item").count(), 0);
  await page.locator("#phrase-search").fill("take care");
  assert.equal(await page.locator(".phrase-item").count(), 1);
  await page.getByRole("link", {name: "Practice", exact: true}).click();
  await page.locator("#practice-skill").selectOption("listening");
  assert.equal(await page.locator(".exercise").count(), 3);
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  const audioRequest = page.waitForResponse((response) => response.url().endsWith(".mp3") && response.ok());
  await page.locator(".exercise .sound").first().click();
  await audioRequest;
  await page.getByRole("link", {name: "Settings", exact: true}).click();
  const downloadPromise = page.waitForEvent("download");
  await page.locator("#export").click();
  const download = await downloadPromise;
  const backup = JSON.parse(await readFile(await download.path(), "utf8"));
  assert.equal(Object.keys(backup.marks).length, 1);
  await page.locator("#backup-file").setInputFiles({
    name: "backup.json",
    mimeType: "application/json",
    buffer: Buffer.from(JSON.stringify({version: 1, marks: {[words[5].id]: {status: "review", time: Date.now()}}})),
  });
  await page.getByText("Progress from the backup was merged.").waitFor();
  await context.setOffline(true);
  await page.reload();
  await page.locator("#settings-title").waitFor();
  await page.getByRole("link", {name: "Flashcards", exact: true}).click();
  await page.locator(".flash-action").waitFor();
  assert(await page.locator(".headword").isVisible());
  await page.screenshot({path: ".cache/mobile-check.png"});
  await context.close();
  const desktop = await browser.newContext({viewport: {width: 1440, height: 880}});
  const large = await desktop.newPage();
  await large.goto(address);
  await large.locator(".flash-action").waitFor();
  assert(await large.locator(".progress-panel").isVisible());
  assert(await large.getByRole("link", {name: "Скачать Excel"}).isVisible());
  await large.screenshot({path: ".cache/desktop-check.png"});
  await desktop.close();
  assert.deepEqual(errors, []);
  console.log(`PWA verified: 1250 A2, 1250 B1, ${words.length} distinct cards, ${phrases.length} phrases, ${practice.length} exercises, ${ids.length} audio clips.`);
} finally {
  await browser.close();
  server.close();
}
