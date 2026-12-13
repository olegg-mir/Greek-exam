import {label, levelOptions, personLabels, themeIds} from "./labels.js";

const $ = (id) => document.getElementById(id);
const storageKey = "greek-exam-v1:" + new URL("./", location.href).pathname;
const allowedLevels = new Set(levelOptions.map(([value]) => value));
const modeOptions = [["", "all"], ["unseen", "unseen"], ["review", "reviewMode"], ["known", "knownMode"],
  ["milas", "milasDeck"], ["klik", "klikDeck"]];
const appearanceOptions = [["system", "themeSystem"], ["light", "themeLight"], ["dark", "themeDark"]];
const systemDark = matchMedia("(prefers-color-scheme: dark)");
const pages = ["cards", "phrases", "practice", "settings"];
const defaults = {language: "ru", theme: "system", level: "A2", part: "", topic: "", mode: "", current: "", marks: {}};
const state = readState();
const t = (id) => label(state.language, id);
const fmt = (n) => n.toLocaleString(state.language);
const tr = (value) => value?.[state.language] || value?.en || "";
const other = () => state.language === "ru" ? "en" : "ru";
let words = [], phrases = [], practice = [], coverage = [];
let ordered = [], active, expanded = false, installPrompt, timer;
let hasLoaded = false;

function readState() {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) || "null");
    if (!saved) return {...defaults, marks: {}};
    return {...defaults, ...saved, language: saved.language === "en" ? "en" : "ru",
      theme: appearanceOptions.some(([value]) => value === saved.theme) ? saved.theme : defaults.theme,
      level: allowedLevels.has(saved.level) ? saved.level : "A2", marks: validMarks(saved.marks)};
  } catch {
    return {...defaults, marks: {}};
  }
}

function validMarks(marks) {
  if (!marks || typeof marks !== "object" || Array.isArray(marks)) return {};
  return Object.fromEntries(Object.entries(marks).filter(([id, value]) => /^w-[a-f0-9]{14}$/.test(id) &&
    ["known", "review"].includes(value?.status) && Number.isFinite(value?.time) && value.time >= 0));
}

function save() {
  try {
    localStorage.setItem(storageKey, JSON.stringify(state));
  } catch {
    notify(t("storageError"));
  }
}

function node(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  if (value !== undefined) element.textContent = value;
  return element;
}

function greek(tag, value) {
  const element = node(tag, "greek", value);
  element.lang = "el";
  return element;
}

function translationParagraph(text, language, className = "") {
  const paragraph = node("p", className, text);
  paragraph.lang = language;
  return paragraph;
}

function exampleText(example) {
  return [greek("p", example.el), translationParagraph(tr(example), state.language),
    translationParagraph(example[other()], other(), "secondary-translation")];
}

