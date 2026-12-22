#!/usr/bin/env python3
"""Make an Open Cloud key in the owner's signed-in browser, limited to the named games and one permission.

    creator_hub_key.py KEY_FILE --system universe-places --operation write --experience "Steal and Smith"

The key can only reach the named experiences (never "unrestricted"), is written straight into KEY_FILE
(mode 0600, never printed) and existing keys are never changed. Creator Hub stops it at login, 2FA or
CAPTCHA; nothing here reads cookies.
"""
import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import creator_hub_cdp as hub  # noqa: E402

from cdp_quiet_tab import open_quiet_page  # noqa: E402

SECRETS = Path.home() / ".config/openro-cloud/secrets"
# The form's last button: "Create" since December 2026, "Save & Generate Key" before.
SAVE = re.compile(r"^\s*(Create|Save\s*&\s*Generate Key)\s*$", re.I)


def fill_key_form(page, name: str, system: str, operation: str, experiences: list) -> None:
    page.goto(hub.CREDENTIALS_URL, wait_until="domcontentloaded", timeout=25000)
    if blocker := hub.detect_blocker(page):
        raise RuntimeError(blocker.get("message") or "Creator Hub needs a person here")
    page.get_by_role("button", name=re.compile(r"Create API Key", re.I)).first.click(timeout=20000)
    field = page.locator("#api-key-name")
    field.wait_for(state="visible", timeout=20000)
    field.fill(name[:50])
    if not hub.select_autocomplete_option(page, page.locator('input[placeholder="Select API System"]').first, system):
        raise RuntimeError(f"could not pick the {system} API system")
    add = page.get_by_role("button", name=re.compile(r"Add API System", re.I)).first
    if add.count() and add.is_enabled():
        add.click(timeout=5000)
    restrict = page.locator("input#restrict-to-specific-universes").first
    restrict.wait_for(state="attached", timeout=10000)
    if not restrict.is_checked():
        restrict.evaluate("e => e.click()")
        page.get_by_role("button", name="Continue").click(timeout=5000)
    for experience in experiences:
        picker = page.locator('input[placeholder="Search for an experience"]').first
        picker.click(timeout=10000)
        picker.fill(experience)
        option = page.get_by_role("option", name=experience, exact=True)
        option.wait_for(state="visible", timeout=10000)
        option.click()
        page.wait_for_timeout(800)
    operations = page.locator('input[placeholder="Select Operations to Add"]')
    if operations.count() < 1:
        raise RuntimeError("no operations field after adding the experiences")
    for index in range(operations.count()):
        operations.nth(index).click(timeout=5000)
        page.get_by_role("option", name=operation, exact=True).click(timeout=5000)
        page.keyboard.press("Escape")
        page.wait_for_timeout(300)


def create_key(page, key_file: Path, name: str, system: str, operation: str, experiences: list) -> None:
    if not experiences:
        raise RuntimeError("name at least one experience; a key for every game is never made")
    if key_file.exists():
        raise RuntimeError(f"{key_file} already exists; delete it first to make a new key")
    fill_key_form(page, name, system, operation, experiences)
    page.get_by_role("button", name=SAVE).first.click(timeout=10000)
    for _ in range(60):
        if blocker := hub.detect_blocker(page):
            raise RuntimeError(blocker.get("message") or "Creator Hub needs a person here")
        if page.get_by_text(re.compile(r"Unrestricted Experience Access", re.I)).count():
            raise RuntimeError("Creator Hub asked for unrestricted access: the game restriction did not apply")
        if secret := hub.extract_generated_api_key(page):
            key_file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            key_file.touch(mode=0o600, exist_ok=False)
            hub.write_secret_file(str(key_file), secret)
            return
        page.wait_for_timeout(500)
    raise RuntimeError("Creator Hub did not show a new key; check the Credentials page")


def in_browser(cdp_url: str, job) -> None:
    """Run job(page) in a quiet background tab of the owner's browser, then close the tab."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as api:
        browser = api.chromium.connect_over_cdp(hub.validate_loopback_cdp(cdp_url), timeout=10000)
        page = open_quiet_page(browser, group="Open-Ro Keys")
        try:
            job(page)
        finally:
            page.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("key_file", type=Path)
    parser.add_argument("--system", required=True)
    parser.add_argument("--operation", required=True)
    parser.add_argument("--experience", action="append", required=True)
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args()
    try:
        in_browser(args.cdp_url, lambda page: create_key(page, args.key_file.expanduser(), f"openro-{args.system}",
                                                         args.system, args.operation, args.experience))
    except RuntimeError as error:
        print(f"creator_hub_key: {error}", file=sys.stderr)
        return 1
    print(f"key saved to {args.key_file} for: {', '.join(args.experience)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())