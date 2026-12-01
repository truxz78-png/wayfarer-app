#!/usr/bin/env python3
"""Wayfarer weekly health robot (Mondays). It only CHECKS and REPORTS: it never changes the app, the links or the texts.

1. Pages: index, app, privacy, terms, translate.js, links.json and sitemap open and keep their key parts.
2. Partner links: checked by the other robot (Weekly link check, Mondays 9:17 a.m.); here only a reminder.
3. Start-up: opens the site like a phone in Spanish and in English, measures how long it takes to be ready
   (the moment the Android app leaves the navy splash) and takes a photo of the first screen.
4. Maintenance: Google Play targetSdk deadline (every 31 August) and old versions of the GitHub actions.
The report is posted as a closed Issue (it arrives by e-mail). If something needs attention, an open Issue is added.
Run by hand:  python3 tools/health_check.py            (from Termux it skips the issues and the photos if Playwright is missing)
"""
import datetime, json, os, re, subprocess, sys, urllib.request, urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.environ.get("SITE", "https://truxz78-png.github.io/wayfarer-app/").rstrip("/") + "/"
OUT = os.path.join(ROOT, "health")
UA = "Mozilla/5.0 (Linux; Android 14; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Mobile Safari/537.36"
SLOW = 3.0      # seconds: more than this is "slow"
OWNER = "truxz78-png"   # mentioned in the report so GitHub always e-mails it
problems, notes, lines = [], [], []


