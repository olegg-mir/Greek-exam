"""Rank exam lemmas and look up their modern Greek paradigms."""

import collections
import gzip
import hashlib
import itertools
import json
import pathlib
import re
import unicodedata

import openpyxl


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
GREEK = re.compile(r"[Α-Ωα-ωάέήίόύώϊϋΐΰ]+")
WORD = re.compile(r"[Α-Ωα-ωάέήίόύώϊϋΐΰ]+(?:[’'][Α-Ωα-ωάέήίόύώϊϋΐΰ]+)?")
RUSSIAN = re.compile("[а-яё]", re.IGNORECASE)
POS = {
    "NOUN": ("noun",), "PROPN": ("name", "proper-noun", "noun"), "ADJ": ("adj",),
    "VERB": ("verb",), "AUX": ("verb",), "ADV": ("adv",), "ADP": ("prep",),
    "CCONJ": ("conj",), "SCONJ": ("conj", "particle"), "PART": ("particle", "conj"),
    "DET": ("article", "det", "pron", "adj", "num"), "PRON": ("pron", "det", "adj"),
    "NUM": ("num", "adj", "noun"), "INTJ": ("intj",), "X": (),
}
POS_ORDER = ("noun", "verb", "adj", "adv", "pron", "prep", "conj", "particle",
             "article", "det", "num", "name", "proper-noun", "intj")
OUTDATED = {"obsolete", "archaic", "ancient", "misspelling", "nonstandard", "dialectal"}
ARTICLES = {
    "masculine": ("ο", "του", "τον", "", "οι", "των", "τους", ""),
    "feminine": ("η", "της", "την", "", "οι", "των", "τις", ""),
    "neuter": ("το", "του", "το", "", "τα", "των", "τα", ""),
}
GENDERS = tuple(ARTICLES)
NUMBERS = ("singular", "plural")
CASES = ("nominative", "genitive", "accusative", "vocative")
PERSONS = ("first-person", "second-person", "third-person")
TENSES = ("present", "imperfect", "aorist", "futureContinuous", "futureSimple",
          "perfect", "pluperfect", "futurePerfect", "subjContinuous", "subjSimple",
          "subjPerfect", "impContinuous", "impSimple", "participle")
