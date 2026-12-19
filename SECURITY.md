# Security Policy

## Supported Versions

Security fixes go to `main`. Releases of the local app are paused, so older release builds get no fixes.

| Version | Supported |
| --- | --- |
| `main` | Yes |
| Older releases | No |

## Reporting a Vulnerability

Please do **not** open a public GitHub issue for suspected security vulnerabilities.

Instead, report vulnerabilities privately through GitHub Security Advisories:

- <https://github.com/cayleb-james2008/open-ro/security/advisories/new>

Include a clear description, affected version or commit, reproduction steps, and potential impact. You can expect an initial acknowledgement within **72 hours** and a remediation timeline once reproduced.

## What OpenRO does to protect you

- The local server listens on `127.0.0.1` only. Requests addressed to any other Host are refused, and changes must be JSON from the app's own origin (cross-site and form posts are refused), which blocks DNS-rebinding and CSRF from web pages.
- API keys and tokens (Roblox Open Cloud, Discord, Tripo, model providers) are stored in files that only your user can read (`0600` inside a `0700` folder) and are shown masked, never returned in full.
- Files served or written through the API are confined to the project or data folder; image and asset downloads refuse redirects and private or loopback addresses.

OpenRO is a local, single-user tool. Do not expose its port to a network or forward it.
