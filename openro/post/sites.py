"""What to press on each site, in which order. Tried on the real sites; when one of them changes, this is the file to mend."""

from __future__ import annotations

import time

from .browser import Lost, Tab

ON = ":not([disabled]):not([aria-disabled='true']):not([data-disabled='true'])"
UPLOADING = "() => /uploading\\s+\\d+\\s?%/i.test(document.body.innerText)"
SENDING = 600  # seconds a slow line may need


def settled(tab: Tab, what: str, done, seconds: float) -> None:
    end = time.monotonic() + seconds
    while not done():
        if time.monotonic() > end:
            raise Lost(what)
        time.sleep(1)


class TikTok:
    name, sign_in, page = "TikTok", "https://www.tiktok.com/login", "https://www.tiktok.com/tiktokstudio/upload?lang=en"
    POST = f"button[data-e2e=post_video_button]{ON}"

    def who(self, tab: Tab) -> str | None:
        """The account, or None when nobody is signed in."""
        for _ in range(40):
            if "/login" in tab.address():
                return None
            if tab.has("input[type=file]"):
                found = tab.js("() => [...document.querySelectorAll('a[href*=\"/@\"]')].map((a) => a.href.match(/@[\\w.]+/)[0])[0]")
                return found or "the account that is signed in"
            time.sleep(0.5)
        return None

    def fill(self, tab: Tab, job: dict) -> None:
        if tab.maybe("button", "discard"):  # what was left from last time
            tab.maybe("[role=dialog] button, .TUXModal-overlay button, [data-floating-ui-portal] button", "discard")
        tab.give("the place for the file", "input[type=file]", job["file"])
        tab.wait("the box for the words", "div[contenteditable=true]", seconds=120)
        tab.maybe("button", "got it", "turn on", "not now", "cancel")
        tab.write("the box for the words", "div[contenteditable=true]", job["text"])
        self.own_brand(tab)
        tab.wait("the Post button, ready to press", self.POST, seconds=SENDING)

    def own_brand(self, tab: Tab) -> None:
        """TikTok wants to know when a video is about something of one's own. It is one switch and one tick."""
        tab.maybe("[role=button], button, div, span", "show more", last=True)
        if not (tab.tick("disclose post content") and tab.tick("your brand")):
            tab.notes.append("the switch \"Disclose post content\" with \"Your brand\" could not be set. TikTok's rule is to switch it on when a "
                             "video is about your own game. It is under \"Show more\" in the open window")

    def send(self, tab: Tab) -> str:
        tab.press("the Post button", self.POST)
        tab.maybe("button", "post now", "continue", seconds=4)
        said = "() => /tiktokstudio\\/content/.test(location.href) || /video (has been |is |was )?(being )?(published|posted|uploaded)/i.test(document.body.innerText)"
        settled(tab, "TikTok's answer that the video is posted", lambda: tab.js(said), 90)
        return ""


class YouTube:
    name, sign_in, page = "YouTube", "https://accounts.google.com/ServiceLogin?service=youtube", "https://www.youtube.com/upload?hl=en"

    def who(self, tab: Tab) -> str | None:
        for _ in range(60):
            if "accounts.google.com" in tab.address():
                return None
            if tab.has("input[type=file]"):
                return (tab.js("() => (document.querySelector('#entity-name, #channel-title') || {}).innerText || ''") or "").strip() or "the channel that is signed in"
            time.sleep(0.5)
        return None

    def fill(self, tab: Tab, job: dict) -> None:
        tab.give("the place for the file", "input[type=file]", job["file"])
        tab.write("the box for the title", "#title-textarea #textbox", job["title"], seconds=90)
        tab.write("the box for the description", "#description-textarea #textbox", job["text"])
        kind = "VIDEO_MADE_FOR_KIDS_MFK" if job["kids"] else "VIDEO_MADE_FOR_KIDS_NOT_MFK"
        tab.press("the question whether it is made for kids", f"tp-yt-paper-radio-button[name='{kind}']")
        for _ in range(3):
            tab.press("the Next button", f"#next-button{ON}")
            time.sleep(1)
        tab.press("the choice Public", "tp-yt-paper-radio-button[name='PUBLIC']")
        settled(tab, "the end of the upload", lambda: not tab.js(UPLOADING) and tab.has(f"#done-button{ON}"), SENDING)

    def send(self, tab: Tab) -> str:
        find = "() => ([...document.querySelectorAll('a[href]')].map((a) => a.href).find((a) => /youtu\\.be\\/|\\/shorts\\/|watch\\?v=/.test(a)) || '')"
        link = tab.js(find)
        tab.press("the Publish button", f"#done-button{ON}")
        tab.maybe("button, ytcp-button", "publish anyway", seconds=5)
        settled(tab, "YouTube's answer that the video is published", lambda: tab.js("() => /video (published|processing)|published/i.test(document.body.innerText)"), 90)
        return tab.js(find) or link or ""


class Instagram:
    name, sign_in, page = "Instagram", "https://www.instagram.com/accounts/login/", "https://www.instagram.com/?hl=en"
    NEW = "svg[aria-label='New post'], svg[aria-label='Post'], svg[aria-label='Create']"

    def who(self, tab: Tab) -> str | None:
        for _ in range(40):
            if "/accounts/login" in tab.address() or tab.has("input[name=username]"):
                return None
            if tab.has(self.NEW):
                found = tab.js("() => [...document.querySelectorAll('a[href]')].filter((a) => a.querySelector('img[alt*=\"profile picture\"]')).map((a) => a.getAttribute('href').replaceAll('/', ''))[0]")
                return f"@{found}" if found else "the account that is signed in"
            time.sleep(0.5)
        return None

    def fill(self, tab: Tab, job: dict) -> None:
        box = "[role=dialog] "
        tab.maybe(f"{box}button", "not now")
        tab.press("the button for a new post", self.NEW)
        if not tab.has("[role=dialog]"):  # some accounts first get a small menu
            tab.maybe("a, span, [role=menuitem]", "post", seconds=3)
        tab.give("the place for the file", f"{box}input[type=file]", job["file"])
        tab.maybe(f"{box}button", "ok", "got it", seconds=6)
        tab.press("the button for the shape of the video", f"{box}svg[aria-label='Select crop'], {box}svg[aria-label='Select Crop']", seconds=60)
        tab.press("the shape 9:16", f"{box}span, {box}button", "9:16", "original")
        for _ in range(2):
            tab.press("the Next button", f"{box}[role=button], {box}button", "next")
            time.sleep(1)
        tab.write("the box for the words", f"{box}[contenteditable=true]", job["text"])
        tab.wait("the Share button", f"{box}[role=button], {box}button", "share")

    def send(self, tab: Tab) -> str:
        tab.press("the Share button", "[role=dialog] [role=button], [role=dialog] button", "share")
        settled(tab, "Instagram's answer that the video is shared", lambda: tab.js("() => /your (reel|post) has been shared/i.test(document.body.innerText)"), SENDING)
        return ""


SITES = {"tiktok": TikTok(), "youtube": YouTube(), "instagram": Instagram()}