AUX_PRESENT = "έχω έχεις έχει έχουμε έχετε έχουν".split()
AUX_PAST = "είχα είχες είχε είχαμε είχατε είχαν".split()
TRANSLATION_OVERRIDES = {
    "ο": ("the", "определённый артикль мужского рода"),
    "η": ("the", "определённый артикль женского рода"),
    "το": ("the", "определённый артикль среднего рода"),
    "σε": ("to; in; at", "в; на; к"), "να": ("to; that; may", "чтобы; пусть"),
    "θα": ("will; would", "частица будущего времени; бы"),
    "που": ("that; who; which; where", "который; что; где"),
    "πού": ("where?", "где? куда?"), "πως": ("that", "что"),
    "πώς": ("how?", "как?"), "οποίος": ("who; which", "который"),
    "είμαι": ("to be", "быть; находиться"), "έχω": ("to have", "иметь; у меня есть"),
    "κάνω": ("to do; to make", "делать; выполнять"), "λέω": ("to say; to tell", "говорить; сказать"),
    "πάω": ("to go", "идти; ехать"), "πηγαίνω": ("to go", "идти; ездить"),
    "θέλω": ("to want", "хотеть"), "παίρνω": ("to take; to get", "брать; получать"),
    "ακόμα": ("still; yet; even", "ещё; всё ещё; даже"),
    "ακόμη": ("still; yet; even", "ещё; всё ещё; даже"),
    "φορά": ("time; occasion", "раз; случай"), "χρόνος": ("time; year", "время; год"),
    "λόγος": ("reason; speech", "причина; речь"), "μέρος": ("part; place", "часть; место"),
    "τέλος": ("end; finally; fee", "конец; наконец; сбор"),
    "κάρτα": ("card", "карта; карточка"), "πρόβλημα": ("problem", "проблема"),
    "αφορά": ("concerns; is about", "касается; относится к"),
    "μπορώ": ("can; to be able to", "мочь; быть в состоянии"),
    "πρέπει": ("must; should", "нужно; следует"), "μου": ("my; to me", "мой; мне"),
    "του": ("his; to him", "его; ему"), "μας": ("our; to us", "наш; нам; нас"),
    "σας": ("your; to you", "ваш; вам; вас"), "τους": ("their; to them", "их; им"),
    "τι": ("what?", "что?"), "δεν": ("not", "не"), "μην": ("don't; lest", "не; чтобы не"),
    "ένας": ("one; a; an", "один; неопределённый артикль"),
    "άλλος": ("other; another", "другой; ещё один"), "ίδιος": ("same; oneself", "тот же; сам"),
    "πολύς": ("much; many", "много; многочисленный"), "πολύ": ("very; a lot", "очень; много"),
    "για": ("for; about", "для; за; о"), "από": ("from; since; than", "из; от; с; чем"),
    "με": ("with; by", "с; при помощи"), "και": ("and; also", "и; также"),
    "όταν": ("when", "когда"), "ότι": ("that", "что"), "ό,τι": ("whatever", "всё, что; что угодно"),
    "αυτός": ("this; he", "этот; он"), "εκείνος": ("that; he", "тот; он"),
    "κάθε": ("each; every", "каждый"), "όπως": ("as; like", "как; подобно"),
    "έξω": ("outside; out", "снаружи; наружу"), "μέσα": ("inside; in", "внутри; внутрь"),
    "τις": ("the; them", "определённый артикль жен. рода во мн. числе; их"),
    "τη": ("the; her", "определённый артикль жен. рода; её"), "της": ("her; to her", "её; ей"),
    "πει": ("to say (dependent form of λέω)", "сказать (зависимая форма λέω)"),
    "θου": ("put (literary imperative)", "положи (книжная повелительная форма)"),
    "μανάβικο": ("greengrocer's shop", "овощной магазин"),
    "πούλια": ("sequins; spangles", "блёстки; пайетки"),
    "σπίτι": ("house; home", "дом; жилище"), "μέρα": ("day; daytime", "день; дневное время"),
    "βράδυ": ("evening; night", "вечер; ночь"), "πρωί": ("morning", "утро"),
    "απόγευμα": ("afternoon", "вторая половина дня; после полудня"),
    "εξέταση": ("exam; examination", "экзамен; проверка; обследование"),
    "εξεταστικός": ("exam-related; examination", "экзаменационный"),
    "εξεταστής": ("examiner", "экзаменатор"),
    "σημειώνω": ("to note; to mark", "отмечать; записывать"),
    "σημείωση": ("note; remark", "заметка; примечание"), "σημειώσεις": ("notes", "заметки; конспект"),
    "εικόνα": ("picture; image; icon", "картинка; изображение; икона"),
    "ακούω": ("to hear; to listen", "слышать; слушать"),
    "αρέσω": ("to be liked; to appeal to", "нравиться"), "γίνομαι": ("to become; to happen", "становиться; происходить"),
    "λεπτό": ("minute; cent", "минута; цент"), "πρώτος": ("first", "первый"),
    "δεύτερος": ("second", "второй"), "τρίτος": ("third", "третий"),
    "φίλη": ("female friend; girlfriend", "подруга; девушка"),
    "ταιριάζω": ("to match; to suit", "сочетаться; подходить"),
    "απάντηση": ("answer; reply", "ответ"), "διάλογος": ("dialogue", "диалог"),
    "πληροφορία": ("information; piece of information", "информация; сведение"),
    "πίνακας": ("table; board; chart; painting", "таблица; доска; схема; картина"),
    "σου": ("your; to you", "твой; тебе"), "εκπομπή": ("programme; broadcast; emission", "передача; трансляция; выброс"),
    "καλά": ("well; fine", "хорошо; нормально"), "σωστός": ("correct; right", "правильный; верный"),
    "κάτω": ("below; down", "внизу; вниз; под"), "κάποιος": ("someone; some", "кто-то; какой-то"),
    "συμφωνώ": ("to agree", "соглашаться"), "ακολουθώ": ("to follow", "следовать; идти за"),
    "ζητάω": ("to ask for; to look for", "просить; искать"), "ζητώ": ("to ask for; to look for", "просить; искать"),
    "αγοράζω": ("to buy", "покупать"), "υπάλληλος": ("employee; clerk", "сотрудник; служащий"),
    "ποιος": ("who?; which?", "кто? какой?"), "κανένας": ("anyone; no one", "кто-нибудь; никто"),
    "προσεκτικά": ("carefully; attentively", "внимательно; осторожно"),
    "γράφω": ("to write; to record", "писать; записывать"), "νέος": ("young; new", "молодой; новый"),
    "έρχομαι": ("to come", "приходить; приезжать"), "πόσο": ("how much?; how many?", "сколько?"),
    "ενδιαφέρω": ("to interest", "интересовать"), "ενδιαφέρομαι": ("to be interested", "интересоваться"),
    "καθώς": ("as; while; since", "по мере того как; пока; так как"),
    "κρατώ": ("to hold; to keep", "держать; сохранять"), "κρατάω": ("to hold; to keep", "держать; сохранять"),
    "χώρος": ("space; area; venue", "пространство; место; помещение"),
    "μπροστά": ("in front; ahead", "впереди; перед"), "πιο": ("more; -er", "более; показатель сравнительной степени"),
    "ραδιοφωνικός": ("radio; broadcast on radio", "радиовещательный; радио-"),
    "συμπληρώνω": ("to fill in; to complete", "заполнять; дополнять"),
    "μένω": ("to live; to stay; to remain", "жить; оставаться"),
    "υπογράφω": ("to sign", "подписывать"), "ηλεκτρονικός": ("electronic; online", "электронный; онлайн"),
    "πρόταση": ("sentence; proposal", "предложение (фраза или инициатива)"),
    "συζήτηση": ("discussion; conversation", "обсуждение; разговор"),
    "σύντομος": ("short; brief", "короткий; краткий"), "πότε": ("when?", "когда?"),
    "λίγο": ("a little; a bit", "немного; чуть-чуть"), "λίγος": ("little; few", "небольшой; немногочисленный"),
    "παιδεία": ("education; culture", "образование; культура"),
    "συχνά": ("often", "часто"), "πληρώνω": ("to pay", "платить; оплачивать"),
    "τελικά": ("in the end; eventually", "в итоге; в конце концов"),
    "μιλώ": ("to speak; to talk", "говорить; разговаривать"), "μιλάω": ("to speak; to talk", "говорить; разговаривать"),
    "συνολικά": ("in total; overall", "всего; в целом"),
    "κινηματογράφος": ("cinema; film", "кинотеатр; кинематограф"),
    "περιοχή": ("area; region; district", "район; местность; регион"),
    "συνέχεια": ("continuation; afterwards", "продолжение; далее"),
    "μερικοί": ("some; a few", "некоторые; несколько"),
    "συνήθως": ("usually", "обычно"), "φτάνω": ("to arrive; to reach", "прибывать; достигать"),
    "προσπαθώ": ("to try; to make an effort", "стараться; пытаться"),
    "βοηθώ": ("to help", "помогать"), "βοηθάω": ("to help", "помогать"),
    "βοηθήσει": ("to help (dependent form)", "помочь (зависимая форма)"),
    "λείπω": ("to be absent; to be missing", "отсутствовать; не хватать"),
    "κουτάκι": ("small box; checkbox; small can", "коробочка; клетка для отметки; баночка"),
    "μαθαίνω": ("to learn; to find out", "учиться; узнавать"),
    "διάφορος": ("various; different", "различный; разный"),
    "προφορικός": ("oral; spoken", "устный"), "ξεκινώ": ("to start; to set off", "начинать; отправляться"),
    "προσφέρω": ("to offer; to provide", "предлагать; предоставлять"),
    "ένα": ("one; a; an", "один; неопределённый артикль среднего рода"),
    "δύο": ("two", "два"), "τρία": ("three", "три"), "τρεις": ("three", "три"),
    "τέσσερα": ("four", "четыре"), "τέσσερις": ("four", "четыре"),
    "πέντε": ("five", "пять"), "έξι": ("six", "шесть"), "επτά": ("seven", "семь"),
    "εφτά": ("seven", "семь"), "οκτώ": ("eight", "восемь"), "οχτώ": ("eight", "восемь"),
    "εννέα": ("nine", "девять"), "εννιά": ("nine", "девять"), "δέκα": ("ten", "десять"),
    "έντεκα": ("eleven", "одиннадцать"), "δώδεκα": ("twelve", "двенадцать"),
    "δεκατρία": ("thirteen", "тринадцать"), "είκοσι": ("twenty", "двадцать"),
    "εκατό": ("one hundred", "сто"),
}
ALIASES = {"κι": "και", "στους": "σε", "στις": "σε", "στο": "σε", "στα": "σε",
           "στη": "σε", "στην": "σε", "στον": "σε", "στου": "σε", "στης": "σε", "στων": "σε"}
