import assert from "node:assert/strict";
import {createServer} from "node:http";
import {mkdir, mkdtemp, readFile, rm} from "node:fs/promises";
import {resolve, sep} from "node:path";
import {chromium, devices, webkit} from "playwright";

const root = resolve("docs");
const types = {html: "text/html;charset=UTF-8", js: "text/javascript;charset=UTF-8", css: "text/css",
  json: "application/json", webmanifest: "application/manifest+json", png: "image/png",
  xlsx: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"};
let networkDisconnected = false;
const server = createServer(async (req, res) => {
  if (networkDisconnected) {
    req.socket.destroy();
    return;
  }
  try {
    const url = new URL(req.url, "http://localhost");
    const route = decodeURIComponent(url.pathname.replace(/^\/Greek-exam\//, ""));
    const target = resolve(root, route && !route.endsWith("/") ? route : route + "index.html");
    if (!target.startsWith(root + sep)) throw new Error("Invalid route");
    res.setHeader("Content-Type", types[target.split(".").at(-1)] ?? "application/octet-stream");
    res.setHeader("Cache-Control", "no-store");
    res.end(await readFile(target));
  } catch {
    res.writeHead(404);
    res.end("Not found");
  }
});
server.listen(0, "127.0.0.1");
await new Promise((resolveListen) => server.once("listening", resolveListen));
const localAddress = `http://127.0.0.1:${server.address().port}/Greek-exam/`;
const address = process.env.GREEK_EXAM_TEST_URL || localAddress;
const load = async (name) => JSON.parse(await readFile(`docs/data/${name}.json`, "utf8"));
const [words, phrases, practice, coverage] = await Promise.all(["words", "phrases", "practice", "coverage"].map(load));
const ranksByLevel = {};
for (const level of ["A2", "B1"]) {
  const ranked = words.map((w) => w.ranks[level]).filter(Boolean).toSorted((a, b) => a - b);
  assert(ranked.length > 1500);
  ranksByLevel[level] = ranked.length;
  ranked.forEach((rank, index) => assert.equal(rank, index + 1));
}
assert.equal(new Set(words.map((w) => w.id)).size, words.length);
assert(words.filter((word) => word.origin === "Milas").length >= 242);
assert(words.some((word) => word.origin === "KLIK" && word.ranks.B1 && !word.ranks.A2));
assert.equal(words.find((word) => word.el === "θείος" && word.pos === "noun").en, "uncle");
assert.equal(words.find((word) => word.el === "θείος" && word.pos === "adj").en, "divine");
for (const lemma of ["αγόρι", "ψάρι"]) assert.equal(words.find((word) => word.el === lemma).article, "το");
const traced = new Set(coverage.map((file) => file.variant));
assert.equal(new Set(phrases.map((phrase) => phrase.id)).size, phrases.length);
assert(phrases.length >= 174);
assert(phrases.some((phrase) => phrase.el === "Δίνω εξετάσεις"));
for (const {id, example} of phrases) {
  assert.match(example.el, /\p{Script=Greek}/u, id);
  assert.match(example.ru, /[а-яё]/i, id);
  assert.match(example.en, /[a-z]/i, id);
}
assert.equal(new Set(practice.map((item) => item.id)).size, practice.length);
for (const item of practice) {
  assert.match(item.ru, /[а-яё]/i, item.id);
  assert.match(item.model, /\p{Script=Greek}/u, item.id);
  if (item.source) {
    assert(item.source.startsWith("KEG-" + item.level + "-"));
    assert(coverage.some((file) => file.variant === item.source && file.skill === item.skill && file.kind === "exam"));
  }
}
for (const level of ["A2", "B1"]) {
  for (const skill of ["writing", "speaking"]) {
    assert(practice.filter((item) => item.level === level && item.skill === skill && item.source).length >= 4);
    assert(practice.some((item) => item.level === level && item.skill === skill && !item.source));
  }
}
const bakery = words.find((word) => word.el === "υπάρχω").example;
assert.match(bakery.ru, /пекарней/u);
assert.match(bakery.en, /next to the bakery/u);
assert(!words.some((word) => word.example.type === "pattern"));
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

const browser = await chromium.launch({channel: "chrome", headless: true});
try {
  const context = await browser.newContext({...devices["iPhone 13"], acceptDownloads: true, colorScheme: "dark"});
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(address);
  await page.locator(".flash-action").waitFor();
  assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
  assert.equal(await page.locator(".levels button[aria-pressed=true]").innerText(), "A2");
  const firstWord = await page.locator(".headword").innerText();
  assert.equal(await page.locator("#cards a[download]").count(), 0);
  const card = await page.locator(".flash-action").boundingBox();
  const word = await page.locator(".headword").boundingBox();
  assert(Math.abs(word.y + word.height / 2 - (card.y + card.height / 2)) <= 3);
  assert.equal(await page.locator(".headword").evaluate((element) => getComputedStyle(element).textAlign), "center");
  await page.locator(".flash-action").click();
  assert(await page.locator(".translation").isVisible());
  await page.locator(".form-section summary").first().click();
  assert(await page.locator(".form-table").first().isVisible());
  await page.locator("#known").click();
  assert.equal(await page.locator(".progress-number").innerText(), "1 / " + ranksByLevel.A2.toLocaleString("ru"));
  await page.reload();
  await page.locator(".flash-action").waitFor();
  assert.notEqual(await page.locator(".headword").innerText(), firstWord);
  await page.locator("#language").click();
  assert.equal(await page.locator("#study-title").innerText(), "Study words");
  await page.locator("#mode").selectOption("milas");
  await page.locator(".flash-action").click();
  assert(await page.locator("#card-details").getByText("From the Milas Ellinika list").isVisible());
  await page.locator("#mode").selectOption("");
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
  const phrase = page.locator(".phrase-item");
  assert.equal(await phrase.getByText(/Corpus frequency|Study template/).count(), 0);
  assert.equal(await phrase.locator("details").getAttribute("open"), null);
  await phrase.getByText("Usage example", {exact: true}).click();
  for (const language of ["el", "en", "ru"]) {
    assert(await phrase.locator(`details p[lang=${language}]`).isVisible());
  }
  await page.getByRole("link", {name: "Practice", exact: true}).click();
  await page.locator("#practice-skill").selectOption("listening");
  assert.equal(await page.locator(".exercise").count(), 3);
  const translation = page.locator(".exercise-translation").first();
  assert.equal(await translation.getAttribute("open"), null);
  await translation.getByText("Russian translation", {exact: true}).click();
  assert.match(await translation.locator("p[lang=ru]").innerText(), /удостоверение личности/u);
  await page.locator("#practice-level").selectOption("B1");
  await page.locator("#practice-skill").selectOption("speaking");
  assert.equal(await page.getByText("Adapted from KEG 2015", {exact: true}).count(), 1);
  assert(await page.getByText("Generated", {exact: true}).count());
  const model = page.locator(".exercise-answer").last();
  assert.equal(await model.getAttribute("open"), null);
  await model.getByText("Model answer and self-check", {exact: true}).click();
  assert(await model.locator("p[lang=el]").isVisible());
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  await page.getByRole("link", {name: "Settings", exact: true}).click();
  assert(await page.locator("#settings a[download]").isVisible());
  await page.locator("#settings-theme").selectOption("light");
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
  assert.equal(await page.locator("#offline-audio").count(), 0);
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
  assert.equal(await page.locator("html").getAttribute("data-theme"), "light");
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
  await large.locator('a[href="#settings"]').click();
  assert(await large.getByRole("link", {name: "Скачать Excel"}).isVisible());
  await large.screenshot({path: ".cache/desktop-check.png"});
  await desktop.close();
  assert.deepEqual(errors, []);
  console.log(`Catalog and study features verified: ${words.length} cards, ${phrases.length} phrases and ${practice.length} exercises.`);
} finally {
  await browser.close();
}

async function mobileRestart(engine, device, useChrome = false) {
  // Windows WebKit's offline toggle can abort the navigation before it reaches
  // the service worker. Isolate the same local build at its HTTP origin instead.
  const testAddress = useChrome ? address : localAddress;
  const cacheDir = resolve(".cache");
  await mkdir(cacheDir, {recursive: true});
  const profile = await mkdtemp(resolve(cacheDir, "pwa-restart-"));
  const options = {...devices[device], ...(useChrome ? {channel: "chrome"} : {}), headless: true};
  let context;
  try {
    context = await engine.launchPersistentContext(profile, options);
    let page = context.pages()[0] || await context.newPage();
    await page.goto(testAddress);
    await page.locator(".flash-action").waitFor();
    await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller), undefined, {timeout: 20000});
    const manifest = await page.evaluate(async () => {
      const link = document.querySelector("link[rel=manifest]");
      const value = await (await fetch(link.href)).json();
      const icons = document.querySelector("link[rel=apple-touch-icon]");
      const touchIcon = await fetch(icons.href);
      return {display: value.display, sizes: value.icons.map(({sizes}) => sizes), touchIcon: touchIcon.ok};
    });
    assert.equal(manifest.display, "standalone");
    assert(manifest.sizes.includes("192x192") && manifest.sizes.includes("512x512") && manifest.touchIcon);
    if (useChrome) {
      const session = await context.newCDPSession(page);
      const result = await session.send("Page.getInstallabilityErrors");
      assert.deepEqual(result.installabilityErrors, [], device + " installability");
    }

    await page.locator("#known").click();
    const active = await page.locator(".headword").innerText();
    await page.locator('a[href="#settings"]').click();
    await page.locator("#settings-theme").selectOption("dark");
    await context.close();
    context = await engine.launchPersistentContext(profile, options);
    if (useChrome) await context.setOffline(true);
    else networkDisconnected = true;
    page = context.pages()[0] || await context.newPage();
    await page.goto(testAddress);
    await page.locator(".flash-action").waitFor();
    assert.equal(await page.locator(".headword").innerText(), active, device + " resumes the last card");
    assert.match(await page.locator(".progress-number").innerText(), /^1\s*\//u);
    await page.locator(".flash-action").click();
    assert(await page.locator(".translation").isVisible());
    assert.equal(await page.locator("html").getAttribute("data-theme"), "dark");
    assert.equal(await page.locator(".sound").count(), 0);
    await page.locator('a[href="#phrases"]').click();
    const example = page.locator(".phrase-example").first();
    await example.locator("summary").click();
    assert(await example.locator("p[lang=ru]").isVisible());
    assert(await example.locator("p[lang=en]").isVisible());
    await page.locator('a[href="#practice"]').click();
    const translation = page.locator(".exercise-translation").first();
    await translation.locator("summary").click();
    assert(await translation.locator("p[lang=ru]").isVisible());
    console.log(`${device}: standalone manifest, offline cards, phrases and practice, progress and theme after restart.`);
  } finally {
    networkDisconnected = false;
    await context?.close();
    if (resolve(profile).startsWith(cacheDir + sep)) await rm(profile, {recursive: true, force: true, maxRetries: 3});
  }
}

try {
  await mobileRestart(chromium, "Pixel 7", true);
  await mobileRestart(webkit, "iPhone 13");
} finally {
  server.close();
}
