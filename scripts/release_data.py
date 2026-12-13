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

EXAMPLES = {
    "είμαι": "Είμαι στην Πάφο για δουλειά αυτή την εβδομάδα.",
    "έχω": "Έχω ραντεβού στις εννέα το πρωί.",
    "κάνω": "Κάνω τα ψώνια μου μετά τη δουλειά.",
    "πηγαίνω": "Πηγαίνω στη δουλειά με το λεωφορείο.",
    "πάω": "Θα πάω στο φαρμακείο πριν κλείσει.",
    "βλέπω": "Από το μπαλκόνι βλέπω τη θάλασσα.",
    "λέω": "Του λέω κάθε φορά την αλήθεια.",
    "μιλάω": "Μιλάω ελληνικά με τους συναδέλφους μου.",
    "μιλώ": "Μιλώ με τους γείτονές μου κάθε απόγευμα.",
    "μαθαίνω": "Μαθαίνω ελληνικά για να επικοινωνώ πιο εύκολα.",
    "θέλω": "Θέλω να μάθω πότε ξεκινούν τα μαθήματα.",
    "παίρνω": "Παίρνω το λεωφορείο από την κεντρική πλατεία.",
    "βρίσκω": "Δεν βρίσκω το κλειδί του διαμερίσματος.",
    "γράφω": "Γράφω ένα μήνυμα για να επιβεβαιώσω το ραντεβού.",
    "διαβάζω": "Διαβάζω την ανακοίνωση στον πίνακα.",
    "μένω": "Μένω κοντά στο κέντρο της Λευκωσίας.",
    "μπαίνω": "Μπαίνω στο γραφείο λίγο πριν από τις οκτώ.",
    "φεύγω": "Φεύγω από το σπίτι στις επτά κάθε πρωί.",
    "ακούω": "Ακούω τις οδηγίες πριν απαντήσω.",
    "δίνω": "Δίνω τα στοιχεία μου στην υπάλληλο.",
    "περιμένω": "Περιμένω το λεωφορείο μπροστά στο σχολείο.",
    "ζητώ": "Ζητώ πληροφορίες για το πρόγραμμα των μαθημάτων.",
    "ζητάω": "Ζητάω από την υπάλληλο μια απόδειξη.",
    "απαντώ": "Απαντώ στην επιστολή σήμερα το απόγευμα.",
    "απαντάω": "Απαντάω στο μήνυμά σου τώρα.",
    "πληρώνω": "Πληρώνω το ενοίκιο στην αρχή του μήνα.",
    "χρειάζομαι": "Χρειάζομαι ένα αντίγραφο της αίτησης.",
    "μπορώ": "Μπορώ να σας τηλεφωνήσω αύριο;",
    "πρέπει": "Πρέπει να φέρετε μαζί σας την ταυτότητά σας.",
    "έρχομαι": "Έρχομαι στο γραφείο σε δέκα λεπτά.",
    "γίνομαι": "Τι ώρα γίνεται η συνάντηση;",
    "αγοράζω": "Αγοράζω τα εισιτήρια από το διαδίκτυο.",
    "κλείνω": "Κλείνω ραντεβού για την ερχόμενη Τρίτη.",
    "ανοίγω": "Ανοίγω το παράθυρο όταν κάνει ζέστη.",
    "ενημερώνω": "Σας ενημερώνω ότι η εκδήλωση θα αρχίσει αργότερα.",
    "συμφωνώ": "Συμφωνώ με την πρότασή σου για τη συνάντηση.",
    "εύχομαι": "Εύχομαι να πετύχεις στις εξετάσεις.",
    "υπάρχω": "Υπάρχει ένα φαρμακείο δίπλα στον φούρνο.",
    "μπορεί": "Μπορεί να βρέξει το απόγευμα.",
    "πού": "Πού βρίσκεται η στάση του λεωφορείου;",
    "που": "Αυτή είναι η φίλη που μένει στη Λάρνακα.",
    "πώς": "Πώς μπορώ να υποβάλω την αίτηση;",
    "πως": "Μου είπε πως θα αργήσει λίγο.",
    "να": "Θέλω να αλλάξω την ώρα του ραντεβού.",
    "θα": "Θα σας στείλουμε την απάντηση με ηλεκτρονικό ταχυδρομείο.",
    "για": "Αγόρασα ένα βιβλίο για την αδελφή μου.",
    "από": "Το λεωφορείο έρχεται από τη Λάρνακα.",
    "σε": "Το μάθημα αρχίζει σε δέκα λεπτά.",
    "με": "Γύρισα σπίτι με τα πόδια.",
    "και": "Θα φέρω καφέ και σάντουιτς.",
    "ή": "Θα έρθετε τη Δευτέρα ή την Τρίτη;",
    "όταν": "Τηλεφώνησέ μου όταν φτάσεις.",
    "αν": "Αν βρέξει, η γιορτή θα γίνει μέσα.",
    "ότι": "Η ανακοίνωση λέει ότι το μουσείο κλείνει στις έξι.",
    "δεν": "Το κατάστημα δεν ανοίγει την Κυριακή.",
    "μην": "Μην ξεχάσεις να πάρεις την ταυτότητά σου.",
    "πολύ": "Η υπάλληλος ήταν πολύ ευγενική.",
    "λίγο": "Μπορείτε να μιλήσετε λίγο πιο αργά;",
    "σπίτι": "Το σπίτι μας είναι δίπλα σε μια μικρή πλατεία.",
    "μέρα": "Ήταν μια ζεστή μέρα του Ιουλίου.",
    "ημέρα": "Η πρώτη ημέρα των μαθημάτων είναι τη Δευτέρα.",
    "δουλειά": "Μετά τη δουλειά θα περάσω από το σούπερ μάρκετ.",
    "εργασία": "Η αγγελία αφορά εργασία μερικής απασχόλησης.",
    "αίτηση": "Κατέθεσα την αίτηση πριν από την προθεσμία.",
    "κόσμος": "Στη συναυλία είχε πολύ κόσμο.",
    "νερό": "Θα ήθελα ένα ποτήρι νερό, παρακαλώ.",
    "παιδί": "Το παιδί μιλάει ελληνικά στο σχολείο.",
    "χρόνος": "Δεν έχω αρκετό χρόνο για να τελειώσω την επιστολή.",
    "λόγος": "Ο λόγος της καθυστέρησης ήταν η κίνηση.",
    "ώρα": "Τι ώρα ξεκινά ο αγώνας;",
    "μέρος": "Βρήκα ένα ήσυχο μέρος για να διαβάσω.",
    "τρόπος": "Υπάρχει πιο εύκολος τρόπος να φτάσουμε εκεί;",
    "θέμα": "Το θέμα της έκθεσης είναι η προστασία του περιβάλλοντος.",
    "φίλος": "Ένας φίλος μου έρχεται το Σάββατο από την Πάφο.",
    "πόλη": "Η πόλη έχει ποδηλατόδρομους κατά μήκος της παραλίας.",
    "χώρα": "Θέλω να γνωρίσω καλύτερα τη χώρα όπου ζω.",
    "επιστολή": "Έστειλα την επιστολή στη διεύθυνση που μου δώσατε.",
    "διαμέρισμα": "Το διαμέρισμα έχει δύο υπνοδωμάτια και μπαλκόνι.",
    "εισιτήριο": "Αγόρασα εισιτήριο με επιστροφή.",
    "περιβάλλον": "Χρησιμοποιώ λιγότερο πλαστικό για να προστατεύσω το περιβάλλον.",
    "πληροφορία": "Μπορείτε να επιβεβαιώσετε αυτή την πληροφορία;",
    "τηλέφωνο": "Σημείωσα το τηλέφωνο του ιατρείου.",
    "συνάντηση": "Η συνάντηση μεταφέρθηκε για την Παρασκευή.",
    "ανακοίνωση": "Διάβασε την ανακοίνωση στην ιστοσελίδα του δήμου.",
    "αγγελία": "Είδα μια αγγελία για ένα μικρό διαμέρισμα.",
    "ραντεβού": "Έκλεισα ραντεβού με τον γιατρό για αύριο.",
    "εκδρομή": "Το σχολείο οργανώνει εκδρομή στο βουνό.",
    "μεγάλος": "Το μπαλκόνι είναι αρκετά μεγάλο για ένα τραπέζι.",
    "μικρός": "Ψάχνουμε ένα μικρό διαμέρισμα κοντά στο κέντρο.",
    "καλός": "Ήταν μια καλή ευκαιρία να εξασκήσω τα ελληνικά μου.",
    "δύσκολος": "Η τελευταία ερώτηση ήταν δύσκολη.",
    "εύκολος": "Η εγγραφή είναι εύκολη και γίνεται ηλεκτρονικά.",
}

