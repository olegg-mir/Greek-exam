"""Render short Greek utterances to cacheable MP3 sprites."""

import array
import hashlib
import json
import pathlib
import subprocess

import imageio_ffmpeg
from piper_tts import PiperVoice


ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "data"
AUDIO = ROOT / "docs" / "audio"
CACHE = ROOT / ".cache"
BATCH = 80


def load(name):
    return json.loads((DATA / (name + ".json")).read_bytes())


def main():
    AUDIO.mkdir(exist_ok=True)
    voice = PiperVoice.load(CACHE / "piper.onnx")
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    sources = []
    for word in load("words"):
        nominal = next((f for f in word["forms"] if f[0] == "declension" and f[3] == "nominative"), None)
        name = (nominal[4][0] or nominal[4][1]) if nominal and word["gender"] else word["el"]
        sources.append((word["id"], name))
    sources += [(item["id"], item["el"]) for item in load("phrases")]
    sources += [(item["id"], item["el"]) for item in load("practice") if item["skill"] == "listening"]
    sources.sort()
    coverage = {}
    for start in range(0, len(sources), BATCH):
        batch = sources[start:start + BATCH]
        slug = hashlib.sha256(json.dumps(batch, ensure_ascii=False).encode()).hexdigest()[:14]
        name = "el-" + slug + ".mp3"
        indexes = CACHE / ("audio-" + slug + ".json")
        if (AUDIO / name).exists() and indexes.exists():
            coverage.update(json.loads(indexes.read_bytes()))
            continue
        tracks = {}
        pcm = bytearray()
        rate = voice.config.sample_rate
        silence = bytes(round(rate * .14) * 2)
        for identifier, phrase in batch:
            samples = b"".join(chunk.audio_int16_bytes for chunk in voice.synthesize(phrase or "."))
            # Trim long synthetic tails, leaving breath room and a gap for adjacent clips.
            raw = array.array("h")
            raw.frombytes(samples)
            above = next((i for i in range(len(raw) - 1, -1, -1) if abs(raw[i]) > 120), len(raw) - 1)
            samples = samples[:2 * (above + round(rate * .12))]
            begin = len(pcm) / 2 / rate
            pcm.extend(samples)
            duration = len(samples) / 2 / rate
            tracks[identifier] = [name, round(begin, 4), round(duration, 4)]
            pcm.extend(silence)
        cmd = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-f", "s16le", "-ar",
               str(rate), "-ac", "1", "-i", "pipe:0", "-codec:a", "libmp3lame", "-b:a", "40k",
               str(AUDIO / name)]
        subprocess.run(cmd, input=pcm, check=True)
        indexes.write_text(json.dumps(tracks), encoding="utf-8")
        coverage.update(tracks)
        print(start + len(batch), "of", len(sources), flush=True)
    (DATA / "audio.json").write_text(json.dumps(coverage, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()
