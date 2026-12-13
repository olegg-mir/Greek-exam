import assert from "node:assert/strict";
import {createServer} from "node:http";
import {mkdir, mkdtemp, readFile, rm} from "node:fs/promises";
import {resolve, sep} from "node:path";
import {chromium, devices, webkit} from "playwright";

const root = resolve("docs");
const types = {html: "text/html;charset=UTF-8", js: "text/javascript;charset=UTF-8", css: "text/css",
  json: "application/json", webmanifest: "application/manifest+json", png: "image/png", mp3: "audio/mpeg",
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
const [words, phrases, practice, audio, coverage] = await Promise.all(["words", "phrases", "practice", "audio", "coverage"].map(load));
for (const level of ["A2", "B1"]) {
  const ranked = words.map((w) => w.ranks[level]).filter(Boolean).toSorted((a, b) => a - b);
  assert.equal(ranked.length, 1250);
  ranked.forEach((rank, index) => assert.equal(rank, index + 1));
}
assert.equal(new Set(words.map((w) => w.id)).size, words.length);
const traced = new Set(coverage.map((file) => file.variant));
const audioEntries = [...words, ...phrases, ...practice.filter((p) => p.skill === "listening")];
assert.equal(new Set(audioEntries.map((x) => x.id)).size, audioEntries.length);
assert.equal(audio.version, 2);
const articles = {masculine: "ο", feminine: "η", neuter: "το"};
const offsets = new Map();
for (const item of audioEntries) {
  const [file, start, length, spoken] = audio.clips[item.id];
  assert.match(file, /^el-pack-[0-9a-f]{16}\.bin$/);
  assert(Number.isSafeInteger(start) && start >= 0);
  assert(Number.isSafeInteger(length) && length > 100);
  const nominal = item.forms?.find((f) => f[0] === "declension" && f[3] === "nominative");
  const display = articles[item.gender] ? (nominal?.[4][0] || nominal?.[4][1] ||
    articles[item.gender] + " " + item.el) : item.el;
  assert.equal(spoken, display.trim().replace(/\s+/gu, " ").normalize("NFC"), item.id);
  if (!offsets.has(file)) offsets.set(file, []);
  offsets.get(file).push([start, length]);
}
for (const [file, slices] of offsets) {
  const pack = await readFile(`docs/audio/${file}`);
  assert.equal(pack.length, audio.packs[file]);
  let end = 0;
  for (const [start, length] of slices.sort((a, b) => a[0] - b[0])) {
    assert.equal(start, end);
    assert(pack[start] === 255 && (pack[start + 1] & 0xE0) === 0xE0, file + " MPEG frame");
    end = start + length;
  }
  assert.equal(end, pack.length);
}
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
  const audioRequest = page.waitForResponse((response) => response.url().endsWith(".bin") && response.ok());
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
  console.log(`Catalog and study features verified: ${words.length} cards, ${phrases.length} phrases, ${audioEntries.length} clips.`);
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
    await page.locator("#offline-audio").click();
    await page.getByText("Вся озвучка сохранена для офлайн-режима.", {exact: true})
      .waitFor({state: "visible", timeout: 60000});
    const count = await page.evaluate(async () => {
      const name = "greek-exam-" + new URL("./", location.href).pathname + "-audio-v2";
      return (await (await caches.open(name)).keys()).length;
    });
    assert.equal(count, Object.keys(audio.packs).length);

    await context.close();
    context = await engine.launchPersistentContext(profile, options);
    if (useChrome) await context.setOffline(true);
    else networkDisconnected = true;
    await context.addInitScript(() => {
      window.audioDiagnostics = [];
      const engine = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!engine || !globalThis.AudioBufferSourceNode) return;
      const contextPrototype = engine.prototype;
      const resume = contextPrototype.resume;
      const decode = contextPrototype.decodeAudioData;
      contextPrototype.resume = function () {
        window.audioDiagnostics.push(["resume", this.state]);
        return resume.call(this).then(() => window.audioDiagnostics.push(["resumed", this.state]));
      };
      contextPrototype.decodeAudioData = function (bytes) {
        window.audioDiagnostics.push(["decode", bytes.byteLength]);
        return decode.call(this, bytes).catch((error) => {
          window.audioDiagnostics.push(["decode error", error.message]);
          throw error;
        });
      };
      const original = AudioBufferSourceNode.prototype.start;
      AudioBufferSourceNode.prototype.start = function (...args) {
        const result = original.apply(this, args);
        window.decodedGreekClip = {duration: this.buffer.duration, args};
        return result;
      };
    });
    page = context.pages()[0] || await context.newPage();
    await page.goto(testAddress);
    await page.locator(".flash-action").waitFor();
    assert.equal(await page.locator(".headword").innerText(), active, device + " resumes the last card");
    assert.match(await page.locator(".progress-number").innerText(), /^1\s*\//u);
    await page.locator(".flash-action").click();
    assert(await page.locator(".translation").isVisible());
    const hasWebAudio = await page.evaluate(() => Boolean(globalThis.AudioContext || globalThis.webkitAudioContext));
    if (!hasWebAudio && !useChrome) {
      // Playwright's Windows WebKit has no audio output or AudioContext. Verify the
      // exact offline recording through the same module the play button uses.
      const offlineClip = await page.evaluate(async () => {
        const {audioCatalog, audioClip} = await import(new URL("./audio.js", location.href).href);
        const base = new URL("./", location.href);
        const {current} = JSON.parse(localStorage.getItem("greek-exam-v1:" + base.pathname));
        const text = document.querySelector(".headword").innerText;
        const catalog = await audioCatalog();
        const bytes = new Uint8Array(await audioClip(catalog, current, text));
        return {size: bytes.byteLength, frame: bytes[0] === 255 && (bytes[1] & 0xE0) === 0xE0};
      });
      assert(offlineClip.size > 100 && offlineClip.frame);
      console.log(`${device}: standalone manifest, offline cards and matching cached MP3, progress after restart. Audio output unavailable in Windows WebKit.`);
      return;
    }
    await page.locator(".flash .sound").click();
    try {
      await page.waitForFunction(() => Boolean(window.decodedGreekClip), undefined, {timeout: 8000});
    } catch (error) {
      console.error(device, await page.evaluate(() => ({
        diagnostics: window.audioDiagnostics,
        canPlayMp3: new Audio().canPlayType("audio/mpeg"),
        canPlayWav: new Audio().canPlayType("audio/wav"),
      })));
      throw error;
    }
    const played = await page.evaluate(() => window.decodedGreekClip);
    assert(played.duration > 0.1 && played.duration < 3, device + " decoded an independent short word recording");
    assert.deepEqual(played.args, [0], device + " did not seek inside a shared recording");
    console.log(`${device}: standalone manifest, offline audio and cards, progress after browser restart` +
      (useChrome ? ", and no Chromium installability errors." : "."));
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
