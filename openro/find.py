"""`./ro find`: free sounds, music and models from Roblox's own store. Needs no account and no key.

Sounds and music come only from Roblox itself and its licensed partners, so a game never loses its sound because
somebody uploaded a song they did not own. Models come from verified creators; their scripts are never kept.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request

from . import store

SEARCH = "https://apis.roblox.com/toolbox-service/v2/assets:search"
PAGE = "https://create.roblox.com/store/asset/{}"
SOUND_MAKERS = (1, 7462895450, 7462718749)  # Roblox, Pro Sound Effects, APM Music
MUSIC_MAKERS = (7462718749,)
HEAVY = 20_000  # triangles in one model; a phone draws a whole scene with a few hundred thousand


def search(**what) -> list[dict]:
    address = SEARCH + "?" + urllib.parse.urlencode(what)
    request = urllib.request.Request(address, headers={"User-Agent": "open-ro", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as reply:
            found = json.loads(reply.read(4_000_000))
    except urllib.error.HTTPError as error:
        wait = " Wait a minute and try again." if error.code == 429 else ""
        raise store.Stop(f"Roblox's store did not answer ({error.code}).{wait}") from None
    except (urllib.error.URLError, OSError, ValueError) as error:
        raise store.Stop(f"Roblox's store could not be reached ({error}). Check the internet connection.") from None
    return found.get("creatorStoreAssets") or []


def sounds(words: str, music: bool, shortest: float, longest: float, many: int) -> list[str]:
    """The whole phrase first. When that gives too little, each of its words, because the library names things simply."""
    rows: dict[int, str] = {}
    for query in dict.fromkeys([words, *words.split()]):
        for maker in MUSIC_MAKERS if music else SOUND_MAKERS:
            for one in search(searchCategoryType="Audio", query=query, userId=maker, maxPageSize=50,
                              audioTypes="Music" if music else "SoundEffect"):
                asset = one.get("asset") or {}
                seconds = asset.get("durationSeconds") or 0
                if shortest <= seconds <= longest:
                    rows.setdefault(asset.get("id"), f"{asset.get('id')}  {asset.get('title') or asset.get('name')}  " + (
                        f"{seconds} seconds" if seconds else "under a second") + f", by {(one.get('creator') or {}).get('name')}")
        if len(rows) >= many:
            break
    return list(rows.values())[:many]


def models(words: str, many: int) -> list[str]:
    rows = []
    for one in search(searchCategoryType="Model", query=words, maxPageSize=50, includeOnlyVerifiedCreators="true",
                      maxPriceCents=0):
        asset = one.get("asset") or {}
        triangles, scripts = (asset.get("objectMeshSummary") or {}).get("triangles") or 0, asset.get("scriptCount") or 0
        notes = [f"{triangles:,} triangles" + (", too heavy for phones" if triangles > HEAVY else "")]
        if scripts:
            notes.append(f"has {scripts} scripts, which are left out when you keep it")
        liked = (one.get("voting") or {}).get("upVotePercent")
        if liked is not None:
            notes.append(f"{liked}% liked it")
        rows.append((triangles > HEAVY, f"{asset.get('id')}  {asset.get('name')}  {'; '.join(notes)}"))
    return [text for _, text in sorted(rows, key=lambda row: row[0])][:many]


def add_args(parser) -> None:
    parser.add_argument("kind", choices=["sound", "music", "model"])
    parser.add_argument("words", nargs="+", help="what it should be, in English, for example: wooden door open")
    parser.add_argument("--shortest", type=float, help="seconds")
    parser.add_argument("--longest", type=float, help="seconds")
    parser.add_argument("--many", type=int, default=8)


def run(args) -> int:
    words = " ".join(args.words)
    if args.kind == "model":
        rows = models(words, args.many)
        use = "Put one in the game: ./ro studio insert ID NAME. Look at it before you decide."
    else:
        music = args.kind == "music"
        rows = sounds(words, music, args.shortest if args.shortest is not None else (45 if music else 0),
                      args.longest if args.longest is not None else (600 if music else 6), args.many)
        use = ("Use one: put its number under sounds in src/shared/GameConfig.luau. You cannot hear it, so choose by name "
               f"and length, and let the person listen: {PAGE.format('ID')}")
    if not rows:
        print("Nothing found. Try fewer or simpler English words.")
        return 1
    print("\n".join(rows) + f"\n\n{use}")
    return 0
