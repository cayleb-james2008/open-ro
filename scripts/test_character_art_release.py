"""Review checks for newly added or changed game character images."""
import hashlib
import json
from pathlib import Path
import pytest
from PIL import Image

from character_art_release import inspect_roster


def test_new_art_requires_reference_and_exact_review(tmp_path: Path):
    art = tmp_path / 'assets/images/cards/a.png'
    art.parent.mkdir(parents=True)
    Image.new('RGB', (3, 3), 'red').save(art)
    row = {'id': 'new-character', 'art': ['rbxasset://uacg2/cards/a.png']}
    assert inspect_roster(tmp_path, [row], {}, 'uacg2')
    ref = tmp_path / 'reference.png'
    Image.new('RGB', (3, 3), 'blue').save(ref)
    sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
    metadata = tmp_path / '.openro'
    (metadata / 'art-reviews').mkdir(parents=True)
    (metadata / 'art-manifest.json').write_text(json.dumps({'artifacts': {
        'assets/images/cards/a.png': {'sha256': sha(art), 'pinterest_url': 'https://www.pinterest.com/pin/123/', 'pinterest_image': 'reference.png', 'pinterest_image_sha256': sha(ref)}
    }}))
    review = {'sha256': sha(art), 'path': 'assets/images/cards/a.png', 'verdict': 'pass', 'full_size_review': True, 'reviewer': 'visual reviewer', 'notes': 'Compared character features to the Pinterest reference'}
    (metadata / 'art-reviews' / (sha(art) + '.json')).write_text(json.dumps(review))
    assert inspect_roster(tmp_path, [row], {}, 'uacg2') == []
    Image.new('RGB', (3, 3), 'green').save(art)
    assert inspect_roster(tmp_path, [row], {}, 'uacg2')


def test_legacy_is_only_the_same_character_and_exact_existing_bytes(tmp_path: Path):
    art = tmp_path / 'assets/images/cards/a.png'
    art.parent.mkdir(parents=True)
    Image.new('RGB', (3, 3), 'red').save(art)
    digest = hashlib.sha256(art.read_bytes()).hexdigest()
    row = {'id': 'existing', 'art': ['rbxasset://uacg2/cards/a.png']}
    baseline = {'existing': {'assets/images/cards/a.png': digest}}
    assert inspect_roster(tmp_path, [row], baseline, 'uacg2') == []
    assert inspect_roster(tmp_path, [dict(row, id='new')], baseline, 'uacg2')
    art.write_bytes(b'changed')
    assert inspect_roster(tmp_path, [row], baseline, 'uacg2')


def test_incomplete_legends_kit_and_cross_game_reference_fail(tmp_path: Path):
    row = {'id': 'hero', 'hasKit': True, 'art': ['rbxasset://acl/cards/a.png']}
    assert inspect_roster(tmp_path, [row], {}, 'acl')
    assert inspect_roster(tmp_path, [{'id': 'hero', 'art': ['rbxasset://acl/cards/a.png']}], {}, 'uacg2')


def test_two_characters_cannot_share_the_same_character_art(tmp_path: Path):
    art = tmp_path / 'assets/images/cards/a.png'
    art.parent.mkdir(parents=True)
    Image.new('RGB', (3, 3), 'red').save(art)
    sha = hashlib.sha256(art.read_bytes()).hexdigest()
    path = 'assets/images/cards/a.png'
    rows = [{'id': name, 'art': ['rbxasset://uacg2/cards/a.png']} for name in ('one', 'two')]
    assert inspect_roster(tmp_path, rows, {name: {path: sha} for name in ('one', 'two')}, 'uacg2')
