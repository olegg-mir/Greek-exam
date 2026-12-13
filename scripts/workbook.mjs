import {readFile, writeFile, copyFile, rm} from "node:fs/promises";
import {SpreadsheetFile, Workbook} from "@oai/artifact-tool";
import {label, personLabels} from "../docs/labels.js";

const root = new URL("../", import.meta.url);
const project = (path) => new URL(path, root);
const data = async (name) => JSON.parse(await readFile(project("docs/data/" + name + ".json"), "utf8"));
const [words, phrases, coverage] = await Promise.all(["words", "phrases", "coverage"].map(data));
const workbook = Workbook.create();
const t = (id) => label("ru", id);
const count = (level) => words.filter((row) => row.ranks[level]).length;
const a2 = count("A2");
const b1 = count("B1");
const shared = a2 + b1 - words.length;
const summary = `A2 · ${a2}   |   B1 · ${b1}   |   Общих · ${shared}   |   Уникальных · ${words.length}`;
const design = {header: "#DCE6F2", ink: "#172945", muted: "#4A5D71"};

function worksheet(name, title, caption, tableName, headings, widths, rows, bodyHeight = 24) {
  const sheet = workbook.worksheets.add(name);
  const width = headings.length;
  sheet.showGridLines = false;
  sheet.getRange("A:A").format.columnWidth = 2;
  const block = sheet.getRangeByIndexes(1, 1, rows.length + 4, width);
  block.format.font.name = "Helvetica Neue";
  block.format.font.size = 10;
  block.format.font.color = design.ink;
  block.format.verticalAlignment = "center";
  const titleRange = sheet.getRangeByIndexes(1, 1, 1, width);
  titleRange.format.borders = {bottom: {style: "thin", color: "#7A8EA8"}};
  titleRange.format.rowHeight = 25;
  sheet.getRange("B2").values = [[title]];
  sheet.getRange("B2").format.font.bold = true;
  sheet.getRange("B2").format.font.size = 14;
  sheet.getRange("B3").values = [[name]];
  sheet.getRange("B3").format.font.color = design.muted;
  const captionRange = sheet.getRangeByIndexes(3, 1, 1, Math.min(7, width));
  captionRange.merge();
  sheet.getRange("B4").values = [[caption]];
  captionRange.format.rowHeight = 24;
  captionRange.format.font.color = design.muted;
  const head = sheet.getRangeByIndexes(4, 1, 1, width);
  head.values = [headings];
  head.format.rowHeight = 28;
  head.format.font.bold = true;
  head.format.wrapText = true;
  head.format.fill = design.header;
  const body = sheet.getRangeByIndexes(5, 1, rows.length, width);
  for (let start = 0; start < rows.length; start += 750) {
    const chunk = rows.slice(start, start + 750);
    sheet.getRangeByIndexes(5 + start, 1, chunk.length, width).values = chunk;
  }
  body.format.rowHeight = bodyHeight;
  body.format.wrapText = true;
  widths.forEach((value, i) => { sheet.getRangeByIndexes(0, i + 1, 1, 1).format.columnWidth = value; });
  const table = sheet.tables.add(sheet.getRangeByIndexes(4, 1, rows.length + 1, width), true, tableName);
  table.style = "TableStyleLight9";
  table.showFilterButton = true;
  sheet.freezePanes.freezeRows(5);
  return sheet;
}

function nominal(word) {
  if (!word.gender) return word.el;
  const row = word.forms.find((row) => row[0] === "declension" && row[3] === "nominative");
  const article = word.article || {feminine: "η", masculine: "ο", neuter: "το"}[word.gender];
  return row?.[4][0] || row?.[4][1] || (article + " " + word.el);
}

