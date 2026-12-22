"""What the tests of the start-page pictures share."""

from test_roblox_case import Case, ago, png

from openro import store

WIDE = (1920, 1080)


class StartPage(Case):
    def shots(self, *names: str) -> str:
        return " ".join(self.file(f"{name}.png", self.data(name)) for name in names)

    def data(self, name: str) -> bytes:
        return png(*WIDE, name)

    def put(self, *names: str, more: str = "") -> str:
        return self.do(f"page picture thumbnail {self.shots(*names)} {more}")

    def active(self) -> list[str]:
        """What is active now, by the name of the file."""
        named = {self.data(name): name for name in "abcdefghij"}
        return [named.get(data, data) for data in self.world.active(self.number)]

    def sent(self, part: str = "") -> int:
        return len(self.world.writes(part))

    def on_the_page(self) -> list[str]:
        return [shot["altText"] for shot in self.live["previews"]]

    def later(self, minutes: float) -> None:
        """As if the last try had been that long ago."""
        self.world.now += minutes * 60
        path = self.report("roblox-pictures.json")
        kept = store.read_json(path)
        for row in kept[str(self.number)].values():
            if "sent" in row:
                row["sent"] = ago(minutes)
        store.write_json(path, kept)

    def afresh(self) -> None:
        self.world.start.clear()
        self.world.taking.clear()
        self.live["previews"] = []
        self.report("roblox-pictures.json").unlink(missing_ok=True)
