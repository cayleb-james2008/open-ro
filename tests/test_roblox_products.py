"""Passes and products as data: plan never writes, apply needs --yes and never makes a twin. Local stand-in only."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
TOOL = SCRIPTS / "roblox_products.py"
PNG = b"\x89PNG\r\n\x1a\nnot-really"


def parts(handler) -> dict:
    """The fields of a multipart body (name -> bytes)."""
    body = handler.rfile.read(int(handler.headers.get("Content-Length", 0)))
    boundary = handler.headers["Content-Type"].split("boundary=")[1].encode()
    found = {}
    for part in body.split(b"--" + boundary)[1:-1]:
        head, _, value = part.strip(b"\r\n").partition(b"\r\n\r\n")
        found[re.search(rb' name="([^"]+)"', head)[1].decode()] = value
    return found


class Roblox(BaseHTTPRequestHandler):
    passes, products, writes = {}, {}, []
    scopes = [{"name": "game-pass", "operations": ["read"], "universeIds": ["55"]}]

    def reply(self, code, body):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def row(self, kind, number, fields):
        old = (self.passes if kind == "pass" else self.products).get(number, {})
        item = {"name": "", "description": "", "isForSale": False, "price": None} | old
        for key, value in fields.items():
            if key in ("name", "description"):
                item[key] = value.decode()
            elif key == "price":
                item["price"] = int(value)
            elif key == "isForSale":
                item["isForSale"] = value == b"true"
        return item

    def shown(self, kind, number, item):
        out = {"name": item["name"], "description": item["description"], "isForSale": item["isForSale"],
               "priceInformation": {"defaultPriceInRobux": item["price"]} if item["price"] else None}
        out["gamePassId" if kind == "pass" else "productId"] = number
        return out

    def do_GET(self):
        if self.headers.get("x-api-key") == "DENIED":
            return self.reply(403, {"errorMessage": f"no DENIED"})
        path = self.path.split("?")[0]
        if path == "/apis/game-passes/v1/universes/55/game-passes/creator":
            rows = [self.shown("pass", n, i) for n, i in sorted(self.passes.items())]
            if "pageToken=b" in self.path:
                return self.reply(200, {"gamePasses": rows[1:], "nextPageToken": ""})
            return self.reply(200, {"gamePasses": rows[:1], "nextPageToken": "b" if len(rows) > 1 else ""})
        if path == "/apis/developer-products/v2/universes/55/developer-products/creator":
            return self.reply(200, {"developerProducts": [self.shown("product", n, i)
                                                          for n, i in sorted(self.products.items())],
                                    "nextPageToken": None})
        self.reply(404, {})

    def do_POST(self):
        if self.path == "/apis/api-keys/v1/introspect":
            self.rfile.read(int(self.headers["Content-Length"]))
            return self.reply(200, {"scopes": self.scopes})
        fields = parts(self)
        kind = "pass" if "/game-passes/" in self.path else "product"
        store = self.passes if kind == "pass" else self.products
        number = 1000 + len(self.passes) + len(self.products)
        self.writes.append(("POST", self.path, sorted(fields)))
        if fields["name"] == b"Breaks":
            return self.reply(400, {"errorMessage": "name moderated"})
        store[number] = self.row(kind, number, fields)
        self.reply(200, self.shown(kind, number, store[number]))

    def do_PATCH(self):
        fields = parts(self)
        kind = "pass" if "/game-passes/" in self.path else "product"
        store = self.passes if kind == "pass" else self.products
        number = int(self.path.rsplit("/", 1)[1])
        self.writes.append(("PATCH", self.path, sorted(fields)))
        store[number] = self.row(kind, number, fields)
        self.send_response(204)
        self.end_headers()

    def log_message(self, *args):
        pass


class ProductsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Roblox)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def setUp(self):
        Roblox.passes, Roblox.products, Roblox.writes = {}, {}, []
        self.dir = Path(tempfile.mkdtemp())
        (self.dir / "key").write_text("SECRET-KEY\n")
        (self.dir / "vip.png").write_bytes(PNG)
        self.file = self.dir / "products.json"
        self.write({"passes": [{"key": "vip", "name": "VIP", "price": 199, "description": "Gold tag",
                                "image": "vip.png"}],
                    "products": [{"key": "coins", "name": "100 Coins", "price": 49}]})
        self.env = dict(os.environ, ROBLOX_CLOUD_KEY_FILE=str(self.dir / "key"), ROBLOX_CLOUD_BASE=self.base,
                        ROBLOX_PRODUCTS_PAUSE="0")

    def write(self, data):
        self.file.write_text(json.dumps({"universeId": 55} | data))

    def tool(self, *args, code=0, **env):
        out = subprocess.run([sys.executable, str(TOOL), *args, "--via", "key"], env={**self.env, **env},
                             capture_output=True, text=True, timeout=60)
        self.assertNotIn("SECRET-KEY", out.stdout + out.stderr)
        self.assertEqual(out.returncode, code, out.stdout + out.stderr)
        return out.stdout + out.stderr

    def test_plan_only_reads(self):
        text = self.tool("plan", str(self.file))
        self.assertIn("create pass vip 'VIP' 199 R$", text)
        self.assertIn("create product coins '100 Coins' 49 R$", text)
        self.assertEqual(Roblox.writes, [])

    def test_apply_without_yes_writes_nothing(self):
        text = self.tool("apply", str(self.file), code=2)
        self.assertIn("--yes", text)
        self.assertEqual(Roblox.writes, [])

    def test_apply_creates_once_then_changes_only_what_differs(self):
        luau = self.dir / "Ids.luau"
        self.tool("apply", str(self.file), "--yes", "--luau", str(luau))
        ids = json.loads((self.dir / "products.ids.json").read_text())
        self.assertEqual(ids["passes"], {"vip": 1000})
        self.assertEqual(ids["products"], {"coins": 1001})
        self.assertIn("imageFile", Roblox.writes[0][2])
        self.assertIn('["vip"] = 1000', luau.read_text())
        Roblox.writes = []
        self.assertIn("nothing to change", self.tool("apply", str(self.file), "--yes"))
        self.assertEqual(Roblox.writes, [])
        self.write({"passes": [{"key": "vip", "name": "VIP+", "price": 199, "description": "Gold tag"}],
                    "products": [{"key": "coins", "name": "100 Coins", "price": 59}]})
        text = self.tool("plan", str(self.file))
        self.assertIn("price 49 -> 59", text)
        self.tool("apply", str(self.file), "--yes")
        self.assertEqual([w[0] for w in Roblox.writes], ["PATCH", "PATCH"])  # the renamed pass is not remade
        self.assertEqual(Roblox.passes[1000]["name"], "VIP+")
        self.assertEqual(Roblox.products[1001]["price"], 59)

    def test_an_existing_name_is_adopted_and_extras_are_left_alone(self):
        Roblox.passes = {7: {"name": "vip", "description": "Gold tag", "isForSale": True, "price": 199},
                         8: {"name": "Old", "description": "", "isForSale": True, "price": 5}}
        text = self.tool("apply", str(self.file), "--yes")
        self.assertIn("on Roblox only: pass 8 'Old'", text)
        self.assertEqual(json.loads((self.dir / "products.ids.json").read_text())["passes"]["vip"], 7)
        self.assertEqual([w for w in Roblox.writes if "game-passes" in w[1]],
                         [("PATCH", "/apis/game-passes/v1/universes/55/game-passes/7", ["name"])])

    def test_a_refusal_keeps_the_ids_already_made(self):
        self.write({"passes": [{"key": "vip", "name": "VIP", "price": 1}],
                    "products": [{"key": "bad", "name": "Breaks", "price": 2}]})
        self.assertIn("name moderated", self.tool("apply", str(self.file), "--yes", code=1))
        self.assertEqual(json.loads((self.dir / "products.ids.json").read_text())["passes"], {"vip": 1000})

    def test_bad_files_are_refused_before_any_call(self):
        for bad in ({"passes": [{"key": "a", "name": "A"}]},  # for sale with no price
                    {"passes": [{"key": "a", "name": "A", "price": 0}]},
                    {"products": [{"key": "a", "name": "A", "price": 5}, {"key": "a", "name": "B", "price": 5}]},
                    {"products": [{"key": "a", "name": "A", "price": 5}, {"key": "b", "name": "a", "price": 5}]},
                    {"passes": [{"key": "a", "name": "A", "price": 5, "image": "missing.png"}]}):
            self.write(bad)
            self.tool("apply", str(self.file), "--yes", code=1)
        self.assertEqual(Roblox.writes, [])

    def test_denied_key_names_the_scope_and_stays_secret(self):
        (self.dir / "key").write_text("DENIED")
        out = self.tool("plan", str(self.file), code=1)
        self.assertIn("game-pass:read", out)
        self.assertNotIn("no DENIED", out)

    def test_scopes_reports_what_is_missing(self):
        text = self.tool("scopes", str(self.file), code=1)
        self.assertRegex(text, r"game-pass:read\s+yes")
        self.assertRegex(text, r"developer-product:write\s+missing")


class BrowserRouteTest(unittest.TestCase):
    """The JavaScript the signed-in browser runs, in a throwaway headless one against the stand-in."""

    def test_form_upload_and_csrf_retry(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            from playwright.sync_api import sync_playwright
            import roblox_web
        except ImportError:
            self.skipTest("playwright is not installed")
        seen = []

        class Page(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"<p>hub</p>")

            def do_POST(self):
                fields = parts(self)
                seen.append((self.headers.get("x-csrf-token"), fields))
                first = self.headers.get("x-csrf-token") is None
                self.send_response(403 if first else 200)
                if first:
                    self.send_header("x-csrf-token", "T")
                self.end_headers()
                self.wfile.write(b'{"ok": true}')

            def log_message(self, *args):
                pass

        server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        image = Path(tempfile.mkdtemp()) / "i.png"
        image.write_bytes(PNG)
        os.environ["ROBLOX_CLOUD_BASE"] = base
        try:
            with sync_playwright() as api:
                try:  # a throwaway headless browser: Playwright's own build, else the system's
                    browser = api.chromium.launch()
                except Exception:
                    try:
                        browser = api.chromium.launch(executable_path=shutil.which("chromium") or "chromium")
                    except Exception as error:
                        self.skipTest(str(error)[:120])
                page = browser.new_page()
                page.goto(base + "/")
                reply = roblox_web.Browser(page).request(
                    "POST", "apis", "/upload", fields={"name": "VIP", "isForSale": True, "request": {"a": 1}},
                    files={"imageFile": image})
                browser.close()
        finally:
            del os.environ["ROBLOX_CLOUD_BASE"]
            server.shutdown()
        self.assertEqual(reply, {"ok": True})
        self.assertEqual([token for token, _ in seen], [None, "T"])
        fields = seen[1][1]
        self.assertEqual(fields["name"], b"VIP")
        self.assertEqual(fields["isForSale"], b"true")
        self.assertEqual(json.loads(fields["request"]), {"a": 1})
        self.assertEqual(fields["imageFile"], PNG)


if __name__ == "__main__":
    unittest.main()