const ordered = [...words].sort((a, b) => (a.ranks.A2 || a2 + a.ranks.B1) - (b.ranks.A2 || a2 + b.ranks.B1));
const wordRows = ordered.map((word) => {
  const a = word.freq.A2;
  const b = word.freq.B1;
  return [nominal(word), word.ru, word.en, t(word.pos), t(word.topic), word.gender ? t(word.gender) : "",
    word.ranks.A2 || null, word.ranks.B1 || null, a.exams, b.exams, a.samples, b.samples,
    a.legacy, b.legacy, a.count, b.count, a.variants.join(", "), b.variants.join(", "),
    word.klik, word.translation === "machine" ? "С автоматическим переводом" : "Словарный / редакторский",
    word.origin || "", word.zipf ?? null, word.aliases?.join(" · ") || "", word.id];
});
worksheet("Слова", "Частотный словарь · A2 и B1", summary, "GreekWords",
  ["Греческий", "Русский", "English", "Часть речи", "Тема", "Род", "Место A2", "Место B1",
    "Экз. A2", "Экз. B1", "Образцы A2", "Образцы B1", "Кипр A2", "Кипр B1", "Вхождений A2", "Вхождений B1",
    "Варианты A2", "Варианты B1", "KLIK", "Перевод", "Учебный источник", "Zipf (общ.)", "Формы и варианты", "ID"],
  [24, 37, 37, 17, 18, 13, 11, 11, 10, 10, 12, 12, 10, 10, 12, 12, 43, 43, 10, 25, 16, 13, 28, 21], wordRows, 32);

for (const level of ["A2", "B1"]) {
  const rows = words.filter((word) => word.ranks[level]).sort((a, b) => a.ranks[level] - b.ranks[level]);
  worksheet(level, "Список для изучения · " + level, `Слов в списке · ${rows.length}   |   Общих для A2 и B1 · ${shared}`,
    "List" + level, ["Ранг", "Греческий", "Русский", "English", "Часть речи", "Тема", "Экзамены ΚΕΓ",
      "Образцы ΚΕΓ", "Историч. Кипр", "Вхождений", "Варианты", "Также на уровне", "Учебный источник", "ID"],
    [10, 24, 37, 37, 18, 20, 13, 13, 15, 13, 45, 16, 16, 21],
    rows.map((word) => {
      const evidence = word.freq[level];
      return [word.ranks[level], nominal(word), word.ru, word.en, t(word.pos), t(word.topic),
        evidence.exams, evidence.samples, evidence.legacy, evidence.count, evidence.variants.join(", "),
        Object.keys(word.ranks).find((value) => value !== level) || "", word.origin || "", word.id];
    }), 30);
}

const formRows = [];
for (const word of ordered) {
  for (const [kind, first, second, third, values] of word.forms) {
    if (kind === "verb") {
      if (second === "participle") {
        formRows.push([nominal(word), t(word.pos), t(first), t(second), "", "", "", values.join(" · "), "", "", "", "", "", "", word.id]);
      } else {
        formRows.push([nominal(word), t(word.pos), t(first), t(second), "", "", "", ...values.slice(0, 3), "", ...values.slice(3), word.id]);
      }
    } else {
      const degree = first ? t(first) : "";
      formRows.push([nominal(word), t(word.pos), "", degree, second ? t(second) : "", third ? t(third) : "",
        values[0] ?? "", "", "", "", values[1] ?? "", "", "", "", word.id]);
    }
  }
}
worksheet("Формы", "Спряжение и склонение", "Пустая ячейка означает, что форма отсутствует или не подтверждена.",
  "GreekForms", ["Лемма", "Часть речи", "Залог", "Время / степень", "Род", "Падеж", "Ед. число (имена)",
    ...personLabels.slice(0,3), "Мн. число (имена)", ...personLabels.slice(3), "ID"],
  [22, 18, 24, 26, 13, 14, 23, 24, 24, 24, 23, 24, 24, 24, 21],
  formRows, 25);

worksheet("Фразы", "Фразы для писем, объявлений и разговора", `Фраз в каталоге · ${phrases.length}`,
  "GreekPhrases", ["Греческий", "Русский", "English", "Уровень", "Ситуация", "Регистр", "Свидетельство",
    "К-во вариантов", "Греческий пример", "Русский перевод примера", "English example translation", "ID"],
  [54, 53, 53, 11, 23, 16, 44, 13, 59, 61, 58, 21], phrases.map((phrase) => {
    const variants = Object.values(phrase.freq).flat();
    return [phrase.el, phrase.ru, phrase.en, phrase.level, t(phrase.group), t(phrase.register),
      variants.length ? variants.join(", ") : "Учебный шаблон", variants.length,
      phrase.example.el, phrase.example.ru, phrase.example.en, phrase.id];
  }), 46);

worksheet("Примеры", "Примеры на греческом с переводами", "Контекстные примеры и примеры со словарной формой в кавычках.",
  "GreekExamples", ["Лемма", "Греческий пример", "Русский перевод", "English translation", "Тип", "ID"],
  [23, 59, 61, 58, 25, 21], ordered.map((word) => [nominal(word), word.example.el, word.example.ru, word.example.en,
    ({authored: "Авторский", pattern: "По шаблону", citation: "Со словарной формой"})[word.example.type], word.id]), 34);

