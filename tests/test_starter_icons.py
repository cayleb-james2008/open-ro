"""Checks that every starter icon's default color role exists in every starter theme."""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "starter/src/client/Core/Ui/Icons.luau"
THEMES = ROOT / "starter/src/shared/Core/Themes.luau"


def _theme_color_roles(text: str) -> dict[str, set[str]]:
    themes: dict[str, set[str]] = {}
    for match in re.finditer(r"^\t(\w+) = \{.*?colors = colors\(\{(.*?)\}\)", text, re.S | re.M):
        themes[match.group(1)] = set(re.findall(r"^\s*(\w+)\s*=", match.group(2), re.M))
    return themes


def _icon_colors(text: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for match in re.finditer(r"^\t(\w+) = \{.*?^\t\},", text, re.S | re.M):
        color = re.search(r'^\t\tcolor = "(\w+)"', match.group(0), re.M)
        if color:
            found[match.group(1)] = color.group(1)
    for match in re.finditer(r'^ICONS\.(\w+)\.color = "(\w+)"', text, re.M):
        found[match.group(1)] = match.group(2)
    return found


class StarterIcons(unittest.TestCase):
    def test_every_icon_color_exists_in_every_theme(self):
        themes = _theme_color_roles(THEMES.read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(themes), 5)
        colors = _icon_colors(ICONS.read_text(encoding="utf-8"))
        self.assertIn("sword", colors)
        for icon, role in sorted(colors.items()):
            for theme, roles in sorted(themes.items()):
                with self.subTest(icon=icon, role=role, theme=theme):
                    self.assertIn(role, roles, f"icon '{icon}' uses unknown color role '{role}' in theme '{theme}'")

    def test_readme_lists_all_starter_icons(self):
        readme = (ROOT / "starter/README.md").read_text(encoding="utf-8")
        line = re.search(r"^Icons: `([^`]+)`", readme, re.M)
        self.assertIsNotNone(line)
        listed = set(line.group(1).split())
        defined = set(re.findall(r"^\t(\w+) = ", re.search(r"local ICONS = \{(.*?)\n\}", ICONS.read_text(encoding="utf-8"), re.S).group(1), re.M))
        self.assertEqual(listed, defined)


if __name__ == "__main__":
    unittest.main()