SURFACE_LEMMAS = {
    "βοηθήσει": ("βοηθώ", "verb"), "μιλήσει": ("μιλώ", "verb"), "φάει": ("τρώω", "verb"),
    "βρέξει": ("βρέχω", "verb"), "μάθει": ("μαθαίνω", "verb"), "πει": ("λέω", "verb"),
    "βρει": ("βρίσκω", "verb"), "κάνουν": ("κάνω", "verb"), "κάνετε": ("κάνω", "verb"),
    "κοιμηθεί": ("κοιμάμαι", "verb"), "περάσει": ("περνάω", "verb"), "πείσει": ("πείθω", "verb"),
    "κλέψει": ("κλέβω", "verb"), "ζήσει": ("ζω", "verb"), "πουλήσει": ("πουλάω", "verb"),
    "χαθεί": ("χάνομαι", "verb"), "δεχτεί": ("δέχομαι", "verb"), "πάω": ("πηγαίνω", "verb"),
    "μπορεί": ("μπορώ", "verb"), "αγαπημένος": ("αγαπημένος", "adj"),
    "παντρεμένος": ("παντρεμένος", "adj"), "χαμένος": ("χαμένος", "adj"),
    "χαριτωμένος": ("χαριτωμένος", "adj"), "χωρισμένος": ("χωρισμένος", "adj"),
    "επιτυχημένος": ("επιτυχημένος", "adj"), "καθυστερημένος": ("καθυστερημένος", "adj"),
    "μαθήματα": ("μάθημα", "noun"), "μαθημάτων": ("μάθημα", "noun"),
    "εκπτώσεις": ("έκπτωση", "noun"), "γράμματα": ("γράμμα", "noun"),
    "εκδόσεις": ("έκδοση", "noun"), "σημειώσεις": ("σημείωση", "noun"),
    "παρακάτω": ("παρακάτω", "adv"), "δίπλα": ("δίπλα", "adv"),
    "σου": ("σου", "pron"), "μου": ("μου", "pron"), "εγώ": ("εγώ", "pron"),
}
NOISE = {"πβ", "κος", "θου", "γα", "αγνά", "πι", "σι", "νετ"}
INDECLINABLE_NOUNS = {
    "ευρώ", "πάρτι", "φεστιβάλ", "χόμπι", "μετρό", "μπουφάν", "κλικ", "κακάο", "σετ",
    "σουπερμάρκετ", "πάρκινγκ", "μπαρ", "αξεσουάρ", "μενού", "μπάσκετ", "τζιν",
    "σπορ", "ντους", "σκι",
}
MANUAL_VERBS = {
    "μιλώ": {
        "present": "μιλώ μιλάς μιλά μιλάμε μιλάτε μιλούν",
        "imperfect": "μιλούσα μιλούσες μιλούσε μιλούσαμε μιλούσατε μιλούσαν",
        "aorist": "μίλησα μίλησες μίλησε μιλήσαμε μιλήσατε μίλησαν",
        "dependent": "μιλήσω μιλήσεις μιλήσει μιλήσουμε μιλήσετε μιλήσουν",
        "impSimple": "— μίλησε — — μιλήστε —",
        "impContinuous": "— μίλα — — μιλάτε —", "participle": "μιλώντας",
    },
    "νοικιάζω": {
        "present": "νοικιάζω νοικιάζεις νοικιάζει νοικιάζουμε νοικιάζετε νοικιάζουν",
        "imperfect": "νοίκιαζα νοίκιαζες νοίκιαζε νοικιάζαμε νοικιάζατε νοίκιαζαν",
        "aorist": "νοίκιασα νοίκιασες νοίκιασε νοικιάσαμε νοικιάσατε νοίκιασαν",
        "dependent": "νοικιάσω νοικιάσεις νοικιάσει νοικιάσουμε νοικιάσετε νοικιάσουν",
        "impSimple": "— νοίκιασε — — νοικιάστε —", "participle": "νοικιάζοντας",
    },
    "συμβαίνω": {
        "present": "— — συμβαίνει — — συμβαίνουν",
        "imperfect": "— — συνέβαινε — — συνέβαιναν",
        "aorist": "— — συνέβη — — συνέβησαν",
        "dependent": "— — συμβεί — — συμβούν",
    },
}
FUNCTIONS = set(TRANSLATION_OVERRIDES) | {"ή", "αν", "ως", "έτσι", "όχι", "ναι", "εγώ", "εσύ"}


