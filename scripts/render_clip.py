#!/usr/bin/env python3
"""render_clip.py <spec.json> [--preview-only]
spec = {"name", "src" (full-res mp4 of the range), "cuts": [[a,b],...] (src seconds), "cam"/"game" (crop w:h:x:y),
"hook_q", "hook_s", "punch": [t0,t1] (output s, optional), "overlay": path|null, "credit_text": str|null,
"end_card": str|null, "cover_s" (optional), "target_mib": 8.5 or "crf": 20, "out_dir",
"captions": optional [[start_s, end_s, "TEXT"], ...] on the finished clip, replacing the English word captions
(language test: run --preview-only first, read <name>_words.json, translate per 2-4 words, add them here),
"caption_lang": optional label, e.g. "nl",
"layout": optional "irl" for camera/IRL footage without a facecam (7 Dec 2026): no cam/game crops; the whole
frame (zoom "irl_zoom", default 1.25, centred, shift with "irl_x" = -1..1) sits in the middle over a blurred
copy of itself, captions go below it}
Always writes <name>_words.json (word timings of the finished cut) and <name>_summary.json."""
import sys, os, json, subprocess, re, shutil, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFont, features

W, H, FPS = 1080, 1920, 30
CAM_H, GAME_H = 760, 1160
FONT_PATHS = ["/usr/share/fonts/truetype/google-fonts/ofl/archivoblack/ArchivoBlack-Regular.ttf"]
EMOJI_PATHS = ["/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf"]
FONT_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/archivoblack/ArchivoBlack-Regular.ttf"
EMOJI_URL = "https://raw.githubusercontent.com/googlefonts/noto-emoji/main/fonts/NotoColorEmoji.ttf"
STAR = {"fuck": "F***", "fucking": "F***ING", "fucked": "F***ED", "shit": "SH*T", "shitty": "SH*TTY",
        "bitch": "B*TCH", "ass": "A**", "damn": "DAMN"}
SLURS = re.compile(r"\bn+i+g+(a|er|ga|gas|ers)?\b|\bf+a+g+\b|\bretard", re.I)
YELLOW, BLACK = (255, 214, 0, 255), (0, 0, 0, 255)
CAP_Y = 775  # caption centre; layout "irl" moves it below the picture
IRL_Y, IRL_H = 420, 760  # layout "irl": picture top and height


def sh(*a, **k):
    r = subprocess.run(a, capture_output=True, text=True, **k)
    if r.returncode:
        tail = "\n".join((r.stderr or "").strip().splitlines()[-8:])
        sys.exit(f"render_clip: {os.path.basename(a[0])} failed (exit {r.returncode}):\n{tail}")
    return r


def font_file(paths, url, name):
    for p in paths:
        if os.path.exists(p):
            return p
    p = os.path.join(tempfile.gettempdir(), name)
    if not os.path.exists(p):
        subprocess.run(["curl", "-sSLf", "-o", p, url], check=True)
    return p


def dur(path):
    return float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path).stdout)


EMO = re.compile("[\u200d\ufe0f\U0001F000-\U0001FAFF☀-➿⬀-⯿\U000E0020-\U000E007F]+")
RAQM = features.check("raqm")


def clusters(run):
    """Split an emoji run into what shows as one emoji: ZWJ sequences, skin tones, flag pairs."""
    out = []
    for ch in run:
        o = ord(ch)
        join = out and (ch in "\u200d\ufe0f" or out[-1].endswith("\u200d") or 0x1F3FB <= o <= 0x1F3FF
                        or 0xE0020 <= o <= 0xE007F
                        or (0x1F1E6 <= o <= 0x1F1FF and len(out[-1]) == 1 and 0x1F1E6 <= ord(out[-1]) <= 0x1F1FF))
        if join:
            out[-1] += ch
        else:
            out.append(ch)
    return [c for c in out if c.strip("\ufe0f")]


def runs(text):
    out, i = [], 0
    for m in EMO.finditer(text):
        if m.start() > i:
            out.append(("t", text[i:m.start()]))
        out.append(("e", m.group()))
        i = m.end()
    if i < len(text):
        out.append(("t", text[i:]))
    return out


