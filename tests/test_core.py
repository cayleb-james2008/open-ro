"""The page on the person's computer, and their keys: neither a website nor the agent ever gets to see one."""

import os
import re
import socket
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from case import Case  # noqa: E402

from openro import clicks, connect, page, start, store  # noqa: E402


class Page(Case):
    def key_page(self):
        def check(value):
            if value != "good-key":
                raise store.Stop("Roblox does not know that key.")
            return "Connected as Sam."
        self.patch(mock.patch.object(clicks, "FILE", self.home / "clicks.json"))
        store.write_json(clicks.FILE, {"roblox": {"title": "Connect <Roblox>", "why": "So I can publish.", "box": "Paste it",
                                                  "do": ["Press **Create** on [this page](https://create.roblox.com/x)"]}})
        return self.open(connect.make_server("roblox", check))

    def test_a_good_key_is_saved_and_a_bad_one_is_not(self):
        self.key_page()
        reply, text = self.ask()
        self.assertEqual(reply.status, 200)
        self.assertIn("Connect &lt;Roblox&gt;", text)
        self.assertIn('<a href="https://create.roblox.com/x"', text)
        self.assertEqual((self.press(value="wrong")["ok"], store.has_key("roblox")), (False, False))
        said = self.press(value=" good-key ")
        self.assertTrue(said["ok"])
        self.assertEqual(store.key("roblox"), "good-key")
        self.assertNotIn("good-key", str(said))
        if os.name == "posix":
            self.assertEqual((store.private_home() / "keys/roblox").stat().st_mode & 0o777, 0o600)
            self.assertEqual(store.private_home().stat().st_mode & 0o777, 0o700)

    def test_other_websites_cannot_use_the_page(self):
        self.key_page()
        for wrong in ({"Host": "evil.example"}, {"Origin": "https://evil.example"}, {"Content-Type": "text/plain"}):
            with self.subTest(wrong=wrong):
                self.assertEqual(self.ask("POST", {"value": "good-key"}, **wrong)[0].status, 404)
        self.assertEqual(self.ask(path="/guess")[0].status, 404)
        self.assertEqual(self.ask("POST", {"value": "x" * 5000})[0].status, 404)
        self.assertFalse(store.has_key("roblox"))

    def test_other_computers_cannot_reach_the_page(self):
        self.assertEqual(self.key_page().server_address[0], "127.0.0.1")

    def test_the_page_script_and_style_are_allowed_by_its_own_policy(self):
        self.key_page()
        reply, text = self.ask()
        nonce = re.search(r"script-src 'nonce-([^']+)'", reply.getheader("Content-Security-Policy"))[1]
        self.assertIn(f'<script nonce="{nonce}">', text)
        self.assertIn(f'<style nonce="{nonce}">', text)

    def test_it_closes_when_nobody_answers(self):
        self.patch(mock.patch.object(page, "OPEN_FOR", 0.2))
        server, url = page.make_server("Title", "why", "", "", lambda fields: "Done.")
        self.addCleanup(server.server_close)
        told = []
        run = threading.Thread(target=lambda: told.append(page.serve(server, url)), daemon=True)
        with mock.patch("builtins.print"):
            run.start()
            run.join(20)
        self.assertEqual(told, [1])

    def test_the_real_page_opens_in_the_background(self):
        opened = self.patch(mock.patch.object(page.webbrowser, "open", return_value=True))
        self.assertIn("TELL THE PERSON: open http://127.0.0.1:", self.ro("allow", "--usd", 35, "--for", "ads for my game"))
        host, port = re.fullmatch(r"http://(127\.0\.0\.1):(\d+)/.+", opened.call_args[0][0]).groups()
        self.host, self.path = f"{host}:{port}", "/" + opened.call_args[0][0].split("/", 3)[3]
        self.assertIn("ads for my game", self.ask()[1])
        self.assertTrue(self.press(button="no")["ok"])  # this also ends it
        for _ in range(200):
            with socket.socket() as line:
                if line.connect_ex((host, int(port))):
                    return
            threading.Event().wait(0.05)
        self.fail("the page is still there after the answer")


class Keys(Case):
    def test_whether_it_is_connected_is_said_without_the_key(self):
        store.save_key("roblox", "secret-key")
        with mock.patch.object(connect, "checker", lambda name: lambda value: f"Connected as {'Sam' if value == 'secret-key' else '?'}."):
            for words in (["connect", "roblox", "--check"], ["connect", "roblox"]):
                said = self.ro(*words)
                self.assertEqual((self.code, "Connected as Sam." in said, "secret" in said), (0, True, False), said)
        self.assertIn("NOT YET", self.ro("connect", "discord", "--check"))
        self.assertIn("disconnected", self.ro("connect", "roblox", "--forget"))
        self.assertFalse(store.has_key("roblox"))

    def test_a_key_is_never_part_of_an_error(self):
        with self.assertRaises(store.Stop) as told:
            store.save_key("roblox", "secret with spaces")
        self.assertNotIn("secret", str(told.exception))

    def test_inside_the_linux_part_of_windows_it_says_where_to_go(self):
        with mock.patch.object(start.platform, "release", lambda: "6.6.87.2-microsoft-standard-WSL2"):
            self.assertEqual(start.studio_state()[1], "wsl")


if __name__ == "__main__":
    unittest.main()