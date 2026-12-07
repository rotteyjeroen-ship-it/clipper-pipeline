#!/usr/bin/env python3
"""shortlist.py <vod dir> [<vod dir> ...] | --missing [--force]
Pre-digest step (free, no Claude tokens). Reads a VOD's candidates.txt (20 ranked windows + D-list, ~6k tokens),
lets a free model (scripts/llm.py: Gemini free tier -> Groq free tier -> local Qwen3.5 4B on the runner) pick the
best 5 clips, tighten their start/end and draft two hooks each, and writes next to it:
  shortlist.json  machine-readable picks
  shortlist.md    what Claude's clip tasks read instead of candidates.txt (~1-1.5k tokens)
If no model works, the 5 best heuristic windows are written (backend "heuristic") so the tasks never block.
--missing: every VOD in state/ready.json without a shortlist.json (what the hourly watcher runs).
--force: redo even if a shortlist exists.
"""
import sys, os, re, json
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import llm  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
N_PICKS = 5
MIN_S, MAX_S = 12, 60
CTX = 15

LANE_RULES = {
    "gta": ("GTA 6 gameplay clips for a 'what streamers find out in GTA 6' discovery channel. Best: the streamer "
            "discovers or shows a GTA 6 mechanic/detail ('you can...', 'did you know'), a wild in-game moment, or a "
            "strong funny reaction to something in the game. Every pick must be about GTA 6 gameplay; pure chat "
            "banter is not allowed."),
    "streamer_irl": ("General streamer clips for a growth channel. Best: a moment that is funny, relatable or "
                     "shocking on its own, understandable with zero context in the first 2 seconds, with a clear "
                     "payoff (punchline, reaction, story ending)."),
    "lang_de": ("German GTA 6 clips from German-speaking streamers. Same as GTA: discoveries, wild moments, strong "
                "reactions about GTA 6 gameplay. The transcript is German: write why, hook_a and hook_b in German."),
}

SYSTEM = """You are an expert short-form video clipper (TikTok / Instagram Reels / YouTube Shorts).
You get ranked 45-second candidate windows from a stream transcript. Lines starting with '>' are inside the
window, the others are context. Choose the clips most likely to get views and retention.
Reject: sponsor reads, ads, donation/sub reading, 'be right back', unclear moments that need context, slurs,
anything sexual or about minors, and moments that only make sense with video you can't see.
Answer ONLY with JSON in exactly this shape:
{"picks": [{"id": "C4", "start": "44:31", "end": "45:10", "score": 8, "type": "funny|discovery|reaction|story|opinion|wild",
"why": "max 20 words", "hook_a": "max 8 words, on-screen text", "hook_b": "different angle, max 8 words"}],
"notes": "max 25 words about this stream overall"}
Rules: up to %d picks, best first; ids must be ones from the input (C# or D#); start/end are timestamps that
appear in that candidate's lines (you may start earlier or end later inside its context to keep the setup and
payoff); clip length %d-%d seconds; score 1-10 (honest; 5 = average). Hooks: plain words, no emojis, no
hashtags, no quotation marks, never reveal the punchline."""


def ts2s(t):
    p = [int(x) for x in t.split(":")]
    return p[0] * 3600 + p[1] * 60 + p[2] if len(p) == 3 else p[0] * 60 + p[1]


def s2ts(x):
    x = int(max(x, 0))
    return f"{x // 3600}:{x % 3600 // 60:02d}:{x % 60:02d}" if x >= 3600 else f"{x // 60}:{x % 60:02d}"


HEAD = re.compile(r"^## ([CD]\d+) (\S+)-(\S+) score ([\d.]+)(?: \[(.*)\])?")


def parse_candidates(txt):
    cands, cur = {}, None
    for line in txt.splitlines():
        m = HEAD.match(line)
        if m:
            cur = {"id": m.group(1), "a": ts2s(m.group(2)), "b": ts2s(m.group(3)),
                   "score": float(m.group(4)), "tags": m.group(5) or "", "lines": []}
            cands[cur["id"]] = cur
        elif cur and re.match(r"^[ >]\d", line):
            cur["lines"].append(line)
    return cands


def load_segs(d):
    p = os.path.join(d, "segs.jsonl")
    if not os.path.exists(p):
        return []
    return [json.loads(l) for l in open(p) if l.strip()]


def clamp_pick(p, c):
    """Keep the model's start/end only if they are sane for that candidate; else use the window."""
    lo, hi = c["a"] - CTX, c["b"] + CTX
    try:
        a, b = ts2s(str(p.get("start", ""))), ts2s(str(p.get("end", "")))
    except (ValueError, IndexError):
        a, b = c["a"], c["b"]
    if not (lo <= a < b <= hi) or not (MIN_S <= b - a <= MAX_S):
        a, b = c["a"], c["b"]
    return a, b


def lines_between(segs, cand, a, b):
    if segs:
        return [f"{s2ts(s['s'])} {s['t'].strip()}" for s in segs if s["e"] > a and s["s"] < b]
    return [l[1:] for l in cand["lines"] if a <= ts2s(l[1:].split(" ", 1)[0]) < b]


def clean(s, n):
    s = re.sub(r"[\"#]|[^\w\s.,!?'’:;()&%$€/-]", "", str(s or "")).strip()
    words = s.split()
    return " ".join(words[:n])


def heuristic(cands):
    best = sorted((c for c in cands.values() if c["id"].startswith("C")), key=lambda c: -c["score"])[:N_PICKS]
    return [{"id": c["id"], "start": s2ts(c["a"]), "end": s2ts(c["b"]), "score": None, "type": "?",
             "why": f"heuristic score {c['score']} [{c['tags']}]", "hook_a": "", "hook_b": ""} for c in best], ""