class Painter:
    def __init__(self, size):
        self.size = size
        self.font = ImageFont.truetype(font_file(FONT_PATHS, FONT_URL, "ArchivoBlack.ttf"), size)
        efile = font_file(EMOJI_PATHS, EMOJI_URL, "NotoColorEmoji.ttf")
        self.efont = ImageFont.truetype(efile, 109, layout_engine=ImageFont.Layout.RAQM if RAQM else ImageFont.Layout.BASIC)

    def emoji_img(self, e):
        if not RAQM:  # basic layout can't join sequences: draw the base emoji only
            e = e[0]
        else:
            e = e.replace("\ufe0f", "") if len(e) == 2 and e.endswith("\ufe0f") else e
        im = Image.new("RGBA", (220, 160), (0, 0, 0, 0))
        ImageDraw.Draw(im).text((10, 10), e, font=self.efont, embedded_color=True)
        bb = im.getbbox() or (0, 0, 1, 1)
        im = im.crop(bb)
        s = self.size * 1.05 / max(im.height, 1)
        return im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)

    def width(self, text):
        w = 0
        for k, t in runs(text):
            if k == "t":
                w += self.font.getlength(t)
            else:
                w += sum(self.emoji_img(c).width + 4 for c in clusters(t))
        return int(w)

    def wrap(self, text, maxw):
        lines, cur = [], ""
        for word in text.split():
            test = (cur + " " + word).strip()
            if self.width(test) <= maxw or not cur:
                cur = test
            else:
                lines.append(cur); cur = word
        return lines + ([cur] if cur else [])

    def line(self, img, x, y, text, fill):
        d = ImageDraw.Draw(img)
        for k, t in runs(text):
            if k == "t":
                d.text((x, y), t, font=self.font, fill=fill)
                x += self.font.getlength(t)
            else:
                for c in clusters(t):
                    e = self.emoji_img(c)
                    img.alpha_composite(e, (int(x), int(y + self.size * 0.05)))
                    x += e.width + 4


def box_png(text, path, box_w=960, size=58, max_lines=3, pad=26):
    while True:
        p = Painter(size)
        lines = p.wrap(text.upper(), box_w - 2 * pad)
        if len(lines) <= max_lines or size <= 38:
            break
        size -= 4
    lh = int(size * 1.22)
    w = min(box_w, max(p.width(l) for l in lines) + 2 * pad)
    h = lh * len(lines) + 2 * pad - int(size * 0.2)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle((0, 0, w - 1, h - 1), radius=18, fill=YELLOW)
    for i, l in enumerate(lines):
        p.line(img, (w - p.width(l)) // 2, pad + i * lh - int(size * 0.12), l, BLACK)
    img.save(path)
    return img.size, len(lines)


def credit_png(text, path, size=40):
    p = Painter(size)
    w, h = p.width(text) + 24, int(size * 1.5)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 150))
    p.line(img, 12, int(size * 0.12), text, (255, 255, 255, 255))
    img.save(path)
    return img.size


def probe(path):
    r = sh("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
           "-of", "json", path)
    return json.loads(r.stdout)


def preflight(spec):
    """Check the spec before any rendering, so a mistake costs seconds instead of a render."""
    err = []
    need = ("name", "src", "cuts", "hook_q", "hook_s") if spec.get("layout") == "irl" else \
        ("name", "src", "cuts", "cam", "game", "hook_q", "hook_s")
    for k in need:
        if not spec.get(k):
            err.append(f"missing '{k}'")
    if err:
        sys.exit("render_clip: spec error: " + "; ".join(err))
    if not os.path.exists(spec["src"]):
        sys.exit(f"render_clip: src not found: {spec['src']}")
    info = probe(spec["src"])
    streams = info.get("streams", [])
    v = next((x for x in streams if x.get("codec_type") == "video"), None)
    if not v:
        err.append("src has no video stream")
    if not any(x.get("codec_type") == "audio" for x in streams):
        err.append("src has no audio stream (re-download the range with audio)")
    sdur = float(info.get("format", {}).get("duration", 0) or 0)
    for i, c in enumerate(spec["cuts"]):
        if len(c) != 2 or not (0 <= c[0] < c[1]):
            err.append(f"cut {i} {c} is not [start < end]")
        elif sdur and c[1] > sdur + 0.05:
            err.append(f"cut {i} ends at {c[1]} s but src is {sdur:.1f} s")
    if v and spec.get("layout") != "irl":
        for k in ("cam", "game"):
            try:
                w, h, x, y = (int(float(n)) for n in str(spec[k]).split(":"))
            except ValueError:
                err.append(f"{k} crop '{spec[k]}' is not w:h:x:y"); continue
            if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > v["width"] or y + h > v["height"]:
                err.append(f"{k} crop {spec[k]} falls outside the {v['width']}x{v['height']} source")
    if spec.get("overlay") and not os.path.exists(spec["overlay"]):
        err.append(f"overlay not found: {spec['overlay']}")
    p = spec.get("punch")
    if p and (len(p) != 2 or not (0 <= p[0] < p[1])):
        err.append(f"punch {p} is not [start < end]")
    if err:
        sys.exit("render_clip: spec error: " + "; ".join(err))


