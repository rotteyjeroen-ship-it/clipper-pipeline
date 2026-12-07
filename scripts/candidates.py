#!/usr/bin/env python3
"""candidates.py <out_dir> [n=20] [ctx=15] [--lane gta|streamer_irl]
Reads segs.jsonl (+ loud.npy or audio.wav) and writes candidates.txt: the n best ~45 s windows,
each with +-ctx s of transcript, plus a DISCOVERIES section (the best "you can / did you know"
moments, for the GTA 6 discovery series). Lane gta penalises windows without game words;
lane streamer_irl doesn't and rewards IRL/social words instead."""
import sys, os, json, re, wave
import numpy as np

args = [a for a in sys.argv[1:] if not a.startswith("--")]
lane = "gta"
if "--lane" in sys.argv:
    lane = sys.argv[sys.argv.index("--lane") + 1]
    args = [a for a in args if a != lane]
out = args[0]
N = int(args[1]) if len(args) > 1 else 20
CTX = int(args[2]) if len(args) > 2 else 15
WIN, STEP = 45, 15

segs = [json.loads(l) for l in open(os.path.join(out, "segs.jsonl")) if l.strip()]
if not segs:
    sys.exit("no segments")
end = int(segs[-1]["e"]) + 1

loud = np.zeros(end)
db = None
if os.path.exists(os.path.join(out, "loud.npy")):
    db = np.load(os.path.join(out, "loud.npy")).astype(np.float32)
elif os.path.exists(os.path.join(out, "audio.wav")):
    with wave.open(os.path.join(out, "audio.wav")) as w:
        pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32)
    n = len(pcm) // 16000
    db = 20 * np.log10(np.sqrt((pcm[:n * 16000].reshape(n, 16000) ** 2).mean(1)) + 1)
if db is not None and len(db):
    n = min(len(db), end)
    loud[:n] = (db[:n] - db.mean()) / (db.std() + 1e-6)

GAME = r"\b(gta|jason|lucia|vice|leonida|map|car|cop|cops|police|wanted|gun|ak|npc|mission|heist|bank|store|robbery|chase|stars?|money|outfit|barber|tattoo|gym|phone|apartment|house|beach|swamp|gator|alligator|weapon|shoot|drive|crash|boat|plane|heli)\b"
IRL = r"\b(chat|bro|mom|dad|girl|date|food|eat|eating|money|fight|scared|cook|store|car|house|friend|school|job|game|play|stream|sleep|call|text)\b"
REACT = r"\b(bro|what|no way|wait|yo|oh my god|omg|bruh|crazy|insane|wild|nah|dude|why|how)\b|!"
OPINION = r"\b(i think|honestly|bro this game|this game is|rockstar|best|worst|trash|overrated|underrated|realistic|they really|y'?all|stop)\b"
DISCOVERY = r"\b(you can|did you know|you could|it lets you|there'?s a|you have to|they added|i didn'?t know|found out|learned|you can'?t|you don'?t have to|how do you|it actually)\b"
if lane == "lang_de":  # German transcripts (German-speaking GTA 6 streamers, 7 Dec 2026)
    GAME = (r"\b(gta|jason|lucia|vice|leonida|map|karte|auto|autos|cop|cops|polizei|bullen|fahndung|sterne?|waffe|"
            r"knarre|npc|npcs|mission|überfall|bank|laden|geld|kohle|verfolgung|outfit|tattoo|handy|wohnung|haus|"
            r"strand|sumpf|alligator|krokodil|schießen|fahren|unfall|crash|boot|flugzeug|heli)\b")
    REACT = r"\b(alter|digga|bruder|was|nein|warte|krass|wild|junge|ey|boah|wtf|wieso|warum|wie|oh mein gott|ach du)\b|!"
    OPINION = (r"\b(ich finde|ehrlich|dieses spiel|das spiel ist|rockstar|beste|schlechteste|müll|überbewertet|"
               r"realistisch|die haben|leute|chat)\b")
    DISCOVERY = (r"\b(man kann|wusstet ihr|wusstest du|kann man|es gibt|man muss|haben die|wusste ich nicht|"
                 r"herausgefunden|gelernt|man kann nicht|wie macht man|das geht)\b")
    BAD = r"\b(abonniert|abo|sponsor|werbung|bin gleich zurück|toilette|spende\w*|prime|intro|gleich geht's los)\b"
