"""The pretend Roblox's own start page: pictures that are uploaded apart, looked at, and put together in one active set.
Its rules are in Roblox's page on Thumbnail Personalization. See test_roblox_standin.py."""

from __future__ import annotations

import struct

from test_roblox_standin_game import No, where


class StartPage:
    def open_start(self) -> None:
        self.start = {}  # number of the game: {"pictures": {...}, "sets": [...]}
        self.taking = {}  # {upload: {"game": its number, "data": the picture, "done": when, "name": what it became}}
        self.start_takes, self.start_slow = 3, set()  # seconds, and pictures it is never done with while in here
        self.start_verdicts = {}  # {picture: what it says about it}, else Approved
        self.start_forgets = set()  # uploads it does not know any more
        self.only_approved = False  # no page says whether a picture that is still looked at can be made active

    def start_page(self, number: int) -> dict:
        self.mine(self.game(number))
        return self.start.setdefault(number, {"pictures": {}, "sets": []})

    def active(self, number: int) -> list[bytes]:
        """The pictures that are active on the start page now."""
        page = self.start_page(number)
        return [page["pictures"][one]["data"] for row in page["sets"] if row["status"] == "Active" for one in row["shown"]]

    def add_start_picture(self, number: int, data: bytes, verdict: str = "Approved", spam: bool = False) -> str:
        name = f"start-{self.new_number()}"
        self.start_page(number)["pictures"][name] = {"data": data, "asset": self.new_number(), "verdict": verdict,
                                                     "spam": spam}
        return name

    def add_set(self, number: int, *names: str) -> None:
        page = self.start_page(number)
        for row in page["sets"]:
            row["status"] = "Inactive"
        page["sets"].append({"id": f"set-{self.new_number()}", "status": "Active", "shown": list(names)})

    # ------------------------------------------------------------ requests. When it says no it only says a word

    def upload_start(self, one, number):
        self.start_page(number)
        data, kind, name = one["form"].get("files"), one["kinds"].get("files"), one["names"].get("files")
        if not data or not name:
            raise No(400, "No files were uploaded.")
        if kind == "image/png" and struct.unpack(">II", data[16:24]) > (1920, 1080) or len(data) >= 3_000_000:
            raise No(400, "The file is too large.")
        job = f"take-{self.new_number()}"
        self.taking[job] = {"game": number, "data": data, "done": self.now + self.start_takes}
        return 200, {"fileToOperationIdDict": {name: job}}

    def take_in(self, number: int) -> None:
        """An upload is in the list when its time has come, whether somebody asked what became of it or not."""
        for row in self.taking.values():
            ready = self.now >= row["done"] and row["data"] not in self.start_slow
            if ready and row["game"] == number and "name" not in row:
                verdict = self.start_verdicts.get(row["data"], "Approved")
                row["name"] = self.add_start_picture(number, row["data"], verdict)

    def start_progress(self, one, number):
        self.take_in(number)
        ended = {}
        for job in one["query"]["operationIds"]:
            row = self.taking.get(job)
            if not row or row["game"] != number or job in self.start_forgets:
                raise No(400, "Unknown operation.")
            if "name" in row:
                made = self.start[number]["pictures"][row["name"]]
                ended[job] = {"homepageThumbnailId": row["name"], "assetId": made["asset"],
                              "moderationStatus": made["verdict"]}
        return 200, {"uploadStatus": 2 if len(ended) == len(one["query"]["operationIds"]) else 1,
                     "uploadThumbnailStatusDict": ended}

    def start_pictures(self, one, number):
        page, at = self.start_page(number), where(one, "nextCursor")
        self.take_in(number)
        shown = {name for row in page["sets"] if row["status"] == "Active" for name in row["shown"]}
        rows = [{"homepageThumbnailId": name, "assetId": row["asset"], "moderationStatus": row["verdict"],
                 "personalizedConfigStatus": "Active" if name in shown else "Inactive",
                 "homepageThumbnailStatus": "Spammy" if row["spam"] else "Active"}
                for name, row in page["pictures"].items()]
        return 200, {"homepageThumbnails": rows[at:at + 2], **({"nextCursor": str(at + 2)} if rows[at + 2:] else {})}

    def start_sets(self, one, number):
        page, wanted = self.start_page(number), one["query"]["status"][0]
        if wanted not in ("Active", "Inactive"):
            raise No(400, "Bad status.")
        return 200, {"personalizedConfigs": [
            {"id": row["id"], "personalizedConfigStatus": row["status"], "createdUtc": "2026-12-01T00:00:00Z",
             "thumbnails": [{"homepageThumbnailId": name, "assetId": page["pictures"][name]["asset"],
                             "personalizedThumbnailStatus": "Active" if name in row["shown"] else "Inactive",
                             "homepageThumbnailStatus": "Active"} for name in [*row["shown"], *row.get("gone", [])]]}
            for row in page["sets"] if row["status"] == wanted]}

    def right_set(self, one, number) -> list[str]:
        page, names = self.start_page(number), one["body"]["homepageThumbnailIds"]
        if not 1 <= len(names) <= 5 or len(set(names)) != len(names) or not set(names) <= set(page["pictures"]):
            raise No(400, "Invalid homepage thumbnail ids.")
        states = {page["pictures"][name]["verdict"] for name in names}
        if "Rejected" in states or self.only_approved and states != {"Approved"}:
            raise No(400, "A thumbnail is not approved.")
        return names

    def choose_start(self, one, number):
        self.add_set(number, *self.right_set(one, number))
        return 200, '"OK"'

    def change_start(self, one, number):
        names = self.right_set(one, number)
        row = next((row for row in self.start_page(number)["sets"] if row["status"] == "Active"), None)
        if not row or row["id"] != one["body"]["id"]:
            raise No(404, "")
        row.update(shown=names, gone=[*row.get("gone", []), *(name for name in row["shown"] if name not in names)])
        return 200, '"OK"'