def fold(value):
    return "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))


def plain(value):
    return " ".join(re.sub(r"<[^>]*>|\[\[|\]\]", "", value).split())


def eligible(entry):
    return [s for s in entry.get("senses", []) if not (OUTDATED & set(s.get("tags", [])))
            and not s.get("form_of") and not s.get("alt_of")
            and s.get("glosses") and "form-of" not in s.get("tags", [])]


def klik_levels():
    path = ROOT / "Greek exam" / "Klik glossary A1-B1.xlsx"
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    levels = {}
    for row in book["unique"].iter_rows(values_only=True, min_row=2, max_col=3):
        lemma, _, level = row
        if isinstance(lemma, str) and WORD.fullmatch(lemma.strip()) and level in {"A1", "A2", "B1"}:
            levels[fold(lemma.strip())] = level
    book.close()
    return levels


def tokenize(segments):
    store = CACHE / "tokens.json"
    if store.exists():
        return json.loads(store.read_bytes())
    import spacy

    model = spacy.load("el_core_news_sm", exclude=["ner"])
    result = []
    for doc in model.pipe((seg["text"] for seg in segments), batch_size=48):
        result.append([(t.text, t.lemma_, t.pos_) for t in doc
                       if WORD.fullmatch(t.text) and (len(t.text) > 1 or t.text.casefold() in "οηή")])
    store.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


