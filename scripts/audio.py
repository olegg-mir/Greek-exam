"""Encode one independent Greek recording per card and pack the MP3 bytes for delivery."""

import ctypes
import hashlib
import json
import pathlib
import re
import unicodedata

import espeakng_loader
import lameenc


ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
AUDIO = ROOT / "docs" / "audio"
PACK_SIZE = 120
ARTICLE = {"masculine": "ο", "feminine": "η", "neuter": "το"}
# The Greek voice can read a lone character as a letter name. These are
# grammatical words on the cards, so pass their actual sounds to eSpeak.
SINGLE_CHARACTERS = {"ο": "[[o]]", "η": "[[i]]", "ή": "[[i]]"}


def load(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def spoken(text):
    return unicodedata.normalize("NFC", " ".join(text.split()))


def headword(word):
    article = ARTICLE.get(word["gender"])
    if not article:
        return word["el"]
    nominal = next((f for f in word["forms"] if f[0] == "declension" and f[3] == "nominative"), None)
    if nominal:
        return nominal[4][0] or nominal[4][1] or article + " " + word["el"]
    return article + " " + word["el"]


class GreekVoice:
    def __init__(self):
        self.library = ctypes.CDLL(espeakng_loader.get_library_path())
        self.chunks = []
        callback_type = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.POINTER(ctypes.c_short), ctypes.c_int, ctypes.c_void_p)
        self.callback = callback_type(self.collect)
        self.library.espeak_Initialize.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        self.library.espeak_Synth.argtypes = [
            ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint, ctypes.c_int, ctypes.c_uint,
            ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p,
        ]
        data = pathlib.Path(espeakng_loader.get_data_path()).parent
        self.rate = self.library.espeak_Initialize(2, 0, str(data).encode(), 0)
        if self.rate <= 0 or self.library.espeak_SetVoiceByName(b"el") != 0:
            raise RuntimeError("eSpeak NG could not open its standard Greek voice")
        self.library.espeak_SetParameter(1, 145, 0)
        self.library.espeak_SetSynthCallback(self.callback)

    def collect(self, samples, count, _events):
        if samples and count:
            self.chunks.append(ctypes.string_at(samples, count * 2))
        return 0

    def encode(self, text):
        override = SINGLE_CHARACTERS.get(text)
        message = (override or text).encode("utf-8")
        flags = 0x101 if override else 1  # UTF-8; enable embedded phonemes for the overrides.
        self.chunks.clear()
        if self.library.espeak_Synth(message, len(message) + 1, 0, 1, 0, flags, None, None) != 0:
            raise RuntimeError(f"Synthesis failed for {text!r}")
        self.library.espeak_Synchronize()
        pcm = b"".join(self.chunks)
        if not pcm or not pcm.strip(b"\x00"):
            raise ValueError(f"No speech generated for {text!r}")
        # A small tail prevents the encoder's padding from truncating the last sound.
        pcm += bytes(self.rate // 10 * 2)
        encoder = lameenc.Encoder()
        encoder.set_in_sample_rate(self.rate)
        encoder.set_channels(1)
        encoder.set_bit_rate(40)
        encoder.set_quality(2)
        return encoder.encode(pcm) + encoder.flush()


def main():
    AUDIO.mkdir(exist_ok=True)
    voice = GreekVoice()
    sources = [(item["id"], spoken(headword(item))) for item in load("words")]
    sources += [(item["id"], spoken(item["el"])) for item in load("phrases")]
    sources += [(item["id"], spoken(item["el"])) for item in load("practice") if item["skill"] == "listening"]
    sources.sort()
    packs, clips = {}, {}
    recordings = {}
    for start in range(0, len(sources), PACK_SIZE):
        batch = sources[start:start + PACK_SIZE]
        positions = []
        content = bytearray()
        for identifier, text in batch:
            if text not in recordings:
                recordings[text] = voice.encode(text)
            mp3 = recordings[text]
            positions.append((identifier, len(content), len(mp3), text))
            content.extend(mp3)
        name = "el-pack-" + hashlib.sha256(content).hexdigest()[:16] + ".bin"
        (AUDIO / name).write_bytes(content)
        packs[name] = len(content)
        for identifier, offset, length, text in positions:
            clips[identifier] = [name, offset, length, text]
    manifest = {"version": 2, "packs": packs, "clips": clips}
    (DATA / "audio.json").write_text(json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    for path in AUDIO.iterdir():
        if re.fullmatch(r"el-pack-[a-f0-9]{16}\.bin", path.name) and path.name not in packs:
            path.unlink()
    print(f"{len(clips)} clips in {len(packs)} packs ({sum(packs.values()):,} bytes)")


if __name__ == "__main__":
    main()