NOUN_CONTEXT = {
    "education": ("Στο μάθημα μιλήσαμε για {acc}.", "Σημείωσα {acc} στο τετράδιό μου."),
    "work": ("Στη δουλειά συζητήσαμε για {acc}.", "Έστειλα ένα μήνυμα σχετικά με {acc}."),
    "travel": ("Πριν φύγουμε, ρώτησα για {acc}.", "Βρήκα πληροφορίες για {acc} στον οδηγό."),
    "food": ("Στο κατάστημα ρώτησα για {acc}.", "Στο μενού αναφέρεται {nom}."),
    "health": ("Ρώτησα τον γιατρό για {acc}.", "Η νοσοκόμα εξήγησε τι ισχύει για {acc}."),
    "home": ("Ρώτησα τον ιδιοκτήτη για {acc}.", "Στην αγγελία γίνεται λόγος για {acc}."),
    "people": ("Στη συζήτηση μιλήσαμε για {acc}.", "Ρώτησα τη φίλη μου για {acc}."),
    "city": ("Στον δήμο ζήτησα πληροφορίες για {acc}.", "Η ανακοίνωση αναφέρεται σε κάτι σχετικό με {acc}."),
    "environment": ("Στη συζήτηση αναφέρθηκε {nom}.", "Διάβασα ένα άρθρο για {acc}."),
    "culture": ("Στον οδηγό διάβασα για {acc}.", "Μιλήσαμε αρκετά για {acc}."),
    "communication": ("Ρώτησα σχετικά με {acc}.", "Στην επιστολή αναφέρεται {nom}."),
    "time": ("Η ανακοίνωση αναφέρεται σε κάτι σχετικό με {acc}.", "Στο πρόγραμμα αναφέρεται {nom}."),
    "general": ("Ζήτησα περισσότερες πληροφορίες για {acc}.", "Συζητήσαμε για {acc}."),
}
PERSONAL = re.compile(r"(male|female|person|someone|man\b|woman|people|human|customer|worker|[ -]er\b)")


