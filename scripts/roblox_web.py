#!/usr/bin/env python3
"""Calls to Roblox's web APIs, with an Open Cloud key or through the owner's signed-in browser.

A key goes only to apis.roblox.com (through roblox_cloud.py, never printed). The browser route runs fetch in a
quiet background tab so Roblox's own session signs the call; cookies are never read. ROBLOX_CLOUD_BASE can
point every host at a local stand-in (127.0.0.1 only) for tests.
"""
import base64
import json
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

import roblox_cloud

HOSTS = {"apis": "https://apis.roblox.com", "develop": "https://develop.roblox.com",
         "games": "https://games.roblox.com", "users": "https://users.roblox.com"}
HUB_PAGE = "https://create.roblox.com/dashboard/creations"
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


def url(host: str, path: str) -> str:
    base = roblox_cloud.base()
    return HOSTS[host] + path if base == HOSTS["apis"] else f"{base}/{host}{path}"


def wait_seconds(headers, attempt: int) -> float:
    try:
        return min(float(headers.get("Retry-After")), 30.0)
    except (TypeError, ValueError):
        return min(2.0 ** attempt, 30.0)


def multipart(fields: dict, files: dict) -> tuple[bytes, str]:
    """A multipart/form-data body. A dict field value is sent as a JSON part."""
    boundary = uuid.uuid4().hex
    parts = []
    for name, value in fields.items():
        head = f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n'
        if isinstance(value, dict):
            head += "Content-Type: application/json\r\n"
            value = json.dumps(value)
        elif isinstance(value, bool):
            value = "true" if value else "false"
        parts.append(f"{head}\r\n{value}\r\n".encode())
    for name, file in files.items():
        file = Path(file)
        safe = "".join(c for c in file.name if c not in '"\\\r\n')
        parts.append(f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{safe}"\r\n'
                     f"Content-Type: {MIME.get(file.suffix.lower(), 'application/octet-stream')}\r\n\r\n".encode()
                     + file.read_bytes() + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


class Refused(SystemExit):
    def __init__(self, method, path, status, detail):
        super().__init__(f"roblox: {method} {path.split('?')[0]} -> {status} {detail[:400]}")
        self.status = status


class Key:
    """Open Cloud with the key file roblox_cloud.py picks for the universe, or key_path."""

    def __init__(self, universe, key_path: Path | None = None):
        self.path = Path(key_path) if key_path else roblox_cloud.key_file(universe)

    def request(self, method, host, path, body=None, fields=None, files=None):
        key = "".join(self.path.read_text().split())
        data, kind = None, None
        if fields is not None or files:
            data, kind = multipart(fields or {}, files or {})
        elif body is not None:
            data, kind = json.dumps(body).encode(), "application/json"
        request = urllib.request.Request(url(host, path), data=data, method=method, headers={"x-api-key": key})
        if kind:
            request.add_header("Content-Type", kind)
        for attempt in range(1, 6):
            try:
                with urllib.request.build_opener(roblox_cloud.NoRedirect).open(request, timeout=120) as reply:
                    raw = reply.read()
                    return json.loads(raw) if raw else {}
            except urllib.error.HTTPError as error:
                if error.code == 429 and attempt < 5:
                    time.sleep(wait_seconds(error.headers, attempt))
                    continue
                detail = error.read(600).decode(errors="replace").replace(key, "<key>")
                raise Refused(method, path, error.code, detail) from None
        raise AssertionError("unreachable")


# Creator Hub's own way of calling: the page's sign-in, and the CSRF token a first 403 hands out.
FETCH = """async ({method, url, body, fields, files}) => {
  const make = () => {
    if (!fields && !files) return body === null ? undefined : JSON.stringify(body);
    const form = new FormData();
    for (const [name, value] of Object.entries(fields || {}))
      form.append(name, typeof value === 'object' ? new Blob([JSON.stringify(value)], {type: 'application/json'})
                                                  : String(value));
    for (const [name, file] of Object.entries(files || {})) {
      const bytes = Uint8Array.from(atob(file.data), c => c.charCodeAt(0));
      form.append(name, new Blob([bytes], {type: file.type}), file.name);
    }
    return form;
  };
  const headers = (!fields && !files) ? {'Content-Type': 'application/json'} : {};
  const send = token => fetch(url, {method, credentials: 'include', body: make(),
    headers: {...headers, ...(token ? {'x-csrf-token': token} : {})}});
  let r = await send();
  if (r.status === 429) { await new Promise(done => setTimeout(done, 5000)); r = await send(); }
  if (r.status === 403 && r.headers.get('x-csrf-token')) r = await send(r.headers.get('x-csrf-token'));
  let data = null;
  try { data = await r.json() } catch (e) {}
  return {status: r.status, data};
}"""


class Browser:
    """The owner's signed-in browser; `page` must be on a create.roblox.com page."""

    def __init__(self, page):
        self.page = page

    def request(self, method, host, path, body=None, fields=None, files=None):
        packed = {name: {"name": Path(file).name, "type": MIME.get(Path(file).suffix.lower(), "application/octet-stream"),
                         "data": base64.b64encode(Path(file).read_bytes()).decode()}
                  for name, file in (files or {}).items()}
        reply = self.page.evaluate(FETCH, {"method": method, "url": url(host, path), "body": body,
                                           "fields": fields, "files": packed or None})
        if not 200 <= reply["status"] < 300:
            raise Refused(method, path, reply["status"], json.dumps(reply.get("data")))
        return reply.get("data") or {}


def in_session(cdp_url: str, job):
    """Run job(Browser) in a quiet tab of the owner's browser."""
    import creator_hub_key as keys

    result = []

    def inside(page):
        page.goto(HUB_PAGE, wait_until="domcontentloaded", timeout=25000)
        result.append(job(Browser(page)))

    try:
        keys.in_browser(cdp_url, inside)
    except RuntimeError as error:
        raise SystemExit(f"roblox: {error}") from None
    return result[0]


def scopes(key_path: Path) -> dict:
    """What a key may do, as Roblox reports it: {(scope, operation): universe ids or None for all/other}."""
    key = "".join(Path(key_path).read_text().split())
    request = urllib.request.Request(url("apis", "/api-keys/v1/introspect"),
                                     data=json.dumps({"apiKey": key}).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.build_opener(roblox_cloud.NoRedirect).open(request, timeout=30) as reply:
            data = json.load(reply)
    except urllib.error.HTTPError as error:
        raise Refused("POST", "/api-keys/v1/introspect", error.code,
                      error.read(400).decode(errors="replace").replace(key, "<key>")) from None
    found = {}
    for scope in data.get("scopes", []):
        for operation in scope.get("operations", []):
            found[(scope["name"], operation)] = scope.get("universeIds")
    return found


def has_scope(found: dict, scope: str, operation: str, universe=None) -> bool:
    if (scope, operation) not in found:
        return False
    reach = found[(scope, operation)]
    return reach is None or "*" in reach or universe is None or str(universe) in reach