const sources = [
  ["M127", "A2 / B1", "МВД Кипра", "Требования", "Принимаемые сертификаты", null, null, null, null, null,
    "https://www.gov.cy/moi/en/documents/acquisition-of-cypriot-citizenship-by-naturalization-due-to-years-of-residence-form-m127/"],
  ["KEG", "A2 / B1", "ΚΕΓ", "Каталог", "Подтверждение реальных экзаменов 2015–2018", null, null, null, null, null,
    "https://www.greek-language.gr/certification/node/129.html"],
  ["KEG-samples", "A2 / B1", "ΚΕΓ", "Образцы", "Официальные образцы по четырём навыкам", null, null, null, null, null,
    "https://www.greek-language.gr/certification/node/131.html"],
  ["UCY", "A2 / B1", "Университет Кипра", "Структура", "Источник для калибровки упражнений; вне подсчёта частот", null, null, null, null, null,
    "https://www.ucy.ac.cy/mogr/certification-exams/general-information/"],
  ["KLIK", "A1–B1", "ΚΛΙΚ", "Словарь", "Локальный Klik glossary A1-B1.xlsx; ориентир по уровню", null, null, null, null, null, ""],
  ["Milas", "A2 / B1", "Milas Ellinika", "Учебный PDF", "1000_самых_популярных_слов_из_бота_Milas_Ellinka.pdf. Переводы и значения сверены", null, null, null, null, null,
    "https://t.me/milasellinika_bot"],
  ["wordfreq", "A2 / B1", "wordfreq", "Общая частотность", "Zipf для словоформ современного греческого из смешанного корпуса; не входит в экзаменационные частоты", null, null, null, null, null,
    "https://github.com/rspeer/wordfreq"],
  ["Wiktionary-EN", "—", "Wiktionary / Kaikki", "Словарь", "Значения, род и формы; см. атрибуцию в методике", null, null, null, null, null,
    "https://kaikki.org/dictionary/Greek/"],
  ["Wiktionary-EL", "—", "Βικιλεξικό / Kaikki", "Словарь", "Греческие парадигмы и переводы", null, null, null, null, null,
    "https://kaikki.org/elwiktionary/"],
  ["Triantafyllides", "—", "Πύλη για την ελληνική γλώσσα", "Справочник", "Справочная грамматика", null, null, null, null, null,
    "https://www.greek-language.gr/greekLang/modern_greek/tools/lexica/rimatiko/general.html"],
  ["Argos", "—", "Argos Translate", "Модель", "Автоматические переводы с отметкой в словаре; примеры", null, null, null, null, null,
    "https://github.com/argosopentech/argos-translate"],
  ...coverage.map((file) => [file.variant, file.level, file.organiser, file.skill, file.file,
    file.pages, file.ocr, file.accepted, file.duplicates, file.lowQualityOCR, ""]),
];
worksheet("Источники", "Источники и покрытие корпуса", "Место в рейтинге: охват реальных вариантов, затем образцов, затем число вхождений.",
  "GreekSources", ["Комплект / ID", "Уровень", "Источник", "Раздел", "Документ", "Страниц", "OCR", "Фрагменты",
    "Дубли", "OCR исключено", "Ссылка"], [23, 14, 28, 17, 53, 10, 10, 12, 10, 14, 75], sources, 28);

workbook.recalculate();
const result = await SpreadsheetFile.exportXlsx(workbook);
const output = project("greek-exam-vocabulary.xlsx");
const {fileURLToPath} = await import("node:url");
await result.save(fileURLToPath(output));
await copyFile(output, project("docs/greek-exam-vocabulary.xlsx"));
await rm(project("greek-exam-vocabulary.xlsx.inspect.ndjson"), {force: true});
for (const name of ["Слова", "A2", "B1", "Формы", "Фразы", "Примеры", "Источники"]) {
  try {
    const preview = await workbook.render({sheetName: name, range: "A1:H12", scale: 1, format: "png"});
    await writeFile(project(".cache/" + name + ".png"), new Uint8Array(await preview.arrayBuffer()));
  } catch (error) {
    console.warn("Preview", name, error.message);
  }
}
console.log(summary, "rows", formRows.length, sources.length);
