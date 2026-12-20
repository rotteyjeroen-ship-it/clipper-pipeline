#!/usr/bin/env python3
"""story_cut.py <spec.json>  -  batch 14 (17 Dec 2026): the transformed Instagram format "story cut".

A themed multi-moment reel that is clearly our own edit, not a raw clip:
hook card (TTS) -> per moment: number card (TTS) + reframed, stacked panels with punch-in, own banner,
burned captions and an on-screen credit -> outro card (TTS). 1080x1920, 30 fps.

spec = {
  "name": "dsd_story_...", "out_dir": "...", "voice": "en-US-AndrewNeural" (edge-tts, free),
  "hook": {"text": "CARD TEXT", "say": "narration", "bg": <segment index for the background frame>},
  "outro": {"text": "CARD TEXT", "sub": "small line", "say": "narration"},
  "handle": "@dailystreamdosehq",
  "segments": [{
     "src": "file.mp4", "words": "file_words.json" (optional; [[start,end,word],...] in src seconds, else
     transcribed), "cuts": [[a,b],...] (src s), "punch": [[a,b],...] (src s, zoomed 1.15x),
     "panels": [{"crop": "w:h:x:y", "box": [w,h]}, ...] stacked top to bottom (fit inside box, centred),
     "number": "#4", "title": "BANNER TEXT", "say": "number-card narration", "credit": "@xqc · kick.com/xqc",
     "eq": "brightness=0.05:contrast=1.1" (optional)}, ...]
}
Writes <name>.mp4, <name>_cover.jpg and <name>_summary.json.

LONG FORMAT (20 Dec 2026, Jeroen: weekly long-form video on YouTube instead of a 2nd daily Short):
spec "format": "long" renders 1920x1080 (horizontal YouTube video, 8-12 min). Differences:
  - "panels" may be left out: the moment then fills the frame (full source picture, small border on the blurred bg)
  - "thumb": {"seg": <segment index>, "t": <src s>, "text": "2-4 WORDS"} -> <name>_thumb.jpg (1280x720, for YouTube)
  - optional "intro_say" per segment is not needed: the number card narration ("say") carries the story/commentary;
    write real commentary there (context, why it matters, a joke), that is what makes the video our own work
  - summary gets "chapters" (YouTube chapter lines, paste into the description; first one at 0:00)"""
import sys, os, json, subprocess, tempfile, shutil, asyncio
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_clip as rc
from PIL import Image, ImageDraw, ImageFilter

W, H, FPS = 1080, 1920, 30
TOP, BOTTOM = 250, 1710          # panel area
LONG = False


def set_format(fmt):
    """'long' = 1920x1080 horizontal video (weekly long-form); default = 1080x1920 story cut."""
    global W, H, TOP, BOTTOM, LONG
    if fmt == "long":
        W, H, TOP, BOTTOM, LONG = 1920, 1080, 180, 960, True


def default_panels(seg):
    st = [x for x in rc.probe(seg["src"])["streams"] if x.get("codec_type") == "video"][0]
    return [{"crop": f"{st['width']}:{st['height']}:0:0", "box": [W - 200, BOTTOM - TOP]}]