function applyTheme() {
  const dark = state.theme === "dark" || (state.theme === "system" && systemDark.matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
  document.querySelector('meta[name="theme-color"]').content = dark ? "#1b2635" : "#f5f6f7";
}

function notify(text) {
  clearTimeout(timer);
  $("message").textContent = text;
  $("message").hidden = false;
  timer = setTimeout(() => { $("message").hidden = true; }, 2200);
}

function options(element, values, activeValue) {
  const value = activeValue ?? element.value;
  element.replaceChildren(...values.map(([id, key]) => new Option(t(key), id)));
  if (values.some(([id]) => id === value)) element.value = value;
}

function updateLocale() {
  document.documentElement.lang = state.language;
  for (const element of document.querySelectorAll("[data-text]")) element.textContent = t(element.dataset.text);
  $("language").textContent = state.language === "ru" ? "EN" : "RU";
  $("language").setAttribute("aria-label", state.language === "ru" ? "Switch to English" : "Переключить на русский");
  $("settings-language").value = state.language;
  $("prev").setAttribute("aria-label", t("prev"));
  $("next").setAttribute("aria-label", t("next"));
  $("levels").setAttribute("aria-label", t("level"));
  updateOptions();
  renderStudy();
  renderPhrases();
  renderPractice();
  renderSettings();
}

function updateOptions() {
  const parts = [...new Set(words.map((w) => w.pos))].sort((a, b) => t(a).localeCompare(t(b), state.language));
  options($("part"), [["", "all"], ...parts.map((p) => [p, p])], state.part);
  options($("topic"), [["", "all"], ...themeIds.map((p) => [p, p])], state.topic);
  options($("mode"), modeOptions, state.mode);
  options($("settings-level"), levelOptions, state.level);
  options($("settings-theme"), appearanceOptions, state.theme);
  const items = levelOptions.filter(([value]) => value === "A2" || value === "B1");
  for (const id of ["phrase-level", "practice-level"]) options($(id), [["", "all"], ...items]);
  options($("phrase-group"), [["", "all"], ...[...new Set(phrases.map((p) => p.group))].map((p) => [p, p])]);
  options($("phrase-register"), [["", "all"], ...["formal", "informal", "neutral"].map((p) => [p, p])]);
  options($("practice-skill"), [["", "all"], ...["reading", "listening", "writing", "speaking"].map((p) => [p, p])]);
}

function openPage() {
  const current = pages.includes(location.hash.slice(1)) ? location.hash.slice(1) : "cards";
  for (const page of pages) $(page).hidden = page !== current;
  for (const link of document.querySelectorAll("[data-page]")) {
    if (link.dataset.page === current) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  }
}

function inLevel(word, level) {
  if (level === "both") return true;
  if (level === "B1new") return Boolean(word.ranks.B1 && !word.ranks.A2);
  return Boolean(word.ranks[level]);
}

function rank(word) {
  if (state.level === "B1new") return word.ranks.B1;
  if (state.level === "both") return Math.min(word.ranks.A2 ?? Infinity, word.ranks.B1 ?? Infinity);
  return word.ranks[state.level];
}

function head(word) {
  const article = word.article || {masculine: "ο", feminine: "η", neuter: "το"}[word.gender];
  if (!article) return word.el;
  const nominal = word.forms.find((f) => f[0] === "declension" && f[3] === "nominative");
  return nominal?.[4][0] || nominal?.[4][1] || article + " " + word.el;
}

function renderStudy(direction) {
  const levelButtons = levelOptions.map(([value, name]) => {
    const button = node("button", "", t(name));
    button.type = "button";
    button.setAttribute("aria-pressed", String(value === state.level));
    button.addEventListener("click", () => setLevel(value));
    return button;
  });
  $("levels").replaceChildren(...levelButtons);
  const pool = words.filter((w) => inLevel(w, state.level) &&
    (!state.part || state.part === w.pos) && (!state.topic || state.topic === w.topic));
  ordered = pool.filter((w) => {
    const mark = state.marks[w.id]?.status;
    if (state.mode === "milas") return w.origin === "Milas";
    if (state.mode === "klik") return w.origin === "KLIK";
    return !state.mode || (state.mode === "unseen" ? !mark : mark === state.mode);
  }).sort((a, b) => rank(a) - rank(b) || a.el.localeCompare(b.el, "el") || a.id.localeCompare(b.id));
  let index = ordered.findIndex((w) => w.id === state.current);
  if (typeof direction === "number") index = Math.max(0, Math.min(ordered.length - 1, index + direction));
  else index = Math.max(0, index);
  active = ordered[index];
  if (hasLoaded) state.current = active?.id || "";
  $("card-index").textContent = active ? fmt(index + 1) + " / " + fmt(ordered.length) : "";
  $("prev").disabled = !active || index === 0;
  $("next").disabled = !active || index === ordered.length - 1;
  $("mark-buttons").hidden = !active;
  $("flashcard").replaceChildren();
  $("card-details").replaceChildren();
  if (active) {
    const card = node("article", "flash");
    const action = node("button", "flash-action");
    action.type = "button";
    action.setAttribute("aria-expanded", String(expanded));
    action.setAttribute("aria-controls", "card-details");
    const meta = node("span", "flash-meta");
    meta.append(node("span", "badge", Object.keys(active.ranks).join(" / ")), node("span", "flash-part", t(active.pos)));
    const title = greek("span", head(active));
    title.classList.add("headword");
    const hint = node("span", "flash-hint", expanded ? t("conceal") : t("reveal"));
    action.append(meta, title, hint);
    action.addEventListener("click", () => {
      expanded = !expanded;
      action.setAttribute("aria-expanded", String(expanded));
      hint.textContent = expanded ? t("conceal") : t("reveal");
      renderDetails();
    });
    card.append(action);
    $("flashcard").append(card);
    renderDetails();
  } else {
    $("flashcard").append(node("p", "panel", t(hasLoaded ? "empty" : "loading")));
  }
  renderProgress(pool);
}

function renderProgress(pool) {
  const known = pool.filter((w) => state.marks[w.id]?.status === "known").length;
  const review = pool.filter((w) => state.marks[w.id]?.status === "review").length;
  const total = pool.length;
  const progress = $("progress");
  progress.replaceChildren();
  const number = node("div", "progress-number", fmt(known));
  number.append(node("small", "", " / " + fmt(total)));
  const track = node("div", "track");
  track.setAttribute("role", "progressbar");
  track.setAttribute("aria-label", t("progressTitle"));
  track.setAttribute("aria-valuenow", String(known));
  track.setAttribute("aria-valuemax", String(total || 1));
  const fill = node("span");
  fill.style.width = (total ? known / total * 100 : 0) + "%";
  track.append(fill);
  progress.append(number, track);
  for (const [name, count] of [["knownMode", known], ["reviewMode", review], ["unseen", total - known - review]]) {
    const item = node("div", "progress-legend");
    item.append(node("span", "", t(name)), node("strong", "", fmt(count)));
    progress.append(item);
  }
}

function renderDetails() {
  const region = $("card-details");
  region.replaceChildren();
  if (!active || !expanded) return;
  const panel = node("section", "details panel");
  const wordsBox = node("div");
  const meaning = node("p", "translation", tr(active) || "—");
  const alt = node("p", "subtle", t(other() === "en" ? "english" : "russian") + " · " + (active[other()] || "—"));
  alt.lang = other();
  wordsBox.append(meaning, alt);
  if (active.translation === "machine") wordsBox.append(node("p", "hint", t("machine")));
  if (active.origin) wordsBox.append(node("p", "hint", t(active.origin === "Milas" ? "milasDeck" : "klikDeck")));
  if (active.aliases?.length) {
    const variants = node("p", "hint", t("wordVariants") + " ");
    variants.append(greek("span", active.aliases.join(" · ")));
    wordsBox.append(variants);
  }
  panel.append(wordsBox);
  if (active.example) {
    const box = node("div", "example");
    box.append(node("h3", "", t(active.example.type === "citation" ? "example_citation" : "example")),
      ...exampleText(active.example));
    panel.append(box);
  }
  const grammar = node("details", "form-section");
  grammar.append(node("summary", "", t("forms")));
  if (active.forms.length) {
    grammar.append(node("p", "hint", t("formNote")));
    appendForms(grammar, active.forms);
  } else {
    grammar.append(node("p", "hint", t(active.invariable || ["adv", "prep", "conj", "particle", "intj"].includes(active.pos)
      ? "invariable" : "formMissing")));
  }
  const sources = node("details", "form-section");
  sources.append(node("summary", "", t("evidence")));
  for (const [level, evidence] of Object.entries(active.freq)) {
    const description = evidence.count ? [
      t("exams") + " " + evidence.exams, t("samples") + " " + evidence.samples,
      t("legacy") + " " + evidence.legacy, t("hits") + " " + evidence.count,
    ].join(" · ") : t("teaching");
    sources.append(node("p", "hint", level + " · " + description));
    if (evidence.variants.length) sources.append(node("p", "hint", evidence.variants.join(", ")));
  }
  panel.append(grammar, sources);
  region.append(panel);
}

function appendForms(target, forms) {
  const groups = Map.groupBy ? Map.groupBy(forms, ([kind, one, two]) => kind === "verb" ? one : kind === "degree" ? kind : two || kind)
    : forms.reduce((map, row) => {
      const [kind, one, two] = row;
      const key = kind === "verb" ? one : kind === "degree" ? kind : two || kind;
      if (!map.has(key)) map.set(key, []);
      map.get(key).push(row);
      return map;
    }, new Map());
  for (const [group, rows] of groups) {
    if (!["declension", "degree"].includes(group)) target.append(node("h3", "", t(group)));
    const wrap = node("div", "form-table-wrap");
    const table = node("table", "form-table");
    const isVerb = rows[0][0] === "verb";
    const header = node("tr");
    header.append(node("th", "", t("forms")));
    const columns = isVerb ? personLabels : group === "degree" ? [] : [t("singular"), t("plural")];
    header.append(...columns.map((value) => node("th", "", value)));
    const thead = node("thead");
    thead.append(header);
    const body = node("tbody");
    for (const [kind, one, two, three, values] of rows) {
      const line = node("tr");
      const heading = node("th", "", kind === "verb" ? t(two) : kind === "degree" ? t(one) : [t(three), one && t(one)].filter(Boolean).join(" · "));
      heading.scope = "row";
      line.append(heading);
      if (group === "degree" || two === "participle") {
        const cell = greek("td", values.join(" · "));
        cell.colSpan = Math.max(columns.length, 1);
        line.append(cell);
      } else {
        line.append(...values.map((value) => greek("td", value || "—")));
      }
      body.append(line);
    }
    table.append(thead, body);
    wrap.append(table);
    target.append(wrap);
  }
}

function changeCards(direction) {
  expanded = false;
  renderStudy(direction);
  save();
}

function mark(status) {
  if (!active) return;
  const next = ordered[ordered.indexOf(active) + 1] ?? ordered[ordered.indexOf(active) - 1];
  state.marks[active.id] = {status, time: Date.now()};
  state.current = next?.id ?? active.id;
  changeCards();
  notify(t(status === "known" ? "savedKnown" : "savedReview"));
}

function setLevel(level) {
  if (!allowedLevels.has(level)) return;
  state.level = level;
  $("settings-level").value = level;
  changeCards();
}

function setLanguage(language) {
  state.language = language === "en" ? "en" : "ru";
  save();
  updateLocale();
}

function normalize(query) {
  return query.toLocaleLowerCase().normalize("NFD").replace(/\p{M}/gu, "").replaceAll("ς", "σ").trim();
}

function renderPhrases() {
  const search = normalize($("phrase-search").value);
  const selected = phrases.filter((p) => (!$("phrase-level").value || p.level === $("phrase-level").value) &&
    (!$("phrase-group").value || p.group === $("phrase-group").value) &&
    (!$("phrase-register").value || p.register === $("phrase-register").value) &&
    (!search || normalize([p.el, p.ru, p.en].join(" ")).includes(search)))
    .sort((a, b) => Object.values(b.freq).flat().length - Object.values(a.freq).flat().length);
  $("phrase-count").textContent = t("found") + " · " + fmt(selected.length);
  const items = selected.map((phrase) => {
    const card = node("article", "panel phrase-item");
    const meta = node("div", "item-meta");
    meta.append(node("span", "badge", phrase.level), node("span", "hint", t(phrase.group) + " · " + t(phrase.register)));
    const example = node("details", "phrase-example");
    const content = node("div", "example");
    content.append(...exampleText(phrase.example));
    example.append(node("summary", "", t("showExample")), content);
    card.append(meta, greek("h2", phrase.el), translationParagraph(tr(phrase), state.language),
      translationParagraph(phrase[other()], other(), "secondary-translation"), example);
    return card;
  });
  $("phrase-list").replaceChildren(...items);
}

function renderPractice() {
  const result = practice.filter((exercise) => (!$("practice-skill").value || exercise.skill === $("practice-skill").value) &&
    (!$("practice-level").value || exercise.level === $("practice-level").value));
  $("practice-list").replaceChildren(...result.map((item) => {
    const card = node("article", "panel exercise");
    const meta = node("div", "item-meta");
    meta.append(node("span", "badge", item.level), node("span", "hint", t(item.skill)));
    if (item.source) {
      const source = node("a", "text-link hint", t("pastTask") + " " + item.source.slice(-4));
      source.href = "https://www.greek-language.gr/certification/node/129.html";
      source.target = "_blank";
      source.rel = "noopener";
      meta.append(source);
    } else meta.append(node("span", "hint", t("generatedTask")));
    const translation = node("details", "exercise-translation");
    translation.append(node("summary", "", t("practiceTranslation")), translationParagraph(item.ru, "ru"));
    card.append(meta, node("h2", "", tr(item.title)), node("p", "", tr(item.task)), greek("p", item.el), translation);
    const answer = node("details", "exercise-answer");
    const list = node("ul");
    list.append(...item.check[state.language].map((text) => node("li", "", text)));
    answer.append(node("summary", "", t("answer")), greek("p", item.model),
      node("h3", "hint", t("practiceChecklist")), list);
    card.append(answer);
    return card;
  }));
  const rankings = ["A2", "B1"].map((level) => {
    const section = node("section");
    const list = node("ul");
    const topicCounts = themeIds.filter((topic) => topic !== "general").map((topic) => {
      const matches = new Map();
      for (const word of words) {
        if (word.topic !== topic) continue;
        const skill = $("practice-skill").value;
        const variants = skill ? word.freq[level].skillSources?.[skill] || [] : word.freq[level].variants;
        for (const variant of variants) {
          if (/^KEG-[AB][12]-201[5-8]$/.test(variant)) matches.set(variant, 1 + (matches.get(variant) ?? 0));
        }
      }
      return [topic, [...matches.values()].filter((count) => count >= 2).length,
        [...matches.values()].reduce((sum, count) => sum + count, 0)];
    }).sort((a, b) => b[1] - a[1] || b[2] - a[2]);
    list.append(...topicCounts.slice(0, 5).map(([topic, count]) => node("li", "", t(topic) + " · " + count)));
    section.append(node("h3", "", level), list);
    return section;
  });
  $("topic-counts").replaceChildren(...rankings);
}

function renderSettings() {
  if (words.length) {
    const a2 = words.filter((w) => w.ranks.A2).length;
    const b1 = words.filter((w) => w.ranks.B1).length;
    $("lexicon-summary").textContent = "A2 · " + fmt(a2) + "   /   B1 · " + fmt(b1);
  }
  const practiceSets = new Set(coverage.map((x) => x.variant)).size;
  const pages = coverage.reduce((sum, x) => sum + x.pages, 0);
  $("coverage-summary").textContent = state.language === "ru"
    ? fmt(practiceSets) + " комплектов · " + fmt(pages) + " страниц"
    : fmt(practiceSets) + " exam sets · " + fmt(pages) + " pages";
}

function downloadBackup() {
  const url = URL.createObjectURL(new Blob([JSON.stringify({version: 1, marks: state.marks})],
    {type: "application/json"}));
  const link = node("a");
  link.href = url;
  link.download = "greek-exam-progress.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function importBackup(file) {
  if (!file) return;
  try {
    if (file.size > 2_000_000) throw new Error("Oversized backup");
    const imported = JSON.parse(await file.text());
    if (imported?.version !== 1 || !imported.marks || typeof imported.marks !== "object"
      || Array.isArray(imported.marks)) throw new Error("Invalid backup");
    for (const [id, mark] of Object.entries(validMarks(imported.marks))) {
      if (!state.marks[id] || state.marks[id].time < mark.time) state.marks[id] = mark;
    }
    changeCards();
    notify(t("imported"));
  } catch {
    notify(t("invalidBackup"));
  } finally {
    $("backup-file").value = "";
  }
}

async function get(path, type = "json") {
  const response = await fetch(path);
  if (!response.ok) throw new Error(response.status + " " + path);
  return response[type]();
}

window.addEventListener("hashchange", openPage);
window.addEventListener("beforeinstallprompt", (event) => {
  event.preventDefault();
  installPrompt = event;
  $("install").hidden = false;
});
$("install").addEventListener("click", async () => {
  if (!installPrompt) return;
  await installPrompt.prompt();
  installPrompt = undefined;
  $("install").hidden = true;
});
$("language").addEventListener("click", () => setLanguage(other()));
$("settings-language").addEventListener("change", (event) => setLanguage(event.target.value));
$("settings-level").addEventListener("change", (event) => setLevel(event.target.value));
systemDark.addEventListener("change", applyTheme);
$("settings-theme").addEventListener("change", (event) => {
  state.theme = event.target.value;
  applyTheme();
  save();
});
for (const id of ["part", "topic", "mode"]) {
  $(id).addEventListener("change", (event) => {
    state[id] = event.target.value;
    changeCards();
  });
}
for (const id of ["phrase-search", "phrase-group", "phrase-level", "phrase-register"])
  $(id).addEventListener(id === "phrase-search" ? "input" : "change", renderPhrases);
for (const id of ["practice-level", "practice-skill"]) $(id).addEventListener("change", renderPractice);
$("prev").addEventListener("click", () => changeCards(-1));
$("next").addEventListener("click", () => changeCards(1));
$("known").addEventListener("click", () => mark("known"));
$("review").addEventListener("click", () => mark("review"));
$("export").addEventListener("click", downloadBackup);
$("import").addEventListener("click", () => $("backup-file").click());
$("backup-file").addEventListener("change", (event) => { void importBackup(event.target.files[0]); });
applyTheme();
openPage();
updateLocale();
try {
  [words, phrases, practice, coverage] = await Promise.all(
    ["words", "phrases", "practice", "coverage"].map((name) => get("./data/" + name + ".json")));
  hasLoaded = true;
  updateLocale();
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("./sw.js").catch((error) => console.warn("Offline installation:", error));
  }
} catch (error) {
  console.error(error);
  $("flashcard").replaceChildren(node("p", "panel", t("loadingError")));
}
