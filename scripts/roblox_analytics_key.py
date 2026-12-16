#!/usr/bin/env python3
"""Make the read-only Open Cloud key for Roblox's Analytics Query API, in the owner's signed-in browser.

    roblox_analytics_key.py "Experience name" ["Another experience"]

A new key with only universe-analytics > read, limited to the named experiences, written straight to
~/.config/openro-cloud/secrets/analytics_key and never printed. roblox_analytics.py uses that file when it
exists. To cover another experience, delete the file and name them all again.
"""
import argparse
import sys

import creator_hub_key as keys

KEY_FILE = keys.SECRETS / "analytics_key"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("experiences", nargs="+", help="experience names as Creator Hub lists them")
    parser.add_argument("--cdp-url", default="http://127.0.0.1:9222")
    args = parser.parse_args()
    if KEY_FILE.exists():
        print(f"{KEY_FILE} already exists; delete it first to make a new one", file=sys.stderr)
        return 1
    try:
        keys.in_browser(args.cdp_url, lambda page: keys.create_key(
            page, KEY_FILE, "openro-analytics-read", "universe-analytics", "read", args.experiences))
    except RuntimeError as error:
        print(f"roblox_analytics_key: {error}", file=sys.stderr)
        return 1
    print(f"read-only analytics key saved to {KEY_FILE} for: {', '.join(args.experiences)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())