def shortlist(d, force=False):
    out_json = os.path.join(d, "shortlist.json")
    if os.path.exists(out_json) and not force:
        return None
    meta = json.load(open(os.path.join(d, "meta.json")))
    ctxt = open(os.path.join(d, "candidates.txt")).read()
    cands = parse_candidates(ctxt)
    if not cands:
        print(f"{d}: no candidates")
        return None
    lane = meta.get("lane") or "gta"
    user = (f"Streamer: {meta.get('streamer')} | stream title: {meta.get('title')} | lane: {lane}\n"
            f"Channel goal: {LANE_RULES.get(lane, LANE_RULES['streamer_irl'])}\n\n{ctxt}")
    # The local CPU model reads ~40-60 tokens/s, so it gets a compact version: the 12 best windows,
    # in-window lines only (no +-15 s context), which roughly halves the prompt.
    top = sorted(cands.values(), key=lambda c: -c["score"])[:12]
    compact = "\n".join(f"\n## {c['id']} {s2ts(c['a'])}-{s2ts(c['b'])}\n" +
                        "\n".join(l[1:] for l in c["lines"] if l.startswith(">")) for c in top)
    user_local = user.split("\n\n", 1)[0] + "\n\n" + compact
    print(f"{d}: {len(cands)} candidates, ~{len(user) // 4} tokens in (local: ~{len(user_local) // 4})", flush=True)
    backend, notes = "heuristic", ""
    try:
        text, backend = llm.chat(SYSTEM % (N_PICKS, MIN_S, MAX_S), user, max_tokens=1500, user_local=user_local)
        data = llm.parse_json(text)
        picks, notes = data.get("picks") or [], clean(data.get("notes"), 30)
        picks = [p for p in picks if isinstance(p, dict) and p.get("id") in cands]
        if not picks:
            raise ValueError("model returned no usable picks")
    except Exception as e:
        print(f"  LLM step failed ({type(e).__name__}: {str(e)[:200]}), writing heuristic shortlist")
        picks, notes = heuristic(cands)
        backend = "heuristic"

    segs, seen, res = load_segs(d), set(), []
    for p in picks:
        if p["id"] in seen:
            continue
        seen.add(p["id"])
        c = cands[p["id"]]
        a, b = clamp_pick(p, c)
        try:
            score = max(1, min(10, int(p.get("score")))) if p.get("score") is not None else None
        except (TypeError, ValueError):
            score = None
        res.append({"rank": len(res) + 1, "candidate": p["id"], "start": s2ts(a), "end": s2ts(b),
                    "start_s": a, "end_s": b, "dur_s": b - a, "score": score, "type": clean(p.get("type"), 2),
                    "why": clean(p.get("why"), 25), "hook_a": clean(p.get("hook_a"), 10),
                    "hook_b": clean(p.get("hook_b"), 10), "heuristic": c["score"],
                    "lines": lines_between(segs, c, a, b)})
        if len(res) == N_PICKS:
            break

    doc = {"vod_id": meta.get("vod_id"), "streamer": meta.get("streamer"), "lane": lane,
           "campaign": meta.get("campaign"), "url": meta.get("url"), "backend": backend, "notes": notes,
           "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "picks": res}
    json.dump(doc, open(out_json, "w"), indent=1, ensure_ascii=False)

    md = [f"# Shortlist {meta.get('streamer')} vod {meta.get('vod_id')} | lane {lane} | "
          f"campaign {meta.get('campaign') or 'none'} | by {backend}",
          f"{meta.get('url')} | title: {meta.get('title')}"]
    if notes:
        md.append(f"Stream notes: {notes}")
    md.append("Top picks, best first. Times are full-VOD times (seconds from the start of the whole VOD, even when only the "
              "last hours were transcribed; use them as-is with yt-dlp --download-sections, no offset). Hooks are drafts: keep, fix or replace them. Open candidates.txt only if none fits.")
    for r in res:
        sc = f"score {r['score']}/10" if r["score"] else f"heuristic {r['heuristic']}"
        md.append(f"\n## P{r['rank']} = {r['candidate']} {r['start']}-{r['end']} ({r['dur_s']} s) {sc} {r['type']}")
        if r["why"]:
            md.append(f"why: {r['why']}")
        if r["hook_a"] or r["hook_b"]:
            md.append(f"hook A: {r['hook_a']} | hook B: {r['hook_b']}")
        md += r["lines"]
    open(os.path.join(d, "shortlist.md"), "w").write("\n".join(md) + "\n")
    words = sum(len(l.split()) for l in md)
    print(f"  shortlist.md: {len(res)} picks by {backend}, {words} words "
          f"(candidates.txt {len(ctxt.split())} words, {100 * words / max(len(ctxt.split()), 1):.0f}%)")
    return doc


def main():
    force = "--force" in sys.argv
    dirs = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--missing" in sys.argv:
        ready = json.load(open(os.path.join(ROOT, "state", "ready.json")))
        dirs += [os.path.join(ROOT, m["path"]) for m in ready]
    done = 0
    for d in dirs:
        if not os.path.exists(os.path.join(d, "candidates.txt")):
            continue
        try:
            if shortlist(d, force):
                done += 1
        except Exception as e:  # never break the watcher over one VOD
            print(f"{d}: shortlist failed: {type(e).__name__}: {e}")
    print(f"shortlist: {done} written")


if __name__ == "__main__":
    main()