def example(word):
    head, pos = word["el"], word["pos"]
    if head in EXAMPLES:
        return EXAMPLES[head], "authored"
    if pos in {"noun", "name", "proper-noun"}:
        forms = {group[3]: group[-1] for group in word["forms"] if group[0] == "declension" and not group[1]}
        nom = next((f for f in forms.get("nominative", []) if f), None)
        acc = next((f for f in forms.get("accusative", []) if f), None)
        if nom and acc:
            choices = NOUN_CONTEXT[word["topic"]]
            i = int(word["id"][-2:], 16) % len(choices)
            return choices[i].format(nom=nom, acc=acc), "pattern"
    if pos == "adj":
        for kind, degree, gender, case, forms in word["forms"]:
            if kind == "declension" and not degree and gender == "neuter" and case == "nominative" and forms[0]:
                adj = forms[0].removeprefix("το ")
                noun = "αποτέλεσμα" if not PERSONAL.search(word["en"]) else "παιδί"
                if int(word["id"][-2:], 16) % 2:
                    return f"Το {noun} φαινόταν {adj}.", "pattern"
                return f"Το {noun} ήταν {adj}.", "pattern"
    if pos == "verb":
        for kind, voice, tense, _, forms in word["forms"]:
            if kind == "verb" and tense == "aorist" and forms[0]:
                english = word["en"].lower()
                if re.search(r"say|speak|whisper|shout|ask|reply|mention|explain|inform", english):
                    return f"{forms[0].capitalize()} σχετικά με το περιστατικό.", "pattern"
                if re.search(r"arrive|walk|swim|run|leave|wake|sleep|laugh|cry|fall|return|sit|stand", english):
                    return f"{forms[0].capitalize()} νωρίς το πρωί.", "pattern"
                if re.search(r"buy|read|choose|find|sell|give|bring|take|keep|carry|accept|collect", english):
                    return f"{forms[0].capitalize()} αυτό που μου ζήτησαν.", "pattern"
        for kind, voice, tense, _, forms in word["forms"]:
            if kind == "verb" and tense == "subjSimple" and forms[0]:
                return f"Αύριο θα προσπαθήσω {forms[0]}.", "pattern"
    # The contextual teaching sentence is explicitly marked as a citation-form example.
    # It remains grammatical for indeclinable words or entries whose forms are incomplete.
    return f"Στο κείμενο συναντάμε τη λέξη «{head}».", "citation"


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
    args = parser.parse_args()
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
    print("Translated missing headwords", flush=True)
    for word in words:
        el, kind = example(word)
        word["example"] = dict(el=el, type=kind)
    ordinary = [w for w in words if w["example"]["type"] != "citation"]
    en = el_en([w["example"]["el"] for w in ordinary])
    ru = en_ru(en)
    for word, english, russian in zip(ordinary, en, ru, strict=True):
        word["example"].update(en=english, ru=russian)
    for word in words:
        if word["example"]["type"] == "citation":
            word["example"].update(en=f"We find the word “{word['el']}” in the text.",
                                   ru=f"В тексте встречается слово «{word['el']}».")
    (SITE / "words.json").write_text(json.dumps(words, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    coverage = json.loads((CACHE / "coverage.json").read_bytes())
    (SITE / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("Source cards", len(words), "phrases", len(expressions), "usage examples", len(ordinary), flush=True)


if __name__ == "__main__":
    main()