def check_timings(spec, total):
    """Punch-in and cover must fall inside the finished cut."""
    err = []
    p = spec.get("punch")
    if p and p[1] > total:
        err.append(f"punch {p} ends after the clip ({total:.1f} s)")
    c = spec.get("cover_s")
    if c is not None and not (0 <= c < total):
        err.append(f"cover_s {c} is outside the clip (0-{total:.1f} s)")
    if err:
        sys.exit("render_clip: spec error: " + "; ".join(err))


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


def transcribe_words(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    audio = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    m = load_whisper("small.en", device="cpu", compute_type="int8", cpu_threads=os.cpu_count() or 2)
    segs, _ = m.transcribe(audio, language="en", vad_filter=True, beam_size=1, word_timestamps=True)
    words = []
    for s in segs:
        if s.words:
            words += [(w.start, w.end, w.word.strip()) for w in s.words if w.word.strip()]
        else:
            ws = s.text.split()
            step = (s.end - s.start) / max(len(ws), 1)
            words += [(s.start + i * step, s.start + (i + 1) * step, w) for i, w in enumerate(ws)]
    return words


def clean_word(w):
    core = re.sub(r"[^\w']", "", w).lower()
    return STAR.get(core, re.sub(r"[^\w'?!]", "", w).upper())


def ass_time(t):
    t = max(t, 0); return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"


def write_ass(words, path, total):
    head = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\n"
            "Format: Name, Fontname, Fontsize, PrimaryColour, OutlineColour, BackColour, Bold, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV\n"
            "Style: C,Archivo Black,74,&H00FFFFFF,&H00000000,&H00000000,0,1,6,0,5,60,60,0\n\n"
            "[Events]\nFormat: Layer, Start, End, Style, Text\n")
    ev = []
    for i in range(0, len(words), 3):
        g = words[i:i + 3]
        a = g[0][0]
        nxt = words[i + 3][0] if i + 3 < len(words) else total
        b = min(nxt, g[-1][1] + 0.6, total)  # don't hold a caption through a gap with no speech
        txt = " ".join(clean_word(w) for _, _, w in g).strip()
        if txt:
            ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(max(b, a + 0.3))},C,{{\\pos(540,{CAP_Y})}}{txt}")
    open(path, "w").write(head + "\n".join(ev) + "\n")
    return len(ev)


def write_ass_groups(groups, path, total):
    """Captions given in the spec (e.g. translated): [[start_s, end_s, "TEXT"], ...] on the finished clip."""
    head = open(path).read().split("[Events]")[0] if os.path.exists(path) else None
    ev = []
    for a, b, txt in groups:
        a, b = max(float(a), 0), min(float(b), total)
        txt = " ".join(clean_word(w) for w in str(txt).split())
        if txt and b > a:
            ev.append(f"Dialogue: 0,{ass_time(a)},{ass_time(b)},C,{{\\pos(540,{CAP_Y})}}{txt}")
    open(path, "w").write(head + "[Events]\nFormat: Layer, Start, End, Style, Text\n" + "\n".join(ev) + "\n")
    return len(ev)


