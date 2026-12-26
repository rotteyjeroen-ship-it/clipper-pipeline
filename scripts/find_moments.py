#!/usr/bin/env python3
"""find_moments.py <vod_url> <out_dir> [model] [last_hours]
last_hours: transcribe only the last N hours (timestamps stay absolute, i.e. full-VOD times).
Downloads the VOD at 160p, transcribes it with faster-whisper in 15-minute chunks
(memory-safe for 10 h VODs), writes transcript.txt (m:ss text), segs.jsonl and loud.txt.
Safe to re-run: skips steps whose output already exists.
Model: small.en with beam search (7 Dec 2026; base.en/beam 1 garbled names and game talk). Env overrides:
  WHISPER_MODEL, WHISPER_BEAM, FM_BUDGET_S (seconds this run may take; if the first chunk shows the
  good model won't finish in time, the rest is done with base.en so the VOD is never lost),
  FM_HOTWORDS (extra names, comma separated, e.g. the streamer's name and friends)."""
import sys, os, json, subprocess, wave, time
import numpy as np

# spelled right more often when Whisper is told these words exist
VOCAB = ("GTA 6, GTA, Vice City, Leonida, Lucia, Jason, Rockstar, NPC, NPCs, cops, wanted level, heist, "
         "Twitch, Kick, chat, stream, streamer, subs, gifted, donation, W, L, bro, bruh, no way, Kai Cenat, "
         "xQc, Jynxzi, CaseOh, Boeshi, dasgasd3m, Dom, Speed, Adin Ross")

CHUNK_S = 15 * 60
SR = 16000


def ts(x):
    x = int(x)
    return f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}" if x >= 3600 else f"{x // 60}:{x % 60:02d}"


def load_whisper(name, **kw):
    """Own GitHub copy of the model first, Hugging Face as fallback (see whisper_model.py, 26 Dec 2026)."""
    try:
        try:
            import whisper_model
        except ImportError:  # this script was downloaded on its own
            import urllib.request
            url = "https://raw.githubusercontent.com/rotteyjeroen-ship-it/clipper-pipeline/main/scripts/whisper_model.py"
            src = urllib.request.urlopen(url, timeout=30).read()
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "whisper_model.py"), "wb") as f:
                f.write(src)
            import importlib
            importlib.invalidate_caches()
            import whisper_model
        return whisper_model.load(name, **kw)
    except Exception as e:
        print(f"  whisper_model.py not usable ({e}); using Hugging Face", flush=True)
        from faster_whisper import WhisperModel
        return WhisperModel(name, **kw)


def main():
    url, out = sys.argv[1], sys.argv[2]
    model_name = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else "small.en"
    last_h = float(sys.argv[4]) if len(sys.argv) > 4 else 0
    os.makedirs(out, exist_ok=True)
    vid, wav = os.path.join(out, "vod160.mp4"), os.path.join(out, "audio.wav")
    if os.path.isfile(url):  # a local video (campaign-provided footage fetched by fetch-source.yml)
        vid = url
    if not os.path.exists(wav):
        if not os.path.exists(vid):  # Kick "160p", Twitch "160p"/"160p30"
            subprocess.run(["yt-dlp", "-q", "--no-progress", "-N", "8", "-f", "160p/160p30/worst",
                            "-o", vid, url], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-vn", "-ac", "1", "-ar", str(SR),
                        "-c:a", "pcm_s16le", wav], check=True)
        if vid != url:
            os.remove(vid)  # keep disk small; the 160p video isn't needed after this

    with wave.open(wav) as w:
        total = w.getnframes()
        # loudness per second (tie-breaker only), read in chunks
        db = []
        while True:
            buf = w.readframes(SR * 600)
            if not buf:
                break
            pcm = np.frombuffer(buf, np.int16).astype(np.float32)
            n = len(pcm) // SR
            if n:
                db += list(20 * np.log10(np.sqrt((pcm[:n * SR].reshape(n, SR) ** 2).mean(1)) + 1))
    db = np.array(db)
    np.save(os.path.join(out, "loud.npy"), db.astype(np.float16))  # per-second dB for candidates.py
    k = np.convolve(db, np.ones(10) / 10, "same") if len(db) else db
    top = []
    for i in np.argsort(k)[::-1]:
        if all(abs(i - t) > 60 for t in top):
            top.append(int(i))
        if len(top) == 8:
            break
    open(os.path.join(out, "loud.txt"), "w").write("\n".join(ts(t) for t in sorted(top)) + "\n")

    lang = os.environ.get("WHISPER_LANG", "en")
    if lang != "en" and model_name.endswith(".en"):
        model_name = model_name[:-3]  # English-only models can't do German: use the multilingual one
    model_name = os.environ.get("WHISPER_MODEL") or model_name
    beam = int(os.environ.get("WHISPER_BEAM", "5"))
    budget = float(os.environ.get("FM_BUDGET_S", "0"))
    hot = VOCAB + (", " + os.environ["FM_HOTWORDS"] if os.environ.get("FM_HOTWORDS") else "")
    model = load_whisper(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 2)
    print(f"  whisper {model_name}, beam {beam}", flush=True)
    t_start = time.time()
    n_seg = 0
    with wave.open(wav) as w, open(os.path.join(out, "segs.jsonl"), "w") as fj, \
            open(os.path.join(out, "transcript.txt"), "w") as ft:
        off = 0
        if last_h and total > last_h * 3600 * SR:
            off = int(total - last_h * 3600 * SR)
            w.setpos(off)
            print(f"  only the last {last_h:g} h: from {ts(off / SR)}", flush=True)
        first_off = off
        while off < total:
            buf = w.readframes(SR * CHUNK_S)
            if not buf:
                break
            audio = np.frombuffer(buf, np.int16).astype(np.float32) / 32768.0
            base = off / SR
            segs, _ = model.transcribe(audio, language=lang, word_timestamps=False, vad_filter=True,
                                       beam_size=beam, hotwords=hot, condition_on_previous_text=False)
            for s in segs:
                a, e = base + s.start, base + s.end
                fj.write(json.dumps({"s": round(a, 1), "e": round(e, 1), "t": s.text.strip()}) + "\n")
                ft.write(f"{ts(a)} {s.text.strip()}\n")
                n_seg += 1
            off += len(audio)
            print(f"  transcribed {ts(off / SR)} / {ts(total / SR)}", flush=True)
            # speed guard: after the first chunk, fall back to the fast model if the rest won't fit the budget
            if budget and model_name not in ("base.en", "base") and off < total:
                spent = time.time() - t_start
                left_audio = (total - off) / SR
                rate = spent / max((off - first_off) / SR, 1)
                if spent + left_audio * rate > budget * 0.85:
                    print(f"  too slow for the budget ({rate:.2f} s per audio s): rest with base.en", flush=True)
                    model_name, beam = ("base.en" if lang == "en" else "base"), 1
                    model = load_whisper(model_name, device="cpu", compute_type="int8",
                                         cpu_threads=os.cpu_count() or 2)
    os.remove(wav)
    print(f"find_moments: {n_seg} segments, {ts(total / SR)} of audio, model {model_name}, "
          f"{int(time.time() - t_start)} s transcribing")


if __name__ == "__main__":
    main()
