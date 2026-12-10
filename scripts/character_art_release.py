#!/usr/bin/env python3
"""Check actual roster artwork, review receipts and Pinterest provenance.

The legacy snapshot identifies only unchanged pre-existing content. It is not a
review or a claim that the old art matches a character. New/changed art must
have a hash-locked visual review and an attached reference receipt.
"""
from __future__ import annotations

import hashlib
import json
import re
import argparse
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

from PIL import Image


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_file(root: Path, name: str) -> Path:
    if not isinstance(name, str) or not name or Path(name).is_absolute():
        raise ValueError('expected a project-relative file')
    path = (root / name).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f'missing or outside project: {name}')
    return path


def art_relative(uri: str, game: str) -> str:
    prefix = f'rbxasset://{game}/'
    if not isinstance(uri, str) or not uri.startswith(prefix):
        raise ValueError(f'missing or cross-game asset: {uri!r}')
    rest = uri.removeprefix(prefix)
    if rest.startswith('cards/'):
        return 'assets/images/' + rest
    if rest.startswith('ui/'):
        return 'assets/' + rest
    raise ValueError(f'not character art: {uri!r}')


def read_json(path: Path) -> dict:
    try:
        result = json.loads(path.read_text(encoding='utf-8'))
        return result if isinstance(result, dict) else {}
    except (OSError, ValueError):
        return {}


def image_is_valid(path: Path) -> None:
    with Image.open(path) as image:
        if image.format not in ('PNG', 'JPEG', 'WEBP'):
            raise ValueError('unsupported image')
        image.verify()


def inspect_roster(root: Path, rows: list[dict], legacy: dict, game: str) -> list[str]:
    # owner(2026-12-09): "REFERENCES FROM PINTEREST ARE ALWAYSA REQWWUIRED";
    # "fix card art not made yet but there card is in the game, that should never be a thing".
    root = root.resolve()
    failures = []
    manifest = read_json(root / '.openro/art-manifest.json').get('artifacts', {})
    if not isinstance(manifest, dict):
        manifest = {}
    seen = set()
    image_owners = {}
    for row in rows:
        character = row.get('id')
        refs = row.get('art')
        if not isinstance(character, str) or not character or character in seen:
            failures.append(f'invalid or duplicate character id: {character!r}')
            continue
        seen.add(character)
        expected = 4 if game == 'acl' else 1
        if not isinstance(refs, list) or len(refs) != expected or row.get('hasKit') is False:
            failures.append(f'{character}: no character-specific artwork')
            continue
        for uri in refs:
            try:
                rel = art_relative(uri, game)
                if game == 'acl' and rel.startswith('assets/ui/sprites/placeholder_kit_'):
                    raise ValueError('neutral placeholder is not character-specific artwork')
                image = safe_file(root, rel)
                image_is_valid(image)
                sha = digest(image)
                owner = image_owners.setdefault(sha, character)
                if owner != character:
                    raise ValueError(f'image is already used for character {owner}')
                prior = legacy.get(character, {})
                if isinstance(prior, dict) and prior.get(rel) == sha:
                    continue
                record = manifest.get(rel, {})
                if not isinstance(record, dict) or record.get('sha256') != sha:
                    raise ValueError('no generation record for this exact image')
                source = urlsplit(record.get('pinterest_url') or '')
                if source.scheme != 'https' or source.netloc not in ('pinterest.com', 'www.pinterest.com') or not re.fullmatch(r'/pin/\d+/?', source.path):
                    raise ValueError('missing Pinterest pin source')
                ref = safe_file(root, record.get('pinterest_image'))
                image_is_valid(ref)
                if digest(ref) != record.get('pinterest_image_sha256'):
                    raise ValueError('reference image missing or changed since generation')
                review = read_json(root / '.openro/art-reviews' / (sha + '.json'))
                if (review.get('sha256') != sha or review.get('path') != rel
                    or review.get('verdict') != 'pass' or review.get('full_size_review') is not True
                    or not str(review.get('reviewer') or '').strip() or not str(review.get('notes') or '').strip()):
                    raise ValueError('missing passing full-size character review for this exact image')
            except (OSError, ValueError, TypeError) as error:
                failures.append(f'{character}: {error}')
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True, type=Path)
    parser.add_argument('--game', required=True, choices=('acl', 'uacg2'))
    args = parser.parse_args()
    root = args.project.resolve()
    baseline_path = root / 'tests/fixtures/character-art-baseline.json'
    baseline = read_json(baseline_path).get('characters')
    if not isinstance(baseline, dict):
        print(f'Character art check: missing or invalid legacy snapshot: {baseline_path}', file=sys.stderr)
        return 1
    try:
        result = subprocess.run(['lune', 'run', 'tests/list_character_art.luau'], cwd=root,
                                capture_output=True, text=True, timeout=30, check=True)
        rows = json.loads(result.stdout)
        if not isinstance(rows, list) or not rows:
            raise ValueError('roster is empty or not a list')
        problems = inspect_roster(root, rows, baseline, args.game)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'Character art check could not inspect the runtime roster: {error}', file=sys.stderr)
        return 1
    if problems:
        print('Character art check failed:\n' + '\n'.join(problems), file=sys.stderr)
        return 1
    print(f'Character art check passed for {len(rows)} roster entries; unchanged legacy images are not treated as reviewed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
