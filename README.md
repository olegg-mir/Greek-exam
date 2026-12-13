# Greek exam

Греческие карточки A2–B1, фразы и практика для языкового экзамена при натурализации на Кипре. Интерфейс и переводы доступны на русском и английском.

[Открыть Greek exam](https://olegg-mir.github.io/Greek-exam/)

The static PWA lives in `docs/`. Open the [Excel vocabulary](docs/greek-exam-vocabulary.xlsx) or read the [method and sources](docs/method.html).

## Local preview

```powershell
python -m http.server 8765 --directory docs
```

Open [localhost:8765](http://localhost:8765/). The service worker requires HTTPS or localhost. Progress is local to the browser. The Settings page can export and import a progress file.

Open the published app once while online to save the cards, phrases and exercises for offline use. Settings includes the Excel download, appearance and progress backup. Phrase examples include Russian and English translations. Practice distinguishes adaptations of past KEG papers from generated exercises. Reveal the Russian translation or the Greek model answer and checklist for each task.

## Updating the vocabulary

1. Put the original local corpus in `Greek exam/экзаменационные варианты` and the level glossary in `Greek exam/Klik glossary A1-B1.xlsx`.
2. With Python packages `pymupdf`, `pillow` and `tesserocr`, run `python scripts/corpus.py --tessdata PATH`. Use the Tesseract modern Greek `ell.traineddata`.
3. With `openpyxl`, spaCy and its `el_core_news_sm` model, run `python scripts/lexicon.py`. Cache the English- and Greek-Wiktionary Modern Greek Kaikki exports as `.cache/en-wiki-el.jsonl.gz` and `.cache/el-wiki-el.jsonl.gz`.
4. With CTranslate2 and SentencePiece, run `python scripts/release_data.py`. Unzip the Argos 1.9 `el_en` and `en_ru` models under `.cache/mt/`.
5. To update the phrase catalogue independently, run `python scripts/release_data.py --phrases-only`. To apply revised word examples and glosses to the released word list, run `python scripts/release_data.py --review-words-only`.
6. With `wordfreq` and `openpyxl` installed alongside the dependencies above, run `python scripts/supplement.py` to apply the Milas and KLIK additions. Their source and general-use Zipf scores are recorded separately from exam counts.
7. With the Codex spreadsheet runtime available to Node.js, run `node scripts/workbook.mjs`. Update the cache release in `docs/sw.js` when shipping changes.

The public dataset includes lexical material adapted from Wiktionary under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See the methodology for attribution and limits. Original PDFs, textbooks, extracted exam passages, and exam recordings remain with the local source corpus.

## GitHub Pages

Publish the `/docs` folder of the default branch. The site uses relative asset URLs so it works at the repository path.
