"""Everything Open-Ro can do on Roblox. A request that is not in this list cannot be sent.

Each line comes from Roblox's own pages (https://create.roblox.com/docs/cloud, read 22 December 2026). Left out on
purpose: making a game public, deleting anything, spending Robux, messaging players, reading player data.
"""

HOSTS = {
    "apis": "https://apis.roblox.com",
    # Two older addresses that answer open questions. The key is never sent to them.
    "develop": "https://develop.roblox.com",
    "games": "https://games.roblox.com",
}

READ, WRITE = True, False  # a lost answer to a READ is asked again, a lost answer to a WRITE never is
GAME, PLACE, ASSET = "/cloud/v2/universes/{game}", "/cloud/v2/universes/{game}/places/{place}", "/assets/v1/assets"
PASSES = "/game-passes/v1/universes/{game}/game-passes"
PRODUCTS = "/developer-products/v2/universes/{game}/developer-products"
NUMBERS = "/analytics-query-api/v1/universes/{game}"
START = "/thumbnail-personalization-api/v1/universes/{game}"  # the pictures on Roblox's own start page

# name: (method, host, path, permission the key needs, READ or WRITE)
ROUTES = {
    "check key": ("POST", "apis", "/api-keys/v1/introspect", "", READ),
    "starter places": ("GET", "develop", "/v1/gametemplates", "", READ),
    "make game": ("POST", "apis", "/universes/v1/universes/create", "universe:write", WRITE),
    "read game": ("GET", "apis", GAME, "", READ),
    "change game": ("PATCH", "apis", GAME, "universe:write", WRITE),
    "read place": ("GET", "apis", PLACE, "", READ),
    "change place": ("PATCH", "apis", PLACE, "universe.place:write", WRITE),
    "publish": ("PATCH", "apis", ASSET + "/{place}", "universe:publish", WRITE),
    "restart old servers": ("POST", "apis", GAME + ":restartServers", "universe:write", WRITE),
    "versions": ("GET", "apis", ASSET + "/{place}/versions", "asset:read", READ),
    "read pictures": ("GET", "apis", ASSET + "/{place}", "asset:read", READ),
    "change pictures": ("PATCH", "apis", ASSET + "/{place}", "asset:write", WRITE),
    "add picture": ("POST", "apis", ASSET, "asset:write", WRITE),
    "upload progress": ("GET", "apis", "/assets/v1/operations/{job}", "asset:write", READ),
    "start pictures": ("GET", "apis", START + "/thumbnails", "universe.thumbnail:read", READ),
    "add start picture": ("POST", "apis", START + "/thumbnails/uploads", "universe.thumbnail:write", WRITE),
    "start picture progress": ("GET", "apis", START + "/thumbnails/uploads/status", "universe.thumbnail:read", READ),
    "active start pictures": ("GET", "apis", START + "/personalization", "universe.thumbnail:read", READ),
    "choose start pictures": ("POST", "apis", START + "/personalization/create", "universe.thumbnail:write", WRITE),
    "change start pictures": ("POST", "apis", START + "/personalization/update", "universe.thumbnail:write", WRITE),
    "passes": ("GET", "apis", PASSES + "/creator", "game-pass:read", READ),
    "add pass": ("POST", "apis", PASSES, "game-pass:write", WRITE),
    "change pass": ("PATCH", "apis", PASSES + "/{item}", "game-pass:write", WRITE),
    "products": ("GET", "apis", PRODUCTS + "/creator", "developer-product:read", READ),
    "add product": ("POST", "apis", PRODUCTS, "developer-product:write", WRITE),
    "change product": ("PATCH", "apis", PRODUCTS + "/{item}", "developer-product:write", WRITE),
    "numbers": ("POST", "apis", NUMBERS + "/metrics", "universe.analytics:read", READ),
    "numbers progress": ("GET", "apis", NUMBERS + "/operations/metrics/{job}", "universe.analytics:read", READ),
    "similar games": ("POST", "apis", "/analytics-benchmark/v1/universes/{game}/benchmarks",
                      "universe.analytics:read", READ),
    "error details": ("GET", "apis", "/universe-performance-raqi/v1/events/logging/universe/{game}/log-details",
                      "universe.analytics:read", READ),
    "votes": ("GET", "games", "/v1/games/votes", "", READ),
}

# Every permission the key needs, and what it is for in plain words.
NEEDED = {
    "universe:write": "make a new private game, set its community link and move players to a new version",
    "universe:publish": "put new versions of the game on Roblox",
    "universe.place:write": "change the game's name, description and server size",
    "universe.analytics:read": "see how the game is doing",
    "universe.thumbnail:read": "see the pictures on Roblox's start page",
    "universe.thumbnail:write": "put pictures on Roblox's start page",
    "asset:read": "see the game's pictures and versions",
    "asset:write": "add pictures",
    "game-pass:read": "see the game's passes",
    "game-pass:write": "add and change passes",
    "developer-product:read": "see the game's products",
    "developer-product:write": "add and change products",
}

# The only settings these three may touch, so a wrong name can never reach anything else about a game.
FIELDS = {
    "change game": {"discordSocialLink", "desktopEnabled", "mobileEnabled", "tabletEnabled", "consoleEnabled",
                    "vrEnabled"},
    "change place": {"displayName", "description", "serverSize"},
    "change pictures": {"icon", "previews"},
}
# Sent like this whatever the caller says: a new game starts private, and servers with the newest version stay up.
ALWAYS = {"make game": {"isPublish": False}, "restart old servers": {"closeAllVersions": False}}
PLAIN = {"choose start pictures", "change start pictures"}  # these two answer with a word instead of facts