def dictionaries(keys):
    index = collections.defaultdict(list)
    inflected = collections.defaultdict(set)
    for lang in ("en", "el"):
        with gzip.open(CACHE / f"{lang}-wiki-el.jsonl.gz", "rt", encoding="utf-8") as file:
            for line in file:
                d = json.loads(line)
                word = d.get("word", "")
                pos = d.get("pos", "")
                if pos not in POS_ORDER or not WORD.fullmatch(word):
                    continue
                key = fold(word)
                senses = eligible(d)
                if key in keys:
                    for sense in d.get("senses", []):
                        for relation in sense.get("form_of", []):
                            lemma = relation.get("word", "")
                            if WORD.fullmatch(lemma):
                                inflected[key].add((fold(lemma), pos))
                if not senses or key not in keys:
                    continue
                d["usable"] = senses
                d["edition"] = lang
                index[key].append(d)
    for key, entries in index.items():
        entries.sort(key=lambda d: (d["edition"] == "en", len(d.get("forms", ()))), reverse=True)
        for d in entries:
            for f in d.get("forms", []):
                if f.get("source") in {"conjugation", "declension"} and WORD.fullmatch(f.get("form", "")):
                    form = fold(f["form"])
                    if form in keys and form != key:
                        inflected[form].add((key, d["pos"]))
    return index, inflected


def resolve(surface, lemma, tag, index, inflected):
    if fold(surface) in NOISE:
        return None
    correction = SURFACE_LEMMAS.get(surface.casefold())
    if correction:
        word, pos = correction
        if any(d["pos"] == pos and d["word"] == word for d in index.get(fold(word), ())):
            return correction
    if tag in {"PROPN", "X"} and surface.isupper() and len(surface) > 1:
        return None
    surface_key = fold(surface)
    if surface_key in ALIASES and tag in {"ADP", "DET", "CCONJ"}:
        surface = lemma = ALIASES[surface_key]
        surface_key = fold(surface)
    lkey = fold(lemma)
    ordered = []
    # A resolved dictionary lemma wins over guesses from an ambiguous surface form.
    for key, raw in dict.fromkeys(((lkey, lemma), (surface_key, surface))):
        ordered.extend(d for d in index.get(key, []) if d["pos"] in POS.get(tag, ())
                       and (d["word"].casefold() == raw.casefold() or raw.isupper()))
    if not ordered:
        matches = [(key, pos) for key, pos in inflected.get(surface_key, ()) if pos in POS.get(tag, ())]
        candidates = sorted({key for key, _ in matches})
        if len(candidates) == 1:
            ordered = [d for d in index.get(candidates[0], []) if d["pos"] in POS.get(tag, ())]
    if not ordered and surface.casefold() in FUNCTIONS:
        ordered = index.get(surface_key, [])
    for entry in ordered:
        word = entry["word"]
        if tag == "PROPN" and entry["pos"] in {"name", "proper-noun"}:
            # Keep weekdays and months, while excluding personal and place names.
            if not any(t in " ".join(c.get("name", "") if isinstance(c, dict) else c
                                     for c in s.get("categories", [])).lower() for s in entry["usable"]
                       for t in ("weekday", "month", "days of the week")):
                continue
        if fold(word) == surface_key and word.lower() != surface.lower():
            exact = next((d for d in ordered if d["pos"] == entry["pos"] and d["word"].lower() == surface.lower()), None)
            if exact:
                entry = exact
        return entry["word"], entry["pos"]
    return None


def gender_of(entries):
    for entry in entries:
        if entry["word"] == "μέρα":
            return "feminine"
        if entry["word"] in INDECLINABLE_NOUNS:
            return "neuter"
        for f in entry.get("forms", []):
            tags = set(f.get("tags", ()))
            if "nominative" in tags and "plural" not in tags and f.get("form") == entry["word"]:
                gender = next((g for g in GENDERS if g in tags), None)
                if gender:
                    return gender
        for tag in itertools.chain(entry.get("tags", ()), *(s.get("tags", ()) for s in entry["usable"])):
            if tag in GENDERS:
                return tag
        for form in entry.get("forms", ()):
            template = form.get("form", "")
            match = re.match("el-n([MFN])-", template)
            if match:
                return {"M": "masculine", "F": "feminine", "N": "neuter"}[match.group(1)]
        for template in entry.get("head_templates", ()):
            for value in template.get("args", {}).values():
                if value in ("m", "f", "n"):
                    return dict(m="masculine", f="feminine", n="neuter")[value]
            expansion = template.get("expansion", "")
            match = re.search(r" (m|f|n)(?:$|[ (])", expansion)
            if match:
                return dict(m="masculine", f="feminine", n="neuter")[match.group(1)]
    return ""


