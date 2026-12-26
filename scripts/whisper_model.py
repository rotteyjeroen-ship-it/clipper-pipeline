#!/usr/bin/env python3
"""load(name, **kw): a faster-whisper model without depending on Hugging Face.
Why (26 Dec 2026): the cloud workspaces share an IP address, and Hugging Face warned that it may throttle or block
anonymous downloads from it. Order: 1. already in the Hugging Face cache  2. our own copy in this repo's release
"whisper-models" (made by .github/workflows/model-mirror.yml)  3. Hugging Face, as before.
Test: python3 whisper_model.py small.en   (prints where the model came from)"""
import hashlib, os, shutil, sys, tarfile, tempfile, urllib.request

BASE = os.environ.get("WHISPER_MIRROR",
                      "https://github.com/rotteyjeroen-ship-it/clipper-pipeline/releases/download/whisper-models/")
MIRRORED = ("small.en", "small", "base.en", "base")
CACHE = os.path.expanduser("~/.cache/clipper-whisper")


def from_mirror(name):
    """Folder with our copy of the model; downloaded and checked once, then reused."""
    dst = os.path.join(CACHE, name)
    if os.path.exists(os.path.join(dst, "model.bin")):
        return dst
    os.makedirs(CACHE, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=CACHE)
    try:
        fn = f"whisper-{name}.tar"
        with urllib.request.urlopen(BASE + fn + ".sha256", timeout=60) as r:
            want = r.read().decode().split()[0]
        h, tar = hashlib.sha256(), os.path.join(tmp, fn)
        with urllib.request.urlopen(BASE + fn, timeout=60) as r, open(tar, "wb") as f:
            while chunk := r.read(1 << 20):
                h.update(chunk)
                f.write(chunk)
        if h.hexdigest() != want:
            raise IOError(f"{fn}: checksum mismatch")
        new = os.path.join(tmp, "model")
        with tarfile.open(tar) as t:
            t.extractall(new, filter="data")
        try:
            os.rename(new, dst)
        except OSError:  # another process finished first
            if not os.path.exists(os.path.join(dst, "model.bin")):
                raise
        return dst
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def load(name, **kw):
    from faster_whisper import WhisperModel
    try:
        m = WhisperModel(name, local_files_only=True, **kw)
        print(f"  whisper model {name}: local cache", flush=True)
        return m
    except Exception:
        pass
    if name in MIRRORED:
        try:
            m = WhisperModel(from_mirror(name), **kw)
            print(f"  whisper model {name}: own GitHub copy", flush=True)
            return m
        except Exception as e:
            print(f"  own GitHub copy of {name} failed ({e}); using Hugging Face", flush=True)
    return WhisperModel(name, **kw)


if __name__ == "__main__":
    load(sys.argv[1] if len(sys.argv) > 1 else "small.en", device="cpu", compute_type="int8")
