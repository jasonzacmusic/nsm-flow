"""Usage: python scripts/check-release-speech.py BIN [lesson.wav] on a clean runner.

Runs the installed desktop binary without a microphone or a clipboard.
The public English recording gates engine health. Inspect lesson output separately.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

MODELS = {
    "small": ("4afdc7942ecf1997f359deae48a63506b062eac4",
              "9b9c8811bbcc82a7766f0fb0925614bdacb0923b2cc630daeac17108b655b860"),
    "large-v3-turbo": ("18ada752005f5fddef499256f9a458d0b37a203a",
                       "257aa7ec9121c22c167d5e2c49e3e76b4ba0e6e27ebc13074eba0a80f8190220"),
}


def fetch(url, path, sha):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["curl", "--fail", "-sSL", "--retry", "2", "--connect-timeout", "15", "--max-time", "180",
                    url, "-o", str(path)], check=True)
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1048576), b""):
            digest.update(chunk)
    if digest.hexdigest() != sha:
        raise ValueError(f"Wrong checksum for {path.name}")


def run(directory, model):
    revision, sha = MODELS[model]
    repo = f"handy-computer/whisper-{model}-gguf"
    filename = f"whisper-{model}-Q8_0.gguf"
    cache = directory / "hub" / ("models--" + repo.replace("/", "--"))
    fetch(f"https://huggingface.co/{repo}/resolve/{revision}/{filename}",
          cache / "snapshots" / revision / filename, sha)
    (cache / "refs").mkdir()
    (cache / "refs/main").write_text(revision, encoding="ascii")
    sample = directory / "jfk.wav"
    fetch("https://raw.githubusercontent.com/ggml-org/whisper.cpp/master/samples/jfk.wav",
          sample, "59dfb9a4acb36fe2a2affc14bacbee2920ff435cb13cc314a08c13f66ba7860e")
    for wav in [sample, *map(Path, sys.argv[2:])]:
        raw = subprocess.check_output(
            [sys.argv[1], "--transcribe-file", str(wav), "--model", f"{repo}/{filename}",
             "--repeat", "2", "--json"],
            env={**os.environ, "HF_HOME": str(directory)}, timeout=180)
        result = json.loads(raw)
        print(wav.name, result, flush=True)
        if wav.name == "lesson.wav":
            chord_text = re.sub(r"[^a-z0-9]", "", result["text"].lower())
            if "cm7" in chord_text or "cminor" in chord_text:
                print("::warning::Lesson ended in C minor. Expected C major seven.")
            elif not any(key in chord_text for key in ("cmaj7", "cmajor7", "cmajorseven")):
                print("::warning::Could not confirm C major seven. Review the lesson.")
        words = re.findall(r"[a-z]+", result["text"].lower())
        if not words or (wav == sample and not {"ask", "country", "you"} <= set(words)):
            raise ValueError(f"Unexpected transcript for {wav.name}")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(tmp), os.environ.get("FLOW_TEST_MODEL", "small"))