QUESTION = r"\?"
BAD = r"\b(subscribe|sponsor|ad break|be right back|brb|bathroom|donat\w*|sub(s|bed)?|prime|intro|starting soon)\b"


def text_between(a, b):
    return " ".join(s["t"] for s in segs if s["e"] > a and s["s"] < b)


def score(a, b):
    t = text_between(a, b).lower()
    words = len(t.split())
    if words < 20:
        return -1, {}
    f = {
        "game": len(re.findall(GAME, t)),
        "irl": len(re.findall(IRL, t)) if lane not in ("gta", "lang_de") else 0,
        "react": len(re.findall(REACT, t)),
        "opinion": len(re.findall(OPINION, t)),
        "disc": len(re.findall(DISCOVERY, t)),
        "q": len(re.findall(QUESTION, t)),
        "bad": len(re.findall(BAD, t)),
    }
    s = (min(f["react"], 8) * 0.6 + f["opinion"] * 1.2 + f["disc"] * 1.5 + min(f["q"], 4) * 0.5
         - f["bad"] * 3 + min(words / WIN, 3.5) * 0.8)
    if lane in ("gta", "lang_de"):
        if f["game"] == 0:
            return -1, f  # GTA lane: chat banter without any game words is never a GTA 6 clip
        s += min(f["game"], 6) * 1.0
    else:
        s += min(f["irl"], 6) * 0.6 + min(f["game"], 4) * 0.3
    s += 0.3 * float(loud[a:b].max()) if b <= len(loud) else 0
    return s, f


def ts(x):
    x = int(max(x, 0))
    return f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}" if x >= 3600 else f"{x // 60}:{x % 60:02d}"


wins = []
for a in range(0, max(end - WIN, 1), STEP):
    s, f = score(a, a + WIN)
    if s > 0:
        wins.append((s, a, f))


def pick(ws, n):
    out = []
    for s, a, f in sorted(ws, reverse=True, key=lambda x: x[0]):
        if all(abs(a - p[1]) >= WIN for p in out):
            out.append((s, a, f))
        if len(out) == n:
            break
    return sorted(out, key=lambda x: x[1])


picked = pick(wins, N)
disc = pick([(f["disc"] * 2 + s * 0.2, a, f) for s, a, f in wins
             if f.get("disc", 0) >= 1 and (lane not in ("gta", "lang_de") or f.get("game", 0) >= 1)], 8)


def block(title, items):
    lines = [title]
    for i, (s, a, f) in enumerate(items, 1):
        tags = " ".join(f"{k}{v}" for k, v in f.items() if v)
        lines.append(f"\n## {title[2]}{i} {ts(a)}-{ts(a + WIN)} score {s:.1f} [{tags}]")
        for sg in segs:
            if sg["e"] > a - CTX and sg["s"] < a + WIN + CTX:
                mark = ">" if a <= sg["s"] < a + WIN else " "
                lines.append(f"{mark}{ts(sg['s'])} {sg['t']}")
    return lines


lines = [f"# {len(picked)} candidates from {ts(end)} of VOD, lane {lane} (window {WIN}s, context +-{CTX}s). "
         "Pick from these; open transcript.txt only around a time if you need more."]
lines += block("# Candidates", picked)[1:]
if disc:
    # discoveries already in the C-list are only referenced, so nothing is printed twice
    cpos = {a: i for i, (_, a, _) in enumerate(picked, 1)}
    same = [f"C{cpos[a]}" for _, a, _ in disc if a in cpos]
    new = [d for d in disc if d[1] not in cpos]
    lines += ["", f"# D-list: discovery moments (\"you can / did you know\") for the discovery series. "
              f"Already above: {', '.join(same) or 'none'}. New ones:"]
    lines += block("# Discoveries", new)[1:]
open(os.path.join(out, "candidates.txt"), "w").write("\n".join(lines) + "\n")
tw = sum(len(s["t"].split()) for s in segs)
cw = sum(len(l.split()) for l in lines)
print(f"candidates.txt: {len(picked)} windows + {len(disc)} discoveries, {cw} words "
      f"(full transcript {tw} words, {100 * cw / max(tw, 1):.0f}%)")
