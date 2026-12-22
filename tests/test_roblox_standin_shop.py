"""The part of the pretend Roblox that sells things. See test_roblox_standin.py."""

from __future__ import annotations

from test_roblox_standin_game import No, where


class Shop:
    def open_shop(self) -> None:
        self.sold, self.renames = {"pass": {}, "product": {}}, {}  # renames: what Roblox's filter makes of a name

    def sale(kind, number):  # noqa: N805  makes the three requests for passes and for products
        def row(one):
            return {number: one["id"], "name": one["name"], "isForSale": one["sale"],
                    "priceInformation": {"defaultPriceInRobux": one["price"]}}

        def listed(self, one, game):
            shelf = [item for item in self.sold[kind].values() if item.get("game", game) == game]
            at = where(one)
            self.mine(self.game(game))
            return 200, {"gamePasses" if kind == "pass" else "developerProducts": [row(item) for item in shelf[at:at + 2]],
                         "nextPageToken": str(at + 2) if shelf[at + 2:] else ""}  # two at a time: paging is always tested

        def add(self, one, game):
            self.mine(self.game(game))
            form = {name: value.decode("utf-8", "replace") for name, value in one["form"].items()}
            name = self.renames.get(form["name"], form["name"])
            if kind == "product" and any(item["name"] == name for item in self.sold[kind].values()):
                raise No(400, {"errorCode": "DuplicateProductName", "errorMessage": "The name is taken.", "hint": None})
            item = {"id": self.new_number(), "name": name, "price": int(form["price"]), "game": game,
                    "sale": form["isForSale"] == "true", "words": form["description"], "icon": one["form"].get("imageFile")}
            self.sold[kind][item["id"]] = item
            return 200, row(item)

        def change(self, one, game, item):
            form = {name: value.decode() for name, value in one["form"].items()}
            if item not in self.sold[kind]:
                raise No(404, {"errorCode": "NotFound", "errorMessage": "Not found.", "hint": None})
            self.sold[kind][item]["sale"] = form["isForSale"] == "true"
            self.sold[kind][item]["price"] = int(form.get("price", self.sold[kind][item]["price"]))
            return 204, None
        return listed, add, change

    passes, products = sale("pass", "gamePassId"), sale("product", "productId")