def form_values(entries):
    seen = set()
    has_english_table = any(entry["edition"] == "en" and len(entry.get("forms", ())) > 25
                            for entry in entries)
    for entry in entries:
        for f in entry.get("forms", []):
            speech = plain(f.get("form", ""))
            speech = re.sub(r"\s*\([^()]*→[^()]*\)", "", speech).strip()
            tags = set(f.get("tags", ()))
            if not speech or not GREEK.search(speech) or not re.fullmatch(r"[Α-Ωα-ωάέήίόύώϊϋΐΰ\s(),’'/…-]+", speech):
                continue
            if tags & (OUTDATED | {"table-tags", "inflection-template", "romanization", "rare", "error-unknown-tag"}):
                continue
            raw = fold(" ".join(f.get("raw_tags", ())))
            if entry["edition"] == "el" and f.get("source") == "conjugation":
                if has_english_table:
                    continue
                if "παθητ" in raw:
                    tags.add("passive")
                if "συνοπτ" in raw or "στιγμιαι" in raw:
                    tags.add("perfective")
                if "εξακολουθ" in raw or "διαρκ" in raw:
                    tags.add("imperfective")
            key = speech, frozenset(tags)
            if key not in seen:
                seen.add(key)
                yield speech, tags, f.get("source")


def declension(entries, pos, gender):
    groups = {}
    precise = set()
    for speech, tags, source in form_values(entries):
        if source != "declension":
            continue
        number = next((n for n in NUMBERS if n in tags), None)
        case = next((c for c in CASES if c in tags), None)
        if not number or not case:
            continue
        g = gender if pos in {"noun", "name", "proper-noun"} else next((x for x in GENDERS if x in tags), "")
        degree = next((x for x in ("comparative", "superlative") if x in tags), "")
        k = ("declension", degree, g, case)
        values = groups.setdefault(k, ["", ""])
        slot = NUMBERS.index(number)
        if g in ARTICLES and pos in {"noun", "name", "proper-noun", "adj"}:
            article = ARTICLES[g][CASES.index(case) + 4 * slot]
            if article == "την" and not re.match(r"[αεηιουωκπτξψ]|μπ|ντ|γκ|τσ|τζ", fold(speech)):
                article = "τη"
            if article and not speech.startswith(article + " "):
                speech = article + " " + speech
        if (k, slot) not in precise:
            values[slot] = speech
            precise.add((k, slot))
    for degree in ("comparative", "superlative"):
        forms = list(dict.fromkeys(speech for speech, tags, source in form_values(entries)
                                   if degree in tags and source != "declension"))
        if forms:
            groups["degree", degree, "", ""] = forms[:6]
    word = entries[0]["word"]
    if word in INDECLINABLE_NOUNS and pos == "noun" and not groups:
        for i, case in enumerate(CASES):
            singular, plural = ARTICLES["neuter"][i], ARTICLES["neuter"][4 + i]
            groups["declension", "", "neuter", case] = [(prefix + " " + word).strip() for prefix in (singular, plural)]
    return [[*k, values] for k, values in groups.items()]


def conjugation(entries, word, editorial_forms=None):
    paradigms = {}
    extras = []
    for speech, tags, source in form_values(entries):
        if source not in {"conjugation", "header"}:
            continue
        voice = "passive" if "passive" in tags or "mediopassive" in tags else "active"
        number = next((n for n in NUMBERS if n in tags), None)
        person = next((p for p in PERSONS if p in tags), None)
        if "participle" in tags or "gerund" in tags:
            extras.append((voice, speech))
            continue
        if tags & {"nonfinite", "infinitive", "infinitive-aorist"}:
            speech = speech.removeprefix("να ")
            paradigms.setdefault(voice, {}).setdefault("nonfinite", [speech])
            continue
        if "imperative" in tags and number:
            person = person or "second-person"
        if not person or not number:
            continue
        i = 3 * NUMBERS.index(number) + PERSONS.index(person)
        aspect = "perfective" in tags and "imperfective" not in tags
        if "imperative" in tags:
            tense = "impSimple" if aspect or "aorist" in tags else "impContinuous"
        elif "dependent" in tags or "subjunctive" in tags:
            tense = ("dependent" if aspect or "aorist" in tags or "dependent" in tags else
                     "subjPerfect" if speech.startswith(("να έχ", "να είχ")) else "subjContinuous")
            speech = re.sub(r"^(να|ας) ", "", speech)
            if tense in {"subjContinuous", "subjPerfect"}:
                speech = "να " + speech
        elif "aorist" in tags or "past" in tags and aspect:
            tense = "aorist"
        elif "pluperfect" in tags:
            tense = "pluperfect"
        elif "future" in tags:
            tense = ("futurePerfect" if "perfect" in tags else
                     "futureSimple" if aspect or not tags & {"imperfect", "imperfective"} else "futureContinuous")
        elif "imperfect" in tags or "past" in tags or "past-continuous" in tags:
            tense = "imperfect"
        elif "perfect" in tags:
            tense = "perfect"
        elif "present" in tags:
            tense = "present"
        else:
            continue
        values = paradigms.setdefault(voice, {}).setdefault(tense, [""] * 6)
        if not values[i]:
            values[i] = speech
    if word in MANUAL_VERBS:
        paradigms.setdefault("active", {}).update({
            name: [part if part != "—" else "" for part in values.split()]
            for name, values in MANUAL_VERBS[word].items()
        })
    for voice, forms in (editorial_forms or {}).items():
        paradigms.setdefault(voice, {}).update(forms)
    for voice, forms in paradigms.items():
        for basic, derived in (("present", (("futureContinuous", "θα"), ("subjContinuous", "να"))),
                               ("dependent", (("futureSimple", "θα"), ("subjSimple", "να")))):
            if basic in forms:
                for name, prefix in derived:
                    values = forms.setdefault(name, [""] * 6)
                    for i, value in enumerate(forms[basic]):
                        if value and not values[i]:
                            values[i] = f"{prefix} {value}"
        stem = forms.get("nonfinite", [""])[0]
        if not stem and "dependent" in forms:
            stem = forms["dependent"][2]
        if stem and not stem.startswith(("να ", "θα ")):
            for name, auxiliaries, pre in (("perfect", AUX_PRESENT, ""), ("pluperfect", AUX_PAST, ""),
                                           ("futurePerfect", AUX_PRESENT, "θα "), ("subjPerfect", AUX_PRESENT, "να ")):
                forms.setdefault(name, [f"{pre}{aux} {stem}" if forms.get("dependent", [""] * 6)[i] or
                                       "dependent" not in forms else "" for i, aux in enumerate(auxiliaries)])
    if word in {"είμαι", "έχω", "πρέπει"}:
        special = paradigms.setdefault("active", {})
        if word == "είμαι":
            special.update(present="είμαι είσαι είναι είμαστε είστε είναι".split(),
                           imperfect="ήμουν ήσουν ήταν ήμασταν ήσασταν ήταν".split())
        if word == "έχω":
            special.update(present=AUX_PRESENT, imperfect=AUX_PAST)
        if word == "πρέπει":
            special.clear()
            special.update(present=["", "", "πρέπει", "", "", ""], imperfect=["", "", "έπρεπε", "", "", ""])
        special["futureContinuous"] = ["θα " + item if item else "" for item in special["present"]]
        special["subjContinuous"] = ["να " + item if item else "" for item in special["present"]]
    for voice, speech in dict.fromkeys(extras):
        values = paradigms.setdefault(voice, {}).setdefault("participle", [])
        if speech not in values:
            values.append(speech)
    return [["verb", voice, tense, "", forms[tense]]
            for voice, forms in paradigms.items() for tense in TENSES if tense in forms and any(forms[tense])]


def translations(entries, word):
    if word in TRANSLATION_OVERRIDES:
        en, ru = TRANSLATION_OVERRIDES[word]
        return en, ru, "editorial"
    out = {}
    for lang in ("en", "ru"):
        choices = []
        for entry in entries:
            entries_translations = [t for t in entry.get("translations", ()) if t.get("lang_code") == lang]
            choices.extend(plain(t["word"]) for t in entries_translations if t.get("word") and "[" not in t["word"])
        if lang == "en":
            glosses = [plain(g) for d in entries if d["edition"] == "en" for s in d["usable"]
                       for g in s["glosses"][:1] if not GREEK.search(g) and 1 < len(g) < 82 and "alternative" not in g.lower()]
            choices = glosses + choices
        if lang == "ru":
            choices = [choice for choice in choices if RUSSIAN.search(choice)]
        normalized = [re.sub(r"\s*\([^()]{5,}\)", "", choice).strip(" .;")
                      for choice in choices if 0 < len(choice) < 62]
        out[lang] = "; ".join(list(dict.fromkeys(f for f in normalized if f))[:2])
    return out["en"], out["ru"], "lexicon"


TOPICS = {
    "education": r"school|student|teach|educat|lesson|course|classroom|stud(y|ies)|university|exam|book|read",
    "work": r"employ|job|career|worker|workplace|office|salary|appointment|business|company|profession|work",
    "travel": r"travel|transport|flight|ship|tour|route|journey|trip|passport|luggage|ticket|train|airport|bus|hotel|station|vehicle",
    "food": r"food|eat\b|drink|cook|meal|fruit|vegetabl|meat|fish|bread|coffee|restaurant|diet|sweet|taste",
    "health": r"health|sick|diseas|doctor|hospital|treatment|dental|medic|patient|pain|exercise|pharmac",
    "home": r"house|apartment|furniture|room|rent|household|garden|flat|building|kitchen|bed",
    "people": r"family|parent|friend|marr(y|iage)|daughter|sister|brother|son\b|people|mother|child|father|human|staff",
    "city": r"market|shop|price|money|pay|street|store|cost|buy|sell|city|village|town|bank|service|consumer",
    "environment": r"water|natur(e|al)|river|sea\b|animal|weather|temperature|climat|forest|recycl|environment|plant|mountain",
    "culture": r"music|movie|film|museum|artist|celebrat|festival|art\b|tradition|sport|football|theat|game|dance",
    "communication": r"writ(e|ing|ten)|message|talk|say|ask|letter|answer|question|communication|email|opinion|speak|information",
    "time": r"time|year|month|week|day|hour|today|yesterday|tomorrow|soon|minute|period|later|morning|evening",
}


