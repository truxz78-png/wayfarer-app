"""Collect every text Wayfarer shows, exactly as translate.js asks for it.

Opens each page in a headless browser (once per country, so country-only
partners are included), lets translate.js run in German, and records the
texts it sends to the translator (the request is answered locally, nothing
goes to Google). Result: i18n/texts.json (sorted list of texts).
Run: python tools/i18n_collect.py   (needs: pip install playwright;
python -m playwright install --with-deps chromium)
"""
import json, os, re, subprocess, sys, threading, time, urllib.parse
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES = ["index.html", "app.html", "privacy.html", "terms.html", "hidden-trends-2027.html"]
PORT = 8799


def countries():
    src = open(os.path.join(ROOT, "index.html"), encoding="utf-8").read()
    block = src[src.find("const byZone"):src.find("};", src.find("const byZone"))]
    return [""] + re.findall(r"^\s*([A-Z]{2}):", block, re.M)


def main():
    parent = os.path.dirname(ROOT)
    handler = partial(SimpleHTTPRequestHandler, directory=parent)
    handler.log_message = lambda *a: None
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{PORT}/{os.path.basename(ROOT)}/"
    texts = set()

    def answer(route):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(route.request.url).query).get("q", [""])[0]
        lines = q.split("\n")
        for l in lines:
            if l.strip():
                texts.add(l.strip())
        segs = [["T" + l + ("\n" if i < len(lines) - 1 else ""), l] for i, l in enumerate(lines)]
        route.fulfill(status=200, content_type="application/json", body=json.dumps([segs]))

    with sync_playwright() as p:
        b = p.chromium.launch()
        for page in PAGES:
            regions = countries() if page == "index.html" else [""]
            for r in regions:
                c = b.new_context(service_workers="block", locale="de-DE")
                c.route("**/translate.googleapis.com/**", answer)
                # Hide the prepared translations, so translate.js asks for every text.
                c.route("**/i18n/*.json", lambda route: route.fulfill(status=404, body=""))
                c.route(re.compile(r"^https?://(?!127\.0\.0\.1).*"), lambda route: route.abort()
                        if "translate.googleapis.com" not in route.request.url else route.fallback())
                c.add_init_script("try{localStorage.setItem('wf_lang','de')}catch(e){}")
                pg = c.new_page()
                url = base + page + (f"?region={r.lower()}" if r else "")
                pg.goto(url, wait_until="domcontentloaded")
                pg.wait_for_timeout(3500)
                c.close()
            print(f"{page}: {len(texts)} texts so far")
        b.close()
    srv.shutdown()
    out = sorted(texts)
    path = os.path.join(ROOT, "i18n", "texts.json")
    old = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else []
    if len(out) < max(50, len(old) * 0.7):
        # Something went wrong (page did not load): never replace a good list with a bad one.
        print(f"Only {len(out)} texts found (before: {len(old)}). Keeping the old list.")
        sys.exit(1)
    with open(os.path.join(ROOT, "i18n", "texts.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=0)
        f.write("\n")
    print(f"Saved {len(out)} texts to i18n/texts.json")


if __name__ == "__main__":
    main()
