"""One small page on this computer, for what the agent must not see (a key) or decide (money).

The page has a one-time secret address, answers only this computer, and closes itself. It runs in the background, so
the agent is never stuck waiting for a person.
"""

from __future__ import annotations

import html
import http.server
import json
import secrets
import subprocess
import sys
import threading
import webbrowser

from . import store

OPEN_FOR = 30 * 60  # seconds the page waits for the person
MAX_BODY = 4096

STYLE = """:root{color-scheme:light dark;--bg:#fbfafc;--ink:#18141f;--soft:#5b5468;--line:#8b8498;--go:#b81a6e;--on:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#131017;--ink:#f2eff6;--soft:#aba3ba;--line:#7b7389;--go:#ff6fae;--on:#21091a}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.55 system-ui,sans-serif}
main{max-width:640px;margin:0 auto;padding:32px 24px 48px}h1{font-size:30px;line-height:1.2;margin:0 0 8px}
header{display:flex;align-items:center;gap:10px;margin:0 0 44px;font-weight:600}header span{color:var(--soft);font-weight:400}
svg{width:26px;height:26px;fill:var(--go)}
p{color:var(--soft);margin:0 0 20px}ol{padding-left:24px;margin:0 0 28px}li{margin:0 0 12px}a{color:var(--go)}
label{display:block;font-weight:600;margin-bottom:14px}.tick{display:flex;gap:12px;align-items:flex-start;font-weight:400}
.tick input{width:22px;height:22px;margin-top:2px;flex:none}input[type=password]{display:block;width:100%;padding:14px;
margin-top:8px;font:inherit;color:inherit;background:transparent;border:2px solid var(--line);border-radius:10px}
input:focus-visible,button:focus-visible{outline:3px solid var(--go);outline-offset:2px}button{padding:14px 28px;font:inherit;
font-weight:600;border:2px solid var(--go);border-radius:10px;background:var(--go);color:var(--on);cursor:pointer;
margin:0 10px 10px 0}button.no{background:transparent;color:var(--ink);border-color:var(--line)}button:disabled{opacity:.6;
cursor:wait}#say{min-height:28px;margin-top:18px}"""

SCRIPT = """const f=document.querySelector('form'),s=document.querySelector('#say');
f.addEventListener('submit',async e=>{e.preventDefault();const b=[...f.querySelectorAll('button')];b.forEach(x=>x.disabled=true);
s.textContent='Checking...';const v={button:e.submitter?e.submitter.value:''};
for(const i of f.querySelectorAll('input'))v[i.name]=i.type==='checkbox'?i.checked:i.value;
try{const r=await fetch(location.pathname,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(v)});
const a=await r.json();s.textContent=a.say;if(a.ok)f.remove();else b.forEach(x=>x.disabled=false)}
catch(_){s.textContent='This page has closed. Ask your agent to open it again.'}});"""


# Somebody is about to type a key or say yes to money here, so the page says whose it is.
WHO = """<header><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M8.18 1.9 28.8 7.81 19.9 12.75 13.12 10.81 11.18 17.58 2.27 22.52Z"/>
<path d="M23.82 30.1 3.2 24.19 12.1 19.25 18.88 21.19 20.82 14.42 29.73 9.48Z"/></svg>Open-Ro <span>on your own computer</span></header>"""


def _document(title: str, why: str, body: str, foot: str, nonce: str) -> str:
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{html.escape(title)}</title>
<style nonce="{nonce}">{STYLE}</style><main>{WHO}<h1>{html.escape(title)}</h1><p>{html.escape(why)}</p>{body}
<div id="say" role="status"></div><p>{html.escape(foot)}</p></main><script nonce="{nonce}">{SCRIPT}</script></html>"""


def make_server(title: str, why: str, body: str, foot: str, answer):
    """`answer(fields) -> str` gets what the person filled in and returns what to tell them, or raises store.Stop."""
    secret = "/" + secrets.token_urlsafe(24)

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *_):  # the address holds a one-time secret and the body may hold a key
            pass

        def ours(self) -> bool:
            """Only this page, opened from this computer: blocks other websites and look-alike host names."""
            home = f"127.0.0.1:{self.server.server_port}"
            return (self.headers.get("Host") == home and secrets.compare_digest(self.path, secret)
                    and self.headers.get("Origin") in (None, f"http://{home}"))

        def reply(self, code: int, text: str, kind: str, nonce: str = "") -> None:
            data = text.encode("utf-8")
            self.send_response(code)
            for name, value in {
                "Content-Type": kind + "; charset=utf-8", "Content-Length": str(len(data)), "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy":
                    f"default-src 'none'; style-src 'nonce-{nonce}'; script-src 'nonce-{nonce}'; connect-src 'self'; "
                    "form-action 'none'; base-uri 'none'; frame-ancestors 'none'"}.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self.ours():
                return self.reply(404, "Not found", "text/plain")
            nonce = secrets.token_urlsafe(16)
            self.reply(200, _document(title, why, body, foot, nonce), "text/html", nonce)

        def do_POST(self):
            size = self.headers.get("Content-Length", "")
            if (not self.ours() or self.headers.get("Content-Type") != "application/json"
                    or not size.isdigit() or int(size) > MAX_BODY):
                return self.reply(404, "Not found", "text/plain")
            try:
                fields = json.loads(self.rfile.read(int(size)))
                if not isinstance(fields, dict):
                    raise ValueError
                say = {"ok": True, "say": answer(fields) + " You can close this page."}
                self.server.answered = True
            except store.Stop as problem:
                say = {"ok": False, "say": str(problem)}
            except ValueError:
                say = {"ok": False, "say": "That could not be read. Try once more."}
            self.reply(200, json.dumps(say), "application/json")
            if say["ok"]:
                threading.Thread(target=self.server.shutdown, daemon=True).start()

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.answered = False
    return server, f"http://127.0.0.1:{server.server_port}{secret}"


def serve(server, url: str) -> int:
    print(url, flush=True)
    timer = threading.Timer(OPEN_FOR, server.shutdown)
    timer.daemon = True
    timer.start()
    server.serve_forever(poll_interval=0.2)
    return 0 if server.answered else 1


def open_for_person(words: list[str]) -> str:
    """Runs `openro <words> --serve` in the background, opens its page in the person's browser, returns the address."""
    flags = {"creationflags": 0x00000008 | 0x00000200} if sys.platform == "win32" else {"start_new_session": True}
    child = subprocess.Popen([sys.executable, str(store.ROOT / "openro"), *words, "--serve"], stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True, encoding="utf-8", **flags)
    url = child.stdout.readline().strip()
    if not url.startswith("http://127.0.0.1:"):
        raise store.Stop("The page could not start. Run the command again.")
    if not webbrowser.open(url):
        print(f"No browser opened by itself. Give the person this link (it only works on this computer): {url}")
    return url