def theme(english):
    return next((topic for topic, regex in TOPICS.items() if re.search(regex, english.casefold())), "general")


def main():
    segments = json.loads((CACHE / "corpus.json").read_bytes())
    tokens = tokenize(segments)
    klik = klik_levels()
    keys = set(klik) | {fold(x) for batch in tokens for surface, lemma, _ in batch for x in (surface, lemma)}
    keys.update(fold(lemma) for lemma, _ in SURFACE_LEMMAS.values())
    index, inflected = dictionaries(keys)
    totals = collections.Counter()
    sources = collections.defaultdict(set)
    skills = collections.defaultdict(collections.Counter)
    skill_sources = collections.defaultdict(lambda: collections.defaultdict(set))
    for segment, batch in zip(segments, tokens, strict=True):
        variant, level = segment["variant"], segment["level"]
        for surface, lemma, tag in batch:
            key = resolve(surface, lemma, tag, index, inflected)
            if key:
                totals[level, key] += 1
                sources[level, key].add(variant)
                if segment["kind"] in {"exam", "sample"}:
                    skill = "listening" if segment["skill"] == "transcript" else segment["skill"]
                    skills[level, key][skill] += 1
                    skill_sources[level, key][skill].add(variant)
    data = {}
    membership = collections.defaultdict(dict)
    for level in ("A2", "B1"):
        def rank(k):
            variants = sources[level, k]
            historical = sum(s[-4:].isdigit() and s.startswith("KEG") for s in variants)
            samples = sum("-S" in s for s in variants)
            return -historical, -samples, -totals[level, k], fold(k[0]), k[1]
        candidates = [key for lv, key in totals if lv == level and
                      (any(x.startswith("KEG") for x in sources[level, key]) or fold(key[0]) in klik)]
        # Build the starting exam deck. Supplemental vocabulary is added afterwards.
        starting_size = 1250
        selected = sorted(candidates, key=rank)[:starting_size]
        # When OCR and reference corpus do not cover the target, prefer level-tagged KLIK headwords.
        if len(selected) < starting_size:
            visited = set(selected)
            for key, lv in sorted(klik.items(), key=lambda p: (p[1] != level, p[0])):
                if level == "A2" and lv == "B1":
                    continue
                d = next(iter(index.get(key, ())), None)
                if d and (d["word"], d["pos"]) not in visited:
                    visited.add((d["word"], d["pos"]))
                    selected.append((d["word"], d["pos"]))
                if len(selected) == starting_size:
                    break
        for i, key in enumerate(selected, 1):
            membership[key][level] = i
        print(level, "candidates", len(candidates), "selected", len(selected), flush=True)
    for (word, pos), ranks in membership.items():
        key = word, pos
        entries = [e for e in index[fold(word)] if e["word"] == word and e["pos"] == pos]
        en, ru, translation_kind = translations(entries, word)
        gender = gender_of(entries) if pos in {"noun", "name", "proper-noun"} else ""
        forms = conjugation(entries, word) if pos == "verb" else declension(entries, pos, gender)
        identifier = "w-" + hashlib.sha1(f"{word}\0{pos}".encode()).hexdigest()[:14]
        occurrences = {}
        for level in ("A2", "B1"):
            variants = sorted(sources[level, key])
            occurrences[level] = {
                "count": totals[level, key],
                "exams": sum(s[-4:].isdigit() and s.startswith("KEG") for s in variants),
                "samples": sum("-S" in s for s in variants),
                "legacy": sum(s.startswith("CY-") for s in variants),
                "variants": variants,
                "skills": skills[level, key],
                "skillSources": {skill: sorted(variants) for skill, variants in skill_sources[level, key].items()},
            }
        source = entries[0]["edition"]
        data[identifier] = dict(id=identifier, el=word, en=en, ru=ru, ranks=ranks, pos=pos,
                                topic=theme(en), gender=gender, forms=forms, freq=occurrences,
                                reference=source, translation=translation_kind, klik=klik.get(fold(word), ""))
    (CACHE / "words.json").write_text(json.dumps(list(data.values()), ensure_ascii=False), encoding="utf-8")
    print("Cards:", len(data), "missing EN:", sum(not w["en"] for w in data.values()),
          "missing RU:", sum(not w["ru"] for w in data.values()), flush=True)


if __name__ == "__main__":
    main()