def main():
    spec = json.load(open(sys.argv[1]))
    preview_only = "--preview-only" in sys.argv
    out_dir = spec.get("out_dir", "/mnt/user-data/outputs"); os.makedirs(out_dir, exist_ok=True)
    preflight(spec)
    name = spec["name"]
    work = tempfile.mkdtemp(prefix=f"rc_{name}_")
    try:
        render(spec, name, work, out_dir, preview_only)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def render(spec, name, work, out_dir, preview_only):
    global CAP_Y
    src = spec["src"]
    if spec.get("layout") == "irl":
        CAP_Y = IRL_Y + IRL_H + 130

    parts = []
    for i, (a, b) in enumerate(spec["cuts"]):
        p = os.path.join(work, f"p{i}.mp4")
        sh("ffmpeg", "-v", "error", "-y", "-ss", str(a), "-to", str(b), "-i", src, "-vf", f"fps={FPS}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", p)
        parts.append(p)
    lst = os.path.join(work, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
    joined = os.path.join(work, "joined.mp4")
    sh("ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", joined)
    total = dur(joined)
    check_timings(spec, total)

    words = transcribe_words(joined)
    flagged = sorted({w for _, _, w in words if SLURS.search(w)})
    ass = os.path.join(work, "caps.ass")
    n_caps = write_ass(words, ass, total)
    # word timings of the finished cut: the base for translated captions (language test)
    json.dump([[round(a, 2), round(b, 2), w] for a, b, w in words],
              open(os.path.join(out_dir, f"{name}_words.json"), "w"), ensure_ascii=False)
    if spec.get("captions"):
        n_caps = write_ass_groups(spec["captions"], ass, total)

    end_card = spec.get("end_card")
    ec_png = os.path.join(work, "end.png")
    ec_t = max(total - 2.2, 0)
    if end_card:
        (ecw, ech), _ = box_png(end_card, ec_png, box_w=840, size=64)
    cr_png = os.path.join(work, "credit.png")
    if spec.get("credit_text"):
        crw, crh = credit_png(spec["credit_text"], cr_png)
    ov_png = os.path.join(work, "overlay.png")
    if spec.get("overlay"):
        o = Image.open(spec["overlay"]).convert("RGBA")
        o = o.crop(o.getbbox() or (0, 0, o.width, o.height))
        o = o.resize((760, int(o.height * 760 / o.width)), Image.LANCZOS)
        o.save(ov_png); ovh = o.height

    punch = spec.get("punch")
    cover_s = spec.get("cover_s", (punch[0] + punch[1]) / 2 if punch else min(1.5, total / 2))

    def graph(hook_png, hook_size):
        inputs = ["-i", joined, "-loop", "1", "-i", hook_png]
        if spec.get("layout") == "irl":
            z = float(spec.get("irl_zoom", 1.25))
            fw, fh = int(W * z) // 2 * 2, int(IRL_H * z) // 2 * 2
            fx = int((fw - W) / 2 * (1 + max(-1.0, min(1.0, float(spec.get("irl_x", 0))))))
            f = [f"[0:v]split=2[a][b]",
                 f"[a]scale=-2:{H},crop={W}:{H},boxblur=24:2,eq=brightness=-0.08,setsar=1[bg]",
                 f"[b]scale={fw}:{fh},crop={W}:{IRL_H}:{fx}:{(fh - IRL_H) // 2},setsar=1[fg]",
                 f"[bg][fg]overlay=0:{IRL_Y}[st]"]
            return _rest(f, inputs, hook_size)
        f = [f"[0:v]split=2[a][b]",
             f"[a]crop={spec['cam']},scale={W}:{CAM_H},setsar=1[cam0]",
             f"[b]crop={spec['game']},scale={W}:{GAME_H},setsar=1[game]"]
        cam = "cam0"
        if punch:
            z = 1.15
            f.append(f"[cam0]split=2[c1][c2]")
            f.append(f"[c2]scale={int(W * z)}:{int(CAM_H * z)},crop={W}:{CAM_H}[cz]")
            f.append(f"[c1][cz]overlay=0:0:enable='between(t,{punch[0]},{punch[1]})'[cam]")
            cam = "cam"
        f.append(f"[{cam}][game]vstack=2[st]")
        return _rest(f, inputs, hook_size)

    def _rest(f, inputs, hook_size):
        cur, idx = "st", 2
        hx = (W - hook_size[0]) // 2
        f.append(f"[{cur}][1:v]overlay={hx}:150:shortest=1[h]"); cur = "h"
        if spec.get("overlay"):
            inputs += ["-loop", "1", "-i", ov_png]
            f.append(f"[{cur}][{idx}:v]overlay=160:{1590 - ovh}:shortest=1[o]"); cur = "o"; idx += 1
        if spec.get("credit_text"):
            inputs += ["-loop", "1", "-i", cr_png]
            f.append(f"[{cur}][{idx}:v]overlay=(1080-{crw})/2-60:{1590 - crh - 10}:shortest=1[cr]"); cur = "cr"; idx += 1
        if end_card:
            inputs += ["-loop", "1", "-i", ec_png]
            f.append(f"[{cur}][{idx}:v]overlay=(930-{ecw})/2+30:1250:shortest=1:enable='gte(t,{ec_t:.2f})'[ec]"); cur = "ec"; idx += 1
        f.append(f"[{cur}]subtitles={ass}:fontsdir={os.path.dirname(font_file(FONT_PATHS, FONT_URL, 'ArchivoBlack.ttf'))},format=yuv420p[v]")
        return inputs, ";".join(f)

    summary = {"name": name, "duration_s": round(total, 2), "cover_ms": int(cover_s * 1000),
               "caption_groups": n_caps, "caption_lang": spec.get("caption_lang", "en"),
               "flagged_words": flagged, "files": {}}
    for var in ("Q", "S"):
        hook_png = os.path.join(work, f"hook_{var}.png")
        hsize, hl = box_png(spec[f"hook_{var.lower()}"], hook_png)
        inputs, fg = graph(hook_png, hsize)
        out = os.path.join(out_dir, f"{name}_{var}.mp4")
        prev = os.path.join(out_dir, f"{name}_{var}_preview.png")
        sh("ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fg, "-map", "[v]",
           "-ss", f"{cover_s:.2f}", "-frames:v", "1", prev)
        im = Image.open(prev).convert("RGBA"); m = Image.new("RGBA", im.size, (0, 0, 0, 0)); d = ImageDraw.Draw(m)
        for r in [(0, 0, W, 150), (0, 1600, W, H), (930, 1050, W, 1700), (0, 0, 60, H), (1020, 0, W, 1050)]:
            d.rectangle(r, fill=(255, 0, 0, 90))
        Image.alpha_composite(im, m).save(prev)
        if var == "Q":
            shutil.copy(prev, os.path.join(out_dir, f"{name}_cover_check.png"))
        if preview_only:
            summary["files"][var] = {"preview": prev, "hook_lines": hl}
            continue
        if "crf" in spec:
            sh("ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", fg, "-map", "[v]", "-map", "0:a",
               "-c:v", "libx264", "-preset", "veryfast", "-crf", str(spec["crf"]), "-c:a", "aac", "-b:a", "160k",
               "-movflags", "+faststart", "-t", f"{total:.3f}", out)
        else:
            vb = int(spec.get("target_mib", 8.5) * 8 * 1024 * 1024 / total / 1000) - 128
            pl = os.path.join(work, f"pass_{var}")
            common = [*inputs, "-filter_complex", fg, "-map", "[v]", "-c:v", "libx264", "-preset", "medium",
                      "-b:v", f"{vb}k", "-r", str(FPS), "-t", f"{total:.3f}", "-passlogfile", pl]
            sh("ffmpeg", "-v", "error", "-y", *common, "-pass", "1", "-an", "-f", "mp4", os.devnull)
            sh("ffmpeg", "-v", "error", "-y", *common, "-pass", "2", "-map", "0:a", "-c:a", "aac", "-b:a", "128k",
               "-movflags", "+faststart", out)
        size = os.path.getsize(out) / 1e6
        summary["files"][var] = {"file": out, "mb": round(size, 2), "preview": prev, "hook_lines": hl}
        if size > 9.5:
            summary.setdefault("warnings", []).append(f"{var} is {size:.1f} MB (>9.5): lower target_mib and rerun")
    if flagged:
        summary.setdefault("warnings", []).append(f"slur-like words still in clip: {flagged} -> change cuts")
    json.dump(summary, open(os.path.join(out_dir, f"{name}_summary.json"), "w"), indent=1)
    f = summary["files"]
    print(f"{name}: {total:.1f}s, {n_caps} caption groups, cover_ms {summary['cover_ms']}; "
          + "; ".join(f"{k} {v['mb']}MB" if 'mb' in v else f"{k} preview" for k, v in f.items())
          + (f"; WARN {summary['warnings']}" if summary.get("warnings") else ""))


if __name__ == "__main__":
    main()
