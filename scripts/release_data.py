"""Assemble the bilingual dictionary and phrase catalogue for the site and workbook."""

import argparse
import collections
import hashlib
import json
import pathlib
import re
import unicodedata

import ctranslate2
import sentencepiece


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
SITE = ROOT / "docs" / "data"

def editorial_rows(filename):
    rows = {}
    for line in (ROOT / "scripts" / filename).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, *values = line.split("|")
        if key in rows or not all(values):
            raise ValueError(f"{filename}: duplicate or incomplete record for {key!r}")
        rows[key] = values
    return rows


def clean_machine_gloss(text):
    """Remove repeated list items while preserving glosses with parenthesised qualifiers."""
    seen = set()
    groups = []
    for group in re.split(r";(?![^()]*\))", text):
        senses = []
        for gloss in re.split(r",(?![^()]*\))", group):
            gloss = gloss.strip().rstrip(".")
            key = gloss.casefold()
            if key and key not in seen:
                senses.append(gloss)
                seen.add(key)
        if senses:
            groups.append(", ".join(senses))
    return "; ".join(groups) or text


def review_words(words):
    examples = editorial_rows("word_examples.tsv")
    glosses = editorial_rows("word_glosses.tsv")
    example_count = gloss_count = clean_count = 0
    for word in words:
        lemma = word["el"]
        key = f"{lemma}:{word['pos']}"
        gloss = glosses.get(key, glosses.get(lemma))
        if gloss:
            word["ru"], word["en"] = gloss
            word["translation"] = "editorial"
            gloss_count += 1
        elif word["translation"] == "machine":
            cleaned = clean_machine_gloss(word["ru"])
            clean_count += cleaned != word["ru"]
            word["ru"] = cleaned

        example = examples.get(key, examples.get(lemma))
        if example:
            el, ru, en = example
            word["example"] = dict(el=el, ru=ru, en=en, type="authored")
            example_count += 1
        else:
            word["example"] = dict(
                el=f"Στο κείμενο συναντάμε τη λέξη «{lemma}».",
                ru=f"В тексте встречается слово «{lemma}».",
                en=f"We find the word “{lemma}” in the text.",
                type="citation",
            )
    (SITE / "words.json").write_text(json.dumps(words, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Cards: {len(words)} · Usage examples: {example_count} · Gloss overrides: {gloss_count} · Cleanup: {clean_count}")


class Translator:
    def __init__(self, path):
        self.encoder = sentencepiece.SentencePieceProcessor(model_file=str(path / "sentencepiece.model"))
        self.model = ctranslate2.Translator(str(path / "model"), device="cpu", compute_type="int8",
                                           inter_threads=2, intra_threads=2)

    def __call__(self, texts):
        output = []
        for start in range(0, len(texts), 180):
            batch = texts[start:start + 180]
            tokens = [self.encoder.encode(text, out_type=str) for text in batch]
            hypotheses = self.model.translate_batch(tokens, beam_size=2, max_batch_size=640,
                                                     batch_type="tokens", max_decoding_length=96)
            output.extend(" ".join(self.encoder.decode(h.hypotheses[0]).replace("▁", " ").split())
                          for h in hypotheses)
        return output


def normal(text):
    letters = "".join(c for c in unicodedata.normalize("NFD", text.casefold()) if not unicodedata.combining(c))
    return " ".join(re.findall(r"[α-ω]+", letters))


def phrases(segments):
    items = []
    examples = {}
    for line in (ROOT / "scripts" / "phrase_examples.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        key, el, ru, en = line.split("|")
        if key in examples or not all((el, ru, en)):
            raise ValueError(f"Duplicate or incomplete example for {key!r}")
        examples[key] = dict(el=el, ru=ru, en=en)
    variants = [(s["level"], s["variant"], s["kind"], f" {normal(s['text'])} ") for s in segments]
    for line in (ROOT / "scripts" / "phrases.tsv").read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        level, group, register, el, ru, en = line.split("|")
        probe = normal(el)
        # Match the entire expression; alternations with an ellipsis are teaching templates.
        hit = collections.defaultdict(set)
        for lv, variant, kind, text in variants:
            if f" {probe} " in text:
                hit[lv].add(variant)
        identifier = "p-" + hashlib.sha1(el.encode()).hexdigest()[:14]
        items.append(dict(id=identifier, level=level, group=group, register=register,
                          el=el, ru=ru, en=en, example=examples.pop(el), freq={k: sorted(v) for k, v in hit.items()}))
    if examples:
        raise ValueError(f"Examples without matching phrases: {', '.join(examples)}")
    return items


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--phrases-only", action="store_true", help="Update the phrase catalogue without regenerating the words")
    parser.add_argument("--review-words-only", action="store_true", help="Apply reviewed examples and glosses to the released word list")
    args = parser.parse_args()
    if args.review_words_only:
        review_words(json.loads((SITE / "words.json").read_bytes()))
        return
    SITE.mkdir(parents=True, exist_ok=True)
    segments = json.loads((CACHE / "corpus.json").read_bytes())
    expressions = phrases(segments)
    (SITE / "phrases.json").write_text(json.dumps(expressions, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    if args.phrases_only:
        print("Phrases with bilingual examples:", len(expressions), flush=True)
        return
    words = json.loads((CACHE / "words.json").read_bytes())
    for word in words:
        if word["pos"] == "article":
            for row in word["forms"]:
                row[-1] = [re.sub(r"^(\S+) \1$", r"\1", value) for value in row[-1]]
    el_en = Translator(CACHE / "mt" / "translate-el_en-1_9")
    en_ru = Translator(CACHE / "mt" / "translate-en_ru-1_9")
    missing = [w for w in words if not w["en"]]
    for word, translated in zip(missing, el_en([w["el"] for w in missing]), strict=True):
        word["en"] = translated or "—"
        word["translation"] = "machine"
    missing = [w for w in words if not w["ru"]]
    for word, translated in zip(missing, en_ru([w["en"] for w in missing]), strict=True):
        word["ru"] = translated or "—"
        word["translation"] = "machine"
    review_words(words)
    coverage = json.loads((CACHE / "coverage.json").read_bytes())
    (SITE / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
