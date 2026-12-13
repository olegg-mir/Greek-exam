const root = new URL("./", import.meta.url);
const cacheName = "greek-exam-" + root.pathname + "-audio-v2";
const packsInMemory = new Map();

export async function audioCatalog() {
  const response = await fetch(new URL("data/audio.json", root));
  if (!response.ok) throw new Error("Audio catalog unavailable");
  const catalog = await response.json();
  if (catalog.version !== 2 || !catalog.packs || !catalog.clips) throw new Error("Invalid audio catalog");
  return catalog;
}

function packURL(name) {
  if (!/^el-pack-[a-f0-9]{16}\.bin$/.test(name)) throw new Error("Invalid audio pack name");
  return new URL("audio/" + name, root);
}

function getCache() {
  return globalThis.caches?.open(cacheName).catch(() => undefined);
}

async function getPack(name, length) {
  const url = packURL(name);
  const cache = await getCache();
  const cached = await cache?.match(url);
  if (cached) {
    const bytes = await cached.arrayBuffer();
    if (bytes.byteLength === length) return bytes;
    await cache.delete(url);
  }
  const response = await fetch(url);
  if (!response.ok) throw new Error("Audio pack unavailable");
  const bytes = await response.clone().arrayBuffer();
  if (bytes.byteLength !== length) throw new Error("Incomplete audio pack");
  // Playback remains available online if the browser blocks storage or runs out of space.
  await cache?.put(url, response).catch(() => {});
  return bytes;
}

export async function audioClip(catalog, id, label) {
  const clip = catalog?.clips[id];
  if (!clip) throw new Error("No bundled clip");
  const [name, offset, length, spoken] = clip;
  const size = catalog.packs[name];
  const expected = label.trim().replace(/\s+/gu, " ").normalize("NFC");
  if (expected !== spoken || !Number.isSafeInteger(offset) || !Number.isSafeInteger(length)
    || !Number.isSafeInteger(size) || offset < 0 || length <= 0 || offset + length > size) {
    throw new Error("Audio does not match the card");
  }
  let pack = packsInMemory.get(name);
  packsInMemory.delete(name);
  if (!pack) {
    pack = getPack(name, size);
    pack.catch(() => { if (packsInMemory.get(name) === pack) packsInMemory.delete(name); });
  }
  packsInMemory.set(name, pack);
  if (packsInMemory.size > 3) packsInMemory.delete(packsInMemory.keys().next().value);
  const bytes = await pack;
  return bytes.slice(offset, offset + length);
}

export async function downloadedAudioCount(catalog) {
  const cache = await getCache();
  if (!cache) return 0;
  const present = await Promise.all(Object.keys(catalog.packs).map((name) => cache.match(packURL(name))));
  return present.filter(Boolean).length;
}

export async function downloadAudio(catalog, progress) {
  const cache = await getCache();
  if (!cache) throw new Error("Offline storage unavailable");
  const entries = Object.entries(catalog.packs);
  let done = 0;
  // Keep the number of large network transfers low on mobile connections.
  for (let i = 0; i < entries.length; i += 3) {
    await Promise.all(entries.slice(i, i + 3).map(async ([name, length]) => {
      await getPack(name, length);
      if (!await cache.match(packURL(name))) throw new Error("Audio pack could not be saved");
      progress(++done, entries.length);
    }));
  }
}
