"""Extend the exam lists with reviewed study vocabulary, keeping existing card IDs."""

import collections
import hashlib
import json

from wordfreq import zipf_frequency

from lexicon import ARTICLES, CACHE, CASES, ROOT, conjugation, declension, dictionaries, fold, resolve, theme, tokenize
from release_data import SITE, review_words


ARTICLE_GENDERS = {"ο": "masculine", "η": "feminine", "το": "neuter", "οι": "feminine", "τα": "neuter"}
RENAMED = {"αδελφή": "αδερφή", "γενέθλια": "Γενέθλιο"}
RECLASSIFIED = {"αγαπημένος", "παντρεμένος"}
INDECLINABLE = {"ασανσέρ", "βίντεο", "ίντερνετ", "ραντεβού", "ταξί", "τραμ", "μοβ", "μπλε",
               "λάθος", "ροζ", "τένις", "μαγιό", "ρεπό"}
SOURCE_FIELDS = ("milas_words.tsv", "klik_supplement.tsv")
REGULAR_ADJECTIVES = {
    "απασχολημένος", "δέκατος", "διψασμένος", "ερωτευμένος", "θυμωμένος", "κουρασμένος",
    "λυπημένος", "πεινασμένος", "προηγούμενος", "συστημένος", "φοβισμένος", "χαλασμένος",
    "χαρούμενος", "αγαπημένος", "παντρεμένος",
}
NOUN_FORMS = {
    "αυγό": ("αυγό αυγού αυγό αυγό", "αυγά αυγών αυγά αυγά"),
    "αυτί": ("αυτί αυτιού αυτί αυτί", "αυτιά αυτιών αυτιά αυτιά"),
    "Μάιος": ("Μάιος Μαΐου Μάιο Μάιε", "— — — —"),
    "Σεπτέμβριος": ("Σεπτέμβριος Σεπτεμβρίου Σεπτέμβριο Σεπτέμβριε", "— — — —"),
    "ειδήσεις": ("— — — —", "ειδήσεις ειδήσεων ειδήσεις ειδήσεις"),
    "σπουδές": ("— — — —", "σπουδές σπουδών σπουδές σπουδές"),
}
ADJECTIVE_ENDINGS = {
    "masculine": ("ος ου ο ε", "οι ων ους οι"),
    "feminine": ("η ης η η", "ες ων ες ες"),
    "neuter": ("ο ου ο ο", "α ων α α"),
}


def decline_pairs(gender, singular, plural, with_articles=True):
    rows = []
    for i, (case, sg, pl) in enumerate(zip(CASES, singular.split(), plural.split(), strict=True)):
        values = []
        for article, form in zip((ARTICLES[gender][i], ARTICLES[gender][i + 4]), (sg, pl), strict=True):
            values.append("" if form == "—" else f"{article} {form}" if article and with_articles else form)
        if any(values):
            rows.append(["declension", "", gender, case, values])
    return rows


def editorial_nominal(lemma, gender):
    if lemma in NOUN_FORMS:
        return decline_pairs(gender, *NOUN_FORMS[lemma])
    if lemma in REGULAR_ADJECTIVES or lemma == "δικός":
        stem = lemma[:-2]
        endings = ADJECTIVE_ENDINGS if lemma != "δικός" else {
            "masculine": ("ός ού ό έ", "οί ών ούς οί"),
            "feminine": ("ή ής ή ή", "ές ών ές ές"),
            "neuter": ("ό ού ό ό", "ά ών ά ά"),
        }
        return [row for g, sets in endings.items()
                for row in decline_pairs(g, *[" ".join(stem + suffix for suffix in forms.split()) for forms in sets])]
    if lemma == "χίλιοι":
        plural = {"masculine": "χίλιοι χιλίων χίλιους χίλιοι",
                  "feminine": "χίλιες χιλίων χίλιες χίλιες", "neuter": "χίλια χιλίων χίλια χίλια"}
        return [row for g, forms in plural.items() for row in decline_pairs(g, "— — — —", forms, with_articles=False)]
    return []


def load_verb_forms():
    rows = {}
    for lemma, voice, present, imperfect, past, dependent, imperative in lines("supplement_verbs.tsv"):
        forms = dict(present=present.split(), imperfect=imperfect.split(),
                     aorist=past.split(), dependent=dependent.split())
        if any(len(values) != 6 for values in forms.values()):
            raise ValueError(f"{lemma}: six persons required")
        singular, plural = [item if item != "—" else "" for item in imperative.split()]
        if singular or plural:
            forms["impSimple"] = ["", singular, "", "", plural, ""]
        rows[lemma] = {voice: forms}
    return rows


def lines(name):
    with (ROOT / "scripts" / name).open(encoding="utf-8") as file:
        for line in file:
            if line.strip() and not line.startswith("#"):
                yield line.rstrip("\r\n").split("|")


def load_supplement():
    extra = {}
    for filename in SOURCE_FIELDS:
        for row in lines(filename):
            if filename == "milas_words.tsv":
                head, pos, ru, en = row
                level, origin = "A2", "Milas"
            else:
                level, head, pos, ru, en = row
                origin = "KLIK"
            article, lemma = head.split(" ", 1) if " " in head else ("", head)
            key = lemma, pos
            if key in extra or not all((lemma, pos, ru, en)):
                raise ValueError(f"{filename}: duplicate or incomplete card {head!r} ({pos})")
            extra[key] = dict(article=article, el=lemma, pos=pos, ru=ru, en=en, origin=origin, level=level)
    return extra


