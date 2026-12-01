#!/usr/bin/env python3
"""find_moments.py <vod_url> <out_dir> [model] [last_hours]
last_hours: transcribe only the last N hours (timestamps stay absolute).
Downloads the VOD at 160p, transcribes it with faster-whisper in 15-minute chunks
(memory-safe for 10 h VODs), writes transcript.txt (m:ss text), segs.jsonl and loud.txt.
Safe to re-run: skips steps whose output already exists."""
import sys, os, json, subprocess, wave
import numpy as np

CHUNK_S = 15 * 60
SR = 16000


def ts(x):
    x = int(x)
    return f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}" if x >= 3600 else f"{x // 60}:{x % 60:02d}"


def main():
    url, out = sys.argv[1], sys.argv[2]
    model_name = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] != "-" else "base.en"
    last_h = float(sys.argv[4]) if len(sys.argv) > 4 else 0
    os.makedirs(out, exist_ok=True)
    vid, wav = os.path.join(out, "vod160.mp4"), os.path.join(out, "audio.wav")
    if not os.path.exists(wav):
        if not os.path.exists(vid):  # Kick "160p", Twitch "160p"/"160p30"
            subprocess.run(["yt-dlp", "-q", "--no-progress", "-N", "8", "-f", "160p/160p30/worst",
                            "-o", vid, url], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vid, "-vn", "-ac", "1", "-ar", str(SR),
                        "-c:a", "pcm_s16le", wav], check=True)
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

    from faster_whisper import WhisperModel
    model = WhisperModel(model_name, device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 2)
    n_seg = 0
    with wave.open(wav) as w, open(os.path.join(out, "segs.jsonl"), "w") as fj, \
            open(os.path.join(out, "transcript.txt"), "w") as ft:
        off = 0
        if last_h and total > last_h * 3600 * SR:
            off = int(total - last_h * 3600 * SR)
            w.setpos(off)
            print(f"  only the last {last_h:g} h: from {ts(off / SR)}", flush=True)
        while off < total:
            buf = w.readframes(SR * CHUNK_S)
            if not buf:
                break
            audio = np.frombuffer(buf, np.int16).astype(np.float32) / 32768.0
            base = off / SR
            segs, _ = model.transcribe(audio, language="en", word_timestamps=False, vad_filter=True, beam_size=1)
            for s in segs:
                a, e = base + s.start, base + s.end
                fj.write(json.dumps({"s": round(a, 1), "e": round(e, 1), "t": s.text.strip()}) + "\n")
                ft.write(f"{ts(a)} {s.text.strip()}\n")
                n_seg += 1
            off += len(audio)
            print(f"  transcribed {ts(off / SR)} / {ts(total / SR)}", flush=True)
    os.remove(wav)
    print(f"find_moments: {n_seg} segments, {ts(total / SR)} of audio")


if __name__ == "__main__":
    main()
