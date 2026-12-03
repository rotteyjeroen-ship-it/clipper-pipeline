#!/usr/bin/env python3
"""llm.py: one small "ask a model" helper for the free pre-digest steps (no Claude tokens).

chat(system, user) tries the backends in order and returns (text, backend_label):
  1. gemini  - Google AI Studio free tier   (secret GEMINI_API_KEY; model GEMINI_MODEL, default gemini-flash-latest)
  2. groq    - Groq free tier                (secret GROQ_API_KEY;   model GROQ_MODEL,   default llama-3.3-70b-versatile)
  3. local   - Qwen3.5 4B (Q4_K_M, ~3 GB) on the runner's CPU via llama-cpp-python. Always available, slower,
               needs no key. Downloaded on first use into ~/.cache/clipper-models (the workflow caches it).
A backend without a key is skipped; a backend that errors or hits its free limit falls through to the next.
LLM_BACKENDS="local" (or "gemini,local", ...) overrides the order, e.g. to test one backend.
Only standard library for the API backends, so the hourly job needs no extra installs when an API works.
"""
import os, sys, json, time, subprocess, urllib.request, urllib.error

MODEL_DIR = os.path.expanduser(os.environ.get("LOCAL_MODEL_DIR", "~/.cache/clipper-models"))
LOCAL_REPO = os.environ.get("LOCAL_MODEL_REPO", "ggml-org/Qwen3.5-4B-GGUF")
LOCAL_FILE = os.environ.get("LOCAL_MODEL_FILE", "Qwen3.5-4B-Q4_K_M.gguf")
WHEEL_INDEX = "https://abetlen.github.io/llama-cpp-python/whl/cpu"


def _post(url, body, headers, timeout=180):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def _gemini(system, user, max_tokens):
    """Busy (503) or rate-limited (429): wait and retry, then try the lighter Flash-Lite model."""
    if not os.environ.get("GEMINI_API_KEY"):
        return None
    models = [os.environ.get("GEMINI_MODEL", "gemini-flash-latest"),
              os.environ.get("GEMINI_FALLBACK_MODEL", "gemini-flash-lite-latest")]
    last = None
    for model in models:
        for wait in (0, 30, 90):
            time.sleep(wait)
            try:
                return _gemini_once(model, system, user, max_tokens)
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 503):
                    raise
                last = e
                print(f"  gemini/{model}: HTTP {e.code}, retrying", flush=True)
    raise last


def _gemini_once(model, system, user, max_tokens):
    key = os.environ["GEMINI_API_KEY"]
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"temperature": 0.3, "maxOutputTokens": max_tokens + 4096,
                                 "responseMimeType": "application/json",
                                 # keep "thinking" short: it made the first live call time out (3 Dec 2026)
                                 "thinkingConfig": {"thinkingLevel": "low"}}}
    try:
        d = _post(url, body, {"x-goog-api-key": key}, timeout=420)
    except urllib.error.HTTPError as e:
        if e.code != 400:
            raise
        # older Flash models don't know thinkingLevel: retry with a small thinking budget, then without
        body["generationConfig"]["thinkingConfig"] = {"thinkingBudget": 512}
        try:
            d = _post(url, body, {"x-goog-api-key": key}, timeout=420)
        except urllib.error.HTTPError as e2:
            if e2.code != 400:
                raise
            body["generationConfig"].pop("thinkingConfig")
            d = _post(url, body, {"x-goog-api-key": key}, timeout=420)
    parts = d["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought")), f"gemini/{model}"


def _groq(system, user, max_tokens):
    key = os.environ.get("GROQ_API_KEY")
    if not key:
        return None
    model = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
    d = _post("https://api.groq.com/openai/v1/chat/completions",
              {"model": model, "temperature": 0.3, "max_tokens": max_tokens,
               "response_format": {"type": "json_object"},
               "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]},
              {"Authorization": f"Bearer {key}"})
    return d["choices"][0]["message"]["content"], f"groq/{model}"


_llama = None


def _ensure_local():
    """Install llama-cpp-python (prebuilt CPU wheel) and download the model if needed. Returns the model path."""
    try:
        import llama_cpp  # noqa: F401
    except ImportError:
        print("  local: installing llama-cpp-python (CPU wheel)", flush=True)
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--only-binary=:all:",
                        "--extra-index-url", WHEEL_INDEX, "llama-cpp-python"], check=True)
    path = os.path.join(MODEL_DIR, LOCAL_FILE)
    if not os.path.exists(path):
        os.makedirs(MODEL_DIR, exist_ok=True)
        url = f"https://huggingface.co/{LOCAL_REPO}/resolve/main/{LOCAL_FILE}"
        print(f"  local: downloading {url}", flush=True)
        tmp = path + ".part"
        urllib.request.urlretrieve(url, tmp)
        os.replace(tmp, path)
    return path


def _local(system, user, max_tokens):
    global _llama
    if _llama is None:
        path = _ensure_local()
        from llama_cpp import Llama
        _llama = Llama(path, n_ctx=int(os.environ.get("LOCAL_CTX", "16384")),
                       n_threads=os.cpu_count() or 4, verbose=False)
    r = _llama.create_chat_completion(
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        max_tokens=max_tokens, temperature=0.3, response_format={"type": "json_object"})
    return r["choices"][0]["message"]["content"], f"local/{LOCAL_FILE}"


BACKENDS = {"gemini": _gemini, "groq": _groq, "local": _local}


def chat(system, user, max_tokens=2048, user_local=None):
    """user_local: optional shorter prompt for the local CPU model (prompt reading is its slow part)."""
    order = [b.strip() for b in os.environ.get("LLM_BACKENDS", "gemini,groq,local").split(",") if b.strip()]
    errors = []
    for name in order:
        fn = BACKENDS.get(name)
        if not fn:
            continue
        t0 = time.time()
        try:
            out = fn(system, user_local if (name == "local" and user_local) else user, max_tokens)
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode(errors="replace")
            errors.append(f"{name}: HTTP {e.code} {msg}")
            print(f"  {name} failed: HTTP {e.code} (falling through)", flush=True)
            continue
        except Exception as e:  # network, quota, bad response, local install trouble
            errors.append(f"{name}: {type(e).__name__}: {e}")
            print(f"  {name} failed: {type(e).__name__}: {str(e)[:200]} (falling through)", flush=True)
            continue
        if out is None:
            continue  # no key configured
        text, label = out
        print(f"  {label}: {time.time() - t0:.0f} s", flush=True)
        return text, label
    raise RuntimeError("no LLM backend worked: " + " | ".join(errors) if errors else "no LLM backend configured")


def parse_json(text):
    """Parse a model's JSON answer, tolerating ```json fences or text around the object."""
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1].rsplit("```", 1)[0]
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        a, b = t.find("{"), t.rfind("}")
        return json.loads(t[a:b + 1])


if __name__ == "__main__":
    txt, who = chat("Answer in JSON.", sys.argv[1] if len(sys.argv) > 1 else 'Say {"ok": true}.', 200)
    print(who, txt)