def exam_frequency(segments, index, inflected, targets):
    totals = collections.Counter()
    sources = collections.defaultdict(set)
    skill_sources = collections.defaultdict(lambda: collections.defaultdict(set))
    skills = collections.defaultdict(collections.Counter)
    by_variant = {seg["variant"]: seg["kind"] for seg in segments}
    for segment, batch in zip(segments, tokenize(segments), strict=True):
        level, variant = segment["level"], segment["variant"]
        for surface, lemma, tag in batch:
            key = resolve(surface, lemma, tag, index, inflected)
            if key not in targets:
                continue
            group = level, key
            totals[group] += 1
            sources[group].add(variant)
            if segment["kind"] in {"exam", "sample"}:
                skill = "listening" if segment["skill"] == "transcript" else segment["skill"]
                skills[group][skill] += 1
                skill_sources[group][skill].add(variant)
    result = {}
    for key in targets:
        result[key] = {}
        for level in ("A2", "B1"):
            group = level, key
            variants = sorted(sources[group])
            counts = collections.Counter(by_variant[v] for v in variants)
            result[key][level] = dict(count=totals[group], exams=counts["exam"], samples=counts["sample"],
                                      legacy=counts["legacy"], variants=variants, skills=skills[group],
                                      skillSources={k: sorted(v) for k, v in skill_sources[group].items()})
    return result


def nominal_forms(entries, card, article):
    lemma, pos, gender = card["el"], card["pos"], card["gender"]
    forms = declension(entries, pos, gender) if entries else []
    if not forms:
        forms = editorial_nominal(lemma, gender)
    if not article:
        return forms
    plural = article in {"τα", "οι"}
    if plural:
        forms = [[*row[:4], ["", row[4][1]]] for row in forms if row[0] == "declension" and row[4][1]]
    nominative = next((row for row in forms if row[0] == "declension" and row[3] == "nominative"), None)
    if not nominative:
        nominative = ["declension", "", gender, "nominative", ["", ""]]
        forms.insert(0, nominative)
    nominative[4][int(plural)] = article + " " + lemma
    return forms


def append_membership(words, extra):
    for level in ("A2", "B1"):
        start = max((word["ranks"].get(level, 0) for word in words), default=0)
        candidates = [word for word in words
                      if (row := extra.get((word["el"], word["pos"]))) and level not in word["ranks"]
                      and (row["level"] != "B1" or level == "B1")]

        def rank(word):
            evidence = word["freq"][level]
            return (-evidence["exams"], -evidence["samples"], -evidence["count"], -word["zipf"], fold(word["el"]))

        for position, word in enumerate(sorted(candidates, key=rank), start + 1):
            word["ranks"][level] = position


def main():
    site_file = SITE / "words.json"
    words = json.loads(site_file.read_bytes())
    words_by_key = {(word["el"], word["pos"]): word for word in words}
    extra = load_supplement()
    editorial_verbs = load_verb_forms()
    aliases = {(lemma, pos): forms.split("; ") for lemma, pos, forms in lines("milas_aliases.tsv")}
    segments = json.loads((CACHE / "corpus.json").read_bytes())
    keys = {fold(lemma) for lemma, _ in extra}
    keys.update(fold(form) for forms in aliases.values() for form in forms)
    index, inflected = dictionaries(keys)
    evidence = exam_frequency(segments, index, inflected, set(extra))
    added = collections.Counter()
    for key, row in extra.items():
        lemma, pos = key
        article = row["article"]
        card = words_by_key.get(key) or words_by_key.get((RENAMED.get(lemma), pos))
        if card is None and pos == "adj" and lemma in RECLASSIFIED:
            card = words_by_key.get((lemma, "verb"))
        if card is None:
            identifier = hashlib.sha1(f"{lemma}\0{pos}".encode()).hexdigest()[:14]
            card = dict(id="w-" + identifier, ranks={})
            words.append(card)
            added[row["origin"]] += 1
        existing_forms = card.get("forms", []) if card.get("el") == lemma else []
        prior = card.get("freq")
        # Preserve evidence assigned in the original corpus pass, which used a wider lemma index.
        freq = {level: (prior[level] if prior and prior[level]["count"] > evidence[key][level]["count"]
                        else evidence[key][level]) for level in ("A2", "B1")}
        card.update(el=lemma, pos=pos, ru=row["ru"], en=row["en"], topic=theme(row["en"]),
                    gender=ARTICLE_GENDERS.get(article, ""), translation="editorial",
                    origin=row["origin"], freq=freq,
                    klik=card.get("klik") or (row["level"] if row["origin"] == "KLIK" else ""),
                    zipf=zipf_frequency(lemma, "el"))
        entries = [e for e in index[fold(lemma)] if e["word"].casefold() == lemma.casefold() and e["pos"] == pos]
        if pos == "verb":
            forms = conjugation(entries, lemma, editorial_verbs.get(lemma))
        else:
            forms = nominal_forms(entries, card, article)
        card["forms"] = forms or existing_forms
        if article:
            card["article"] = article
        if lemma in INDECLINABLE and pos in {"adj", "noun"}:
            card["invariable"] = True
        card["reference"] = entries[0]["edition"] if entries else card.get("reference", "editorial")
        words_by_key[key] = card
    for key, forms in aliases.items():
        words_by_key[key]["aliases"] = forms

    append_membership(words, extra)
    # Capitalised nominatives in the original release are kept as stable IDs after a correction.
    assert len({word["id"] for word in words}) == len(words)
    review_words(words)
    print("New cards by source:", dict(added))
    print("Membership:", {level: sum(level in w["ranks"] for w in words) for level in ("A2", "B1")})
    print("Supplemental verbs without reference forms:",
          [w["el"] for w in words if w.get("origin") and w["pos"] == "verb" and not w["forms"]])


if __name__ == "__main__":
    main()