def get(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.geturl(), r.read(400000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, url, ""
    except Exception as e:
        return None, url, str(e)[:120]


# 1. Pages ------------------------------------------------------------------
PAGES = {
    "": ["translate.js", "data-lang-slot", "privacy.html", "terms.html", "links.json"],
    "app.html": ["translate.js", "id=com.wayfarertravel.app", "privacy.html", "terms.html"],
    "privacy.html": ["translate.js", "terms.html", "hpind77@gmail.com"],
    "terms.html": ["translate.js", "privacy.html", "Dominican Republic"],
    "translate.js": ["wf_lang", "WfApp", "translate.googleapis.com"],
    "links.json": ["partners", "primary"],
    "sitemap.xml": ["app.html", "privacy.html", "terms.html"],
}
lines.append("## 1. Páginas")
for page, needles in PAGES.items():
    st, _, body = get(SITE + page)
    miss = [n for n in needles if n not in body]
    name = page or "portada"
    if st != 200 or miss:
        problems.append(f"Página {name}: " + (f"HTTP {st}" if st != 200 else "falta " + ", ".join(miss)))
        lines.append(f"- ❌ {name}")
    else:
        lines.append(f"- ✅ {name}")

# 2. Partner links ----------------------------------------------------------
lines.append("\n## 2. Enlaces de socios")
lines.append("- Los revisa el robot «Weekly link check» (lunes 9:17 a. m.): si hay un enlace roto, abre su propio aviso.")

# 3. Start-up ---------------------------------------------------------------
lines.append("\n## 3. Arranque (como un teléfono)")
try:
    from playwright.sync_api import sync_playwright
    os.makedirs(OUT, exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch()
        # The English label "Hotel guides" (first screen) must change in Spanish and stay in English.
        for lang, tz, word in (("es-DO", "America/Santo_Domingo", "Hotel guides"), ("en-US", "America/New_York", "Hotel guides")):
            ctx = b.new_context(**p.devices["Pixel 7"], locale=lang, timezone_id=tz)
            pg = ctx.new_page()
            errs = []
            pg.on("pageerror", lambda e: errs.append(str(e)[:100]))
            pg.add_init_script("window.__t0=performance.now();window.WfApp={ready:function(){window.__ready=performance.now()-window.__t0}};")
            try:
                pg.goto(SITE, wait_until="domcontentloaded", timeout=30000)
                pg.wait_for_function("window.__ready!==undefined", timeout=12000)
                secs = pg.evaluate("window.__ready") / 1000
            except Exception:
                secs = None
            pg.wait_for_timeout(800)
            shot = os.path.join(OUT, f"arranque-{lang}.png")
            pg.screenshot(path=shot)
            text = pg.inner_text("body") if secs is not None else ""
            translated = (word not in text) if lang.startswith("es") else (word in text)
            label = lang.split("-")[0].upper()
            if secs is None:
                problems.append(f"Arranque {label}: la página no avisó que estaba lista en 12 s (la app usa el límite de 4 s)")
                lines.append(f"- ❌ {label}: no quedó lista")
            else:
                mark = "✅" if secs <= SLOW else "⚠️"
                lines.append(f"- {mark} {label}: lista en {secs:.1f} s" + ("" if translated else " — el primer texto no quedó en su idioma"))
                if secs > SLOW:
                    notes.append(f"Arranque {label} lento: {secs:.1f} s (más de {SLOW:.0f} s).")
                if not translated:
                    # Google often slows down GitHub's servers (HTTP 429): only a warning, check on the phone.
                    notes.append(f"Arranque {label}: la primera pantalla no quedó en su idioma. Suele ser Google frenando a GitHub (429); "
                                 "abrir la app en el teléfono para confirmar.")
            if errs:
                problems.append(f"Arranque {label}: errores de JavaScript: {errs[0]}")
            ctx.close()
        b.close()
    lines.append("\nFotos de la primera pantalla: en Actions > este robot > Artifacts > wayfarer-arranque.")
except ImportError:
    lines.append("- (sin Playwright aquí: esta parte solo corre en GitHub)")

# 4. Maintenance ------------------------------------------------------------
lines.append("\n## 4. Mantenimiento")
today = datetime.date.today()
gradle = open(os.path.join(ROOT, "androidApp/app/build.gradle"), encoding="utf-8").read()
m = re.search(r"targetSdk\s+(\d+)", gradle)
target = int(m.group(1)) if m else 0
need = today.year - 1990          # Google asks for this targetSdk from 31 August of each year (2026 → 36)
deadline = datetime.date(today.year, 8, 31)
if target >= need:
    lines.append(f"- ✅ targetSdk {target} (Google pide {need} desde el 31 ago {today.year}; el próximo año pedirá {need + 1})")
    if today.month >= 5 and target < need + 1:
        notes.append(f"Preparar targetSdk {need + 1} antes del 31 ago {today.year + 1}.")
elif today > deadline:
    problems.append(f"targetSdk {target}: Google exige {need} desde el 31 ago {today.year}. Hay que subir versión.")
    lines.append(f"- ❌ targetSdk {target} (exigido {need})")
else:
    notes.append(f"targetSdk {target}: subirlo a {need} antes del 31 ago {today.year}.")
    lines.append(f"- ⚠️ targetSdk {target}: subir a {need} antes del 31 ago {today.year}")

wf_dir = os.path.join(ROOT, ".github/workflows")
uses = set()
for f in os.listdir(wf_dir) if os.path.isdir(wf_dir) else []:
    uses |= set(re.findall(r"uses:\s*([\w.-]+/[\w.-]+)(?:/[\w./-]+)?@v(\d+)", open(os.path.join(wf_dir, f)).read()))
tok = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
for repo, major in sorted(uses):
    try:
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                     headers={"User-Agent": "wayfarer-health", **({"Authorization": "Bearer " + tok} if tok else {})})
        tag = json.load(urllib.request.urlopen(req, timeout=20))["tag_name"]
        latest = int(re.match(r"v?(\d+)", tag).group(1))
    except Exception:
        continue
    if latest > int(major):
        notes.append(f"GitHub: {repo}@v{major} tiene versión nueva v{latest} (actualizar el workflow con calma).")
        lines.append(f"- ⚠️ {repo}: v{major} -> hay v{latest}")
    else:
        lines.append(f"- ✅ {repo}@v{major}")
lines.append("\nRecordatorio: abrir la app instalada una vez al mes y mirar cómo arranca (ningún robot reemplaza eso).")

# Report --------------------------------------------------------------------
status = "❌ Necesita atención" if problems else ("⚠️ Bien, con avisos" if notes else "✅ Todo bien")
head = [f"@{OWNER}", "", f"# Wayfarer · informe semanal · {today:%d %b %Y}", "", f"**Estado: {status}**", ""]
if problems:
    head += ["### Problemas"] + [f"- {x}" for x in problems] + [""]
if notes:
    head += ["### Avisos"] + [f"- {x}" for x in notes] + [""]
head += ["Este robot solo revisa y avisa: no cambia nada. Las correcciones se hacen a mano, revisadas.", ""]
report = "\n".join(head + lines) + "\n"
print(report)
os.makedirs(OUT, exist_ok=True)
open(os.path.join(OUT, "report.md"), "w", encoding="utf-8").write(report)
if os.environ.get("GITHUB_STEP_SUMMARY"):
    open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8").write(report)

if os.environ.get("GITHUB_ACTIONS") and tok:
    def gh(*a):
        return subprocess.run(["gh", *a], capture_output=True, text=True)
    r = gh("issue", "create", "--title", f"Weekly health report {today:%Y-%m-%d} – {status}", "--body-file", os.path.join(OUT, "report.md"))
    url = r.stdout.strip()
    if url:
        gh("issue", "close", url)
    if problems:
        gh("issue", "create", "--title", f"⚠️ Wayfarer needs attention {today:%Y-%m-%d}", "--body-file", os.path.join(OUT, "report.md"))
sys.exit(0)
