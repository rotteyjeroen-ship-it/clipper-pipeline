#!/usr/bin/env python3
"""captions.py <clip.json> [--campaigns config/campaigns.json]
Builds every caption/title for one clip from a few decisions, so Claude only writes the parts
that need judgement. Input JSON:
  {"streamer": "Boeshi", "campaign": "boeshi-gta6" | null, "lane": "gta",
   "line1": "Boeshi turns $250 into $880 with a GTA 6 store robbery 💰",   # describes the moment, holds the search phrase
   "line2": "Would you rob it? 👇 Yes or no",                               # comment-tactic line
   "search_phrase": "gta 6 store robbery",
   "youtube_title": optional (else built from line1),
   "channel_url": only for growth-only clips, e.g. "twitch.tv/caseoh_",
   "language": optional, e.g. "nl" for the language test (adds a note to the output)}
Prints JSON: instagram, tiktok, facebook, youtube_title, youtube_description, credit, warnings."""
import sys, os, json, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BAD = re.compile(r"\bn+i+g+(a|er|ga|gas|ers)?\b|\bf+a+g+\b|\bretard|\bfuck|\bshit|\bpussy|\bdick\b|\bsex\b", re.I)


def main():
    spec = json.load(open(sys.argv[1]))
    cpath = sys.argv[sys.argv.index("--campaigns") + 1] if "--campaigns" in sys.argv else \
        os.path.join(ROOT, "config", "campaigns.json")
    cfg = json.load(open(cpath))
    warn = []
    camp = spec.get("campaign")
    line1, line2 = spec["line1"].strip(), spec.get("line2", "").strip()
    sp = spec.get("search_phrase", "").strip()
    if sp and sp.lower() not in line1.lower():
        warn.append(f"search phrase '{sp}' is not in line1")
    for k in ("line1", "line2", "youtube_title"):
        if spec.get(k) and BAD.search(spec[k]):
            warn.append(f"{k} contains a word to avoid: {BAD.search(spec[k]).group()}")

    if camp:
        c = cfg["campaigns"].get(camp)
        if not c:
            sys.exit(f"captions: unknown campaign '{camp}' (add it to config/campaigns.json)")
        credit, ytags, disc = c["credit"], c["youtube_tags"], c.get("disclosure", "")
    else:
        g = cfg["growth_only"]
        url = spec.get("channel_url", "")
        pname = "Kick" if "kick.com" in url else "YouTube" if "youtube" in url else "Twitch"
        tmpl = g["credit_template"]
        if spec.get("language") == "de":
            tmpl = tmpl.replace("live on", "live auf")
        credit = tmpl.format(streamer=spec["streamer"], platform_name=pname, channel_url=url)
        lt = g["lane_tags"].get(spec.get("lane", ""), "")
        if lt:
            credit += "\n" + lt
        tag = re.sub(r"\W", "", spec["streamer"])
        ytags = g["youtube_tags"].format(streamer_tag=tag)
        disc = ""
        if not url:
            warn.append("growth-only clip without channel_url: credit line has no link")

    # Content Rewards' FTC terms: "#Ad" at or near the BEGINNING of the caption, not buried in hashtags
    body = (f"{disc} " if disc else "") + line1 + ("\n" + line2 if line2 else "")
    cap = body + "\n\n" + credit

    title = spec.get("youtube_title") or line1
    title = re.sub(r"\s+", " ", title).strip()
    full = f"{title} {ytags}".strip()
    if len(full) > 100:
        room = 100 - len(ytags) - 2
        title = title[:room].rsplit(" ", 1)[0] + "…"
        full = f"{title} {ytags}"
        warn.append("youtube title shortened to 100 chars")
    if not full.lower().startswith(spec["streamer"].lower()[:4]) and spec.get("lane") == "gta":
        warn.append("youtube title should start with the streamer name")

    out = {"instagram": cap, "tiktok": cap, "facebook": cap, "youtube_title": full,
           "youtube_description": cap, "credit": credit, "disclosure": disc or None, "paid_promotion_toggle": bool(disc),
           "warnings": warn}
    if spec.get("language"):
        out["note"] = f"language test ({spec['language']}): line1/line2 should be written in that language"
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