def stamp(t):
    t = int(t); return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def thumbnail(spec, work, out_path):
    """1280x720 YouTube thumbnail: the moment's frame, darkened left side, big yellow text box."""
    th = spec["thumb"]; seg = spec["segments"][th.get("seg", 0)]
    img = frame(seg["src"], th.get("t", seg["cuts"][0][0] + 1), os.path.join(work, "thumb_src.jpg"))
    s = max(1280 / img.width, 720 / img.height)
    img = img.resize((int(img.width * s), int(img.height * s)))
    img = img.crop(((img.width - 1280) // 2, (img.height - 720) // 2, (img.width - 1280) // 2 + 1280,
                    (img.height - 720) // 2 + 720)).convert("RGBA")
    shade = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(shade)
    for x in range(700):
        d.line([(x, 0), (x, 720)], fill=(0, 0, 0, int(170 * (1 - x / 700))))
    img.alpha_composite(shade)
    tp = os.path.join(work, "thumb_txt.png")
    rc.box_png(th["text"], tp, box_w=640, size=104, max_lines=3)
    t = Image.open(tp).convert("RGBA")
    img.alpha_composite(t, (40, (720 - t.height) // 2))
    img.convert("RGB").save(out_path, quality=92)
ENC = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-r", str(FPS),
       "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"]


PIPER_URL = "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/ryan/high/"


def tts(text, voice, path):
    """Free TTS. voice "piper:<model>" (default, offline, works behind proxies) or an edge-tts voice name
    (needs a direct WebSocket to Microsoft; fails behind the cloud workspace proxy)."""
    if voice.startswith("kokoro"):  # kokoro:<voice>[:speed]  (Apache 2.0, natural; model files ~350 MB)
        import soundfile as sf
        from kokoro_onnx import Kokoro
        parts = voice.split(":")
        name, speed = (parts[1] if len(parts) > 1 else "am_michael"), float(parts[2]) if len(parts) > 2 else 1.1
        kdir = os.environ.get("KOKORO_DIR", os.path.join(tempfile.gettempdir(), "kokoro"))
        os.makedirs(kdir, exist_ok=True)
        base = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
        for f in ("kokoro-v1.0.onnx", "voices-v1.0.bin"):
            if not os.path.exists(os.path.join(kdir, f)):
                subprocess.run(["curl", "-sSLf", "-o", os.path.join(kdir, f), base + f], check=True)
        k = Kokoro(os.path.join(kdir, "kokoro-v1.0.onnx"), os.path.join(kdir, "voices-v1.0.bin"))
        a, sr = k.create(text, voice=name, speed=speed, lang="en-gb" if name[0] == "b" else "en-us")
        wav = path.rsplit(".", 1)[0] + ".wav"
        sf.write(wav, a, sr)
        rc.sh("ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", path)
        return rc.dur(path)
    if voice.startswith("piper"):
        model = voice.split(":", 1)[1] if ":" in voice else "en_US-ryan-high"
        mdir = os.environ.get("PIPER_DIR", os.path.join(tempfile.gettempdir(), "piper"))
        os.makedirs(mdir, exist_ok=True)
        mp = os.path.join(mdir, f"{model}.onnx")
        for f in (mp, mp + ".json"):
            if not os.path.exists(f):
                subprocess.run(["curl", "-sSLf", "-o", f, PIPER_URL + os.path.basename(f)], check=True)
        wav = path.rsplit(".", 1)[0] + ".wav"
        subprocess.run([sys.executable, "-m", "piper", "-m", mp, "--length-scale", "0.92", "-f", wav],
                       input=text, text=True, check=True, capture_output=True)
        rc.sh("ffmpeg", "-v", "error", "-y", "-i", wav, "-af", "loudnorm=I=-14:TP=-1.5", "-ar", "48000", path)
        return rc.dur(path)
    import edge_tts
    asyncio.run(edge_tts.Communicate(text, voice, rate="+8%").save(path))
    return rc.dur(path)


def frame(src, t, path):
    rc.sh("ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", path)
    return Image.open(path).convert("RGB")


def blurred_bg(img):
    """Fill 1080x1920 from a 16:9 frame, blurred and darkened."""
    s = H / img.height
    im = img.resize((int(img.width * s), H)).crop(((int(img.width * s) - W) // 2, 0, (int(img.width * s) - W) // 2 + W, H))
    im = im.filter(ImageFilter.GaussianBlur(40))
    return Image.blend(im, Image.new("RGB", im.size, (0, 0, 0)), 0.45)


def paste_png(base, png, x, y):
    im = Image.open(png).convert("RGBA")
    base.alpha_composite(im, (int(x - im.width / 2), int(y)))
    return im.height


def card(work, i, bg, lines, out_png):
    """lines = [(text, size, kind)] kind 'box' (yellow box) or 'plain' (white with shadow), stacked mid-frame."""
    base = bg.convert("RGBA")
    pngs = []
    for j, (text, size, kind) in enumerate(lines):
        p = os.path.join(work, f"c{i}_{j}.png")
        if kind == "box":
            rc.box_png(text, p, box_w=980, size=size, max_lines=4)
        else:
            rc.credit_png(text, p, size=size)
        pngs.append(p)
    hs = [Image.open(p).height for p in pngs]
    y = (H - sum(hs) - 40 * (len(hs) - 1)) // 2
    for p, h in zip(pngs, hs):
        paste_png(base, p, W / 2, y)
        y += h + 40
    base.convert("RGB").save(out_png, quality=95)


def card_clip(png, audio, d, out):
    """Still card with a slow 1.00 -> 1.06 zoom and the narration."""
    n = int(d * FPS) + 1
    vf = (f"scale={W*2}:{H*2},zoompan=z='1+0.06*on/{n}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2'"
          f":d={n}:s={W}x{H}:fps={FPS},format=yuv420p")
    rc.sh("ffmpeg", "-v", "error", "-y", "-loop", "1", "-i", png, "-i", audio, "-filter_complex",
          f"[0:v]{vf}[v];[1:a]apad,atrim=0:{d:.3f},aformat=channel_layouts=stereo[a]",
          "-map", "[v]", "-map", "[a]", "-t", f"{d:.3f}", *ENC, out)


def seg_words(seg, total_cuts):
    if seg.get("words") and os.path.exists(seg["words"]):
        src_words = json.load(open(seg["words"]))
    else:
        src_words = rc.transcribe_words(seg["src"])
    out, off = [], 0.0
    for a, b in seg["cuts"]:
        for s, e, w in src_words:
            if s >= a - 0.05 and e <= b + 0.15:
                out.append((off + max(s - a, 0), off + min(e, b) - a, w))
        off += b - a
    return out


def seg_clip(seg, i, work, out):
    """Render one moment: blurred bg + stacked panels (+ punch-in), banner, credit, captions."""
    src = seg["src"]
    if not seg.get("panels"):
        seg["panels"] = default_panels(seg)
    pieces = []
    for k, (a, b) in enumerate(seg["cuts"]):
        # split each cut at punch boundaries
        marks = sorted({a, b, *[x for p in seg.get("punch", []) for x in p if a < x < b]})
        for s, e in zip(marks, marks[1:]):
            z = any(p[0] <= s and e <= p[1] for p in seg.get("punch", []))
            pieces.append((s, e, 1.15 if z else 1.0))
    # overlay PNG: banner + credit
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    nb = os.path.join(work, f"s{i}_num.png"); rc.box_png(seg["number"], nb, size=72, max_lines=1)
    tb = os.path.join(work, f"s{i}_title.png"); rc.box_png(seg["title"], tb, box_w=1000, size=50, max_lines=2)
    nim, tim = Image.open(nb), Image.open(tb)
    # number box white-on-black to set it apart from the yellow title
    nim = Image.eval(nim.convert("RGBA"), lambda v: v)
    ov.alpha_composite(nim, ((W - nim.width - tim.width - 20) // 2 if nim.width + tim.width + 20 <= W else 40, 70))
    if nim.width + tim.width + 20 <= W:
        ov.alpha_composite(tim, ((W - nim.width - tim.width - 20) // 2 + nim.width + 20, 70 + (nim.height - tim.height) // 2))
    else:
        ov.alpha_composite(tim, ((W - tim.width) // 2, 70 + nim.height + 10))
    cp = os.path.join(work, f"s{i}_credit.png"); rc.credit_png(seg["credit"], cp, size=38)
    cim = Image.open(cp)
    ov.alpha_composite(cim, ((W - cim.width) // 2, BOTTOM + 40))
    ovp = os.path.join(work, f"s{i}_ov.png"); ov.save(ovp)

    parts = []
    for k, (s, e, z) in enumerate(pieces):
        fc, y = [], TOP
        fc.append(f"[0:v]scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},boxblur=30:2,"
                  f"eq=brightness=-0.12[bg]")
        last = "bg"
        heights = [p["box"][1] for p in seg["panels"]]
        y = TOP + max(0, (BOTTOM - TOP - sum(heights)) // 2)
        for j, p in enumerate(seg["panels"]):
            cw, ch, cx, cy = (int(v) for v in p["crop"].split(":"))
            if z > 1:  # punch-in: tighter crop around the centre
                ncw, nch = int(cw / z), int(ch / z)
                cx, cy, cw, ch = cx + (cw - ncw) // 2, cy + (ch - nch) // 2, ncw, nch
            bw, bh = p["box"]
            eq = f",eq={seg['eq']}" if seg.get("eq") else ""
            fc.append(f"[0:v]crop={cw}:{ch}:{cx}:{cy},scale={bw}:{bh}:force_original_aspect_ratio=decrease{eq}[p{j}]")
            fc.append(f"[{last}][p{j}]overlay=x=(W-w)/2:y={y}+({bh}-h)/2[o{j}]")
            last, y = f"o{j}", y + bh
        fc.append(f"[{last}][1:v]overlay=0:0,fps={FPS},format=yuv420p[v]")
        fc.append("[0:a]aformat=channel_layouts=stereo,aresample=48000[a]")
        pp = os.path.join(work, f"s{i}_{k}.mp4")
        rc.sh("ffmpeg", "-v", "error", "-y", "-ss", f"{s:.3f}", "-t", f"{e - s:.3f}", "-i", src, "-i", ovp,
              "-filter_complex", ";".join(fc), "-map", "[v]", "-map", "[a]", *ENC, pp)
        parts.append(pp)
    lst = os.path.join(work, f"s{i}.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    raw = os.path.join(work, f"s{i}_raw.mp4")
    rc.sh("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", raw)
    total = rc.dur(raw)
    words = seg_words(seg, total)
    if any(rc.SLURS.search(w) for _, _, w in words):
        sys.exit(f"story_cut: segment {i} has a slur in its cut; change the cuts")
    ass = os.path.join(work, f"s{i}.ass")
    rc.CAP_Y = BOTTOM - 120
    rc.write_ass(words, ass, total)
    if LONG:
        a_txt = open(ass).read().replace("PlayResX: 1080\nPlayResY: 1920", f"PlayResX: {W}\nPlayResY: {H}")
        a_txt = a_txt.replace("\\pos(540,", f"\\pos({W // 2},").replace("Archivo Black,74,", "Archivo Black,58,")
        open(ass, "w").write(a_txt)
    fontdir = os.path.dirname(rc.font_file(rc.FONT_PATHS, rc.FONT_URL, "ArchivoBlack.ttf"))
    rc.sh("ffmpeg", "-v", "error", "-y", "-i", raw, "-vf", f"ass={ass}:fontsdir={fontdir}",
          "-af", "loudnorm=I=-15:TP=-1.5:LRA=11", *ENC, out)
    return total, words


def main():
    spec = json.load(open(sys.argv[1]))
    set_format(spec.get("format"))
    name, out_dir = spec["name"], spec.get("out_dir", "/mnt/user-data/outputs")
    voice = spec.get("voice", "kokoro:af_heart:1.1")
    os.makedirs(out_dir, exist_ok=True)
    work = tempfile.mkdtemp(prefix=f"story_{name}_")
    try:
        clips, summary = [], {"name": name, "parts": [], "chapters": []}
        t_at = 0.0
        segs = spec["segments"]
        # hook card
        hs = segs[spec["hook"].get("bg", -1)]
        bg = blurred_bg(frame(hs["src"], hs["cuts"][-1][0] + 1, os.path.join(work, "hook.jpg")))
        card(work, "h", bg, [(spec["hook"]["text"], 84, "box"), (spec.get("handle", ""), 40, "plain")],
             os.path.join(work, "hook.png"))
        a = os.path.join(work, "hook.mp3"); d = tts(spec["hook"]["say"], voice, a) + 0.25
        clips.append(os.path.join(work, "hook.mp4")); card_clip(os.path.join(work, "hook.png"), a, d, clips[-1])
        summary["parts"].append({"card": "hook", "s": round(d, 2), "say": spec["hook"]["say"]})
        summary["chapters"].append(f"0:00 {spec['hook'].get('chapter', 'Intro')}")
        t_at += d
        for i, seg in enumerate(segs):
            bg = blurred_bg(frame(seg["src"], seg["cuts"][0][0] + 0.5, os.path.join(work, f"n{i}.jpg")))
            card(work, f"n{i}", bg, [(seg["number"], 200, "box"), (seg["title"], 64, "box")],
                 os.path.join(work, f"n{i}.png"))
            a = os.path.join(work, f"n{i}.mp3"); d = tts(seg["say"], voice, a) + 0.2
            clips.append(os.path.join(work, f"n{i}.mp4")); card_clip(os.path.join(work, f"n{i}.png"), a, d, clips[-1])
            summary["chapters"].append(f"{stamp(t_at)} {seg['number']} {seg['title']}")
            t_at += d
            out = os.path.join(work, f"seg{i}.mp4")
            total, words = seg_clip(seg, i, work, out)
            clips.append(out)
            t_at += total
            summary["parts"].append({"card": seg["number"], "s": round(d, 2), "say": seg["say"]})
            summary["parts"].append({"segment": seg["title"], "src": os.path.basename(seg["src"]),
                                     "cuts": seg["cuts"], "s": round(total, 2), "credit": seg["credit"]})
        # outro
        ls = segs[-1]
        bg = blurred_bg(frame(ls["src"], ls["cuts"][-1][1] - 0.5, os.path.join(work, "outro.jpg")))
        card(work, "o", bg, [(spec["outro"]["text"], 80, "box"), (spec["outro"].get("sub", ""), 42, "plain")],
             os.path.join(work, "outro.png"))
        a = os.path.join(work, "outro.mp3"); d = tts(spec["outro"]["say"], voice, a) + 0.5
        clips.append(os.path.join(work, "outro.mp4")); card_clip(os.path.join(work, "outro.png"), a, d, clips[-1])
        summary["parts"].append({"card": "outro", "s": round(d, 2), "say": spec["outro"]["say"]})
        lst = os.path.join(work, "all.txt")
        open(lst, "w").write("".join(f"file '{c}'\n" for c in clips))
        final = os.path.join(out_dir, f"{name}.mp4")
        rc.sh("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, *ENC,
              "-movflags", "+faststart", final)
        shutil.copy(os.path.join(work, "hook.png"), os.path.join(out_dir, f"{name}_cover.png"))
        Image.open(os.path.join(out_dir, f"{name}_cover.png")).convert("RGB").save(os.path.join(out_dir, f"{name}_cover.jpg"), quality=92)
        os.remove(os.path.join(out_dir, f"{name}_cover.png"))
        if spec.get("thumb"):
            thumbnail(spec, work, os.path.join(out_dir, f"{name}_thumb.jpg"))
        summary["total_s"] = round(rc.dur(final), 2)
        summary["mib"] = round(os.path.getsize(final) / 2**20, 1)
        json.dump(summary, open(os.path.join(out_dir, f"{name}_summary.json"), "w"), indent=1)
        print(json.dumps(summary, indent=1))
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
