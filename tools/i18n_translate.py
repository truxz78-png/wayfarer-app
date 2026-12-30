"""Translate i18n/texts.json into every language of the 🌐 menu.

Writes i18n/<lang>.json ({english text: translation}) and i18n/report.md.
Only texts that are missing are translated, so each run continues where the
last one stopped. Texts are sent in groups (one per line) with pauses and
retries, because Google answers 429 when asked too fast.
Run on GitHub (robot "Prepare translations") or in Termux:
  pip install requests && python tools/i18n_translate.py
"""
import json, os, re, sys, time
import requests

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(ROOT, "i18n")
ENDPOINTS = os.environ.get("TR_ENDPOINTS", "https://translate.googleapis.com/translate_a/single,"
                           "https://translate.google.com/translate_a/single").split(",")
UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/131 Mobile Safari/537.36"}
GROUP_CHARS, GROUP_ITEMS, PAUSE = 1400, 40, float(os.environ.get("TR_PAUSE", "1.2"))
TIME_LIMIT = float(os.environ.get("TR_TIME_LIMIT", "1500"))  # seconds, then save and stop


def langs():
    src = open(os.path.join(ROOT, "translate.js"), encoding="utf-8").read()
    block = src[src.find("var LANGS"):src.find("];", src.find("var LANGS"))]
    return [c for c in re.findall(r"\['([a-zA-Z-]+)',", block) if c != "en"]


def one_line(t):
    return re.sub(r"\s+", " ", t).strip()


class Blocked(Exception):
    pass


def ask(lang, lines, state):
    q = "\n".join(lines)
    for attempt in range(4):
        url = ENDPOINTS[state["ep"] % len(ENDPOINTS)]
        try:
            r = requests.get(url, params={"client": "gtx", "sl": "en", "tl": lang, "dt": "t", "q": q},
                             headers=UA, timeout=30)
            if r.status_code == 200:
                data = r.json()
                state["fails"] = 0
                return "".join(part[0] or "" for part in (data[0] or []))
            print(f"  {lang}: HTTP {r.status_code} on {url.split('/')[2]}")
        except Exception as e:
            print(f"  {lang}: {type(e).__name__}")
        state["ep"] += 1                       # try the other server next
        time.sleep(min(60, 5 * (attempt + 1)))
    state["fails"] = state.get("fails", 0) + 1
    if state["fails"] >= 3:
        # Google is refusing this computer (common on GitHub's shared servers):
        # stop now and keep what is already saved. Run it from the phone instead.
        raise Blocked()
    return None


def translate_lang(lang, texts, state, deadline):
    path = os.path.join(DIR, f"{lang}.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
    out = {k: old[k] for k in texts if k in old}
    todo = [t for t in texts if t not in out]
    try:
        i = 0
        while i < len(todo):
            if time.time() > deadline:
                break
            group, size = [], 0
            while i < len(todo) and len(group) < GROUP_ITEMS and (not group or size + len(todo[i]) < GROUP_CHARS):
                group.append(todo[i]); size += len(todo[i]) + 1; i += 1
            res = ask(lang, [one_line(t) for t in group], state)
            if res is not None:
                parts = res.split("\n")
                if len(parts) == len(group):
                    for t, tr in zip(group, parts):
                        if tr.strip():
                            out[t] = tr.strip()
                else:                               # lines merged: ask one by one
                    for t in group:
                        r1 = ask(lang, [one_line(t)], state)
                        if r1 and r1.strip():
                            out[t] = r1.strip().replace("\n", " ")
                        time.sleep(PAUSE)
            time.sleep(PAUSE)
    finally:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(sorted(out.items())), f, ensure_ascii=False, indent=0)
            f.write("\n")
    return out


def main():
    texts = json.load(open(os.path.join(DIR, "texts.json"), encoding="utf-8"))
    if len(texts) < 50:
        print(f"texts.json has only {len(texts)} texts: stopping, nothing is changed.")
        return
    state, deadline = {"ep": 0, "fails": 0}, time.time() + TIME_LIMIT
    rows, total_missing, blocked = [], 0, False
    for lang in langs():
        if blocked:
            path = os.path.join(DIR, f"{lang}.json")
            out = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        else:
            try:
                out = translate_lang(lang, texts, state, deadline)
            except Blocked:
                blocked = True
                print("Google is not answering this computer: stopping (saved work is kept).")
                path = os.path.join(DIR, f"{lang}.json")
                out = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}
        missing = [t for t in texts if t not in out]
        same = [t for t in texts if t in out and out[t] == one_line(t) and len(t.split()) > 2]
        total_missing += len(missing)
        rows.append((lang, len(out), len(missing), same))
        print(f"{lang}: {len(out)}/{len(texts)} translated, {len(missing)} missing, {len(same)} unchanged")
    with open(os.path.join(DIR, "report.md"), "w", encoding="utf-8") as f:
        f.write("# Translation report\n\n")
        f.write(f"Texts: {len(texts)} · Languages: {len(rows)} · Missing in total: {total_missing}\n\n")
        f.write("| Language | Translated | Missing | Unchanged (still English) |\n|---|---|---|---|\n")
        for lang, n, m, same in rows:
            f.write(f"| {lang} | {n} | {m} | {len(same)} |\n")
        f.write("\n## Sentences that came back unchanged\n\n")
        for lang, n, m, same in rows:
            for t in same[:10]:
                f.write(f"- {lang}: {t[:90]}\n")
    print(f"Done. Missing in total: {total_missing}")


if __name__ == "__main__":
    main()
