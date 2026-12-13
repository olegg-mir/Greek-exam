"""Extract and deduplicate the locally supplied Greek exam corpus."""

import argparse
import concurrent.futures
import hashlib
import json
import pathlib
import re
import unicodedata

import pymupdf
from PIL import Image
from tesserocr import PyTessBaseAPI


ROOT = pathlib.Path(__file__).resolve().parents[1]
CACHE = ROOT / ".cache"
GREEK = re.compile(r"[Α-Ωα-ωάέήίόύώϊϋΐΰ]{2,}")
HISTORICAL = re.compile(r"([AB][12])_(201[5-8])_(reading|listening|writing|speaking)\.pdf")
SAMPLE = re.compile(r"([12])\._([ab][12])_")
SKILLS = {
    "katanohsi_grapta": "reading",
    "katanohsi_proforikoy": "listening",
    "paragogi_grapta": "writing",
    "oral": "speaking",
}
TEMPLATE = re.compile(
    r"πιστοπο[ιί]ηση επ[αά]ρκειας|κ[εέ]ντρο ελληνικ[ηή]ς γλ[ωώ]σσας|"
    r"κωδικ[οό]ς υποψηφ[ιί]ου|απαγορε[υύ]εται η αναπαραγωγ[ηή]|"
    r"συνεχ[ιί]στε στην επ[οό]μενη σελ[ιί]δα|\bμον[αά]δες\b|"
    r"εξετ[αά]σεις για την πιστοπο|κ[εέ]ντρο ελληνικ[ηή]ς|"
    r"κ[εέ]ντρο ελληνικ[ηή]σ γλ[ώω]σσασ|ελληνικ[ηή] δημοκρατ[ιί]α",
    re.IGNORECASE,
)


def fold(text):
    normalized = unicodedata.normalize("NFD", text.casefold())
    return "".join(char for char in normalized if not unicodedata.combining(char))


def sources():
    base = ROOT / "Greek exam" / "экзаменационные варианты"
    for path in sorted(base.rglob("*.pdf")):
        name = path.name
        historical = HISTORICAL.fullmatch(name)
        sample = SAMPLE.match(name)
        if historical:
            level, year, skill = historical.groups()
            yield path, f"KEG-{level}-{year}", level, "KEG", "exam", skill
        elif sample and path.parent.name in {"A2", "B1"}:
            number, level = sample.groups()
            skill = next((value for key, value in SKILLS.items() if key in name), None)
            if skill:
                yield path, f"KEG-{level.upper()}-S{number}", level.upper(), "KEG", "sample", skill
        elif re.fullmatch(r"[ab][12]_senaria(_2021)?\.pdf", name):
            level = name[:2].upper()
            number = "2" if "_2021" in name else "1"
            yield path, f"KEG-{level}-S{number}", level, "KEG", "sample", "transcript"
        elif "Δεκέμβριος - 2021" in name:
            yield path, "CY-A2-2021", "A2", "Cyprus legacy", "legacy", "combined"
        elif "Ιούλιος - 2010" in name:
            yield path, "CY-A2-2010", "A2", "Cyprus legacy", "legacy", "combined"


def extract(job):
    source, tessdata = job
    path, variant, level, organiser, kind, skill = source
    fingerprint = hashlib.sha256(path.read_bytes()).hexdigest()[:20]
    saved = CACHE / "pages" / f"{fingerprint}.json"
    if saved.exists():
        return source, json.loads(saved.read_text(encoding="utf-8"))
    pages = []
    with pymupdf.open(path) as pdf, PyTessBaseAPI(path=tessdata, lang="ell") as engine:
        for page in pdf:
            text = page.get_text(sort=True)
            ocr = len(GREEK.findall(text)) < 12
            quality = None
            if ocr:
                picture = page.get_pixmap(dpi=260, colorspace=pymupdf.csGRAY)
                engine.SetImage(Image.frombytes("L", (picture.width, picture.height), picture.samples))
                engine.SetSourceResolution(260)
                text = engine.GetUTF8Text()
                quality = engine.MeanTextConf()
            pages.append({"text": text, "ocr": ocr, "quality": quality})
    saved.write_text(json.dumps(pages, ensure_ascii=False), encoding="utf-8")
    print(variant, skill, len(pages), sum(p["ocr"] for p in pages), flush=True)
    return source, pages


def blocks(text):
    text = unicodedata.normalize("NFC", text)
    text = re.sub(r"(?<=[Α-Ωα-ωάέήίόύώ])-\s*\n\s*(?=[α-ωάέήίόύώ])", "", text)
    lines = []
    for line in text.splitlines():
        line = line.strip()
        if TEMPLATE.search(line) or len(GREEK.findall(line)) < 2:
            if len(line) < 3:
                lines.append("")
            continue
        lines.append(line)
    for section in re.split(r"\n{2,}", "\n".join(lines)):
        text = " ".join(section.split())
        if len(GREEK.findall(text)) >= 3:
            yield text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tessdata", required=True)
    parser.add_argument("--workers", type=int, default=7)
    args = parser.parse_args()
    (CACHE / "pages").mkdir(parents=True, exist_ok=True)
    jobs = [(source, args.tessdata) for source in sources()]
    # Keep the canonical split versions of KEG samples and past papers. The corresponding
    # compilation PDFs repeat these sections. Model answers and textbooks add no test events.
    seen = set()
    segments, coverage = [], []
    with concurrent.futures.ProcessPoolExecutor(args.workers) as pool:
        for source, pages in pool.map(extract, jobs):
            path, variant, level, organiser, kind, skill = source
            metadata = dict(variant=variant, level=level, organiser=organiser, kind=kind, skill=skill)
            count = 0
            duplicates = 0
            rejected_ocr = 0
            for idx, page in enumerate(pages, 1):
                if page["ocr"] and page["quality"] < 65:
                    rejected_ocr += 1
                    continue
                for block in blocks(page["text"]):
                    key = level, " ".join(GREEK.findall(fold(block)))
                    if key in seen:
                        duplicates += 1
                        continue
                    seen.add(key)
                    count += 1
                    segments.append(dict(metadata, page=idx, text=block))
            coverage.append(dict(metadata, file=path.name, pages=len(pages), ocr=sum(p["ocr"] for p in pages),
                                 accepted=count, duplicates=duplicates, lowQualityOCR=rejected_ocr))
    (CACHE / "corpus.json").write_text(json.dumps(segments, ensure_ascii=False), encoding="utf-8")
    (CACHE / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(segments)} accepted blocks from {len(coverage)} files")


if __name__ == "__main__":
    main()
