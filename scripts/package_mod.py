"""Validate the game package and assemble the mod-only GitHub release."""
import hashlib
import json
import re
import zlib
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
dist = root / 'dist'
version = re.search(r'(?m)^version\s*=\s*"(\d+\.\d+\.\d+)"', (root / 'Cargo.toml').read_text()).group(1)
mod = dist / f'clan.cards_{version}.mtmod'
archive = dist / f'ClanTanksManager-Mod-{version}.zip'
example = root / 'client/config.example.json'
with ZipFile(mod) as package:
    assert package.testzip() is None
    assert package.read('res/scripts/client/gui/mods/ctm_roster.pyc')[:4] == bytes.fromhex('03f30d0a')
    assert package.read('res/scripts/client/gui/mods/ctm_models.pyc')[:4] == bytes.fromhex('03f30d0a')
    launcher = zlib.decompress(package.read('res/gui/flash/ctmLauncher.swf')[8:])
    assert all(v in launcher for v in (b'CtmLauncher', b'ctmOpen', b'ctmHover', b'as_specialTip', b'as_specialEnabled', b'as_acceptKeys', b'main', b'img://gui/maps/ctm/tankSand.png'))
    movie = zlib.decompress(package.read('res/gui/flash/ctmRoster.swf')[8:])
    assert all(v in movie for v in (b'CtmRoster', b'as_setPanel', b'main', b'ctmAction'))
    assert b'Reflect' not in movie
    assert b'parseInt' not in movie, 'Std.parseInt calls global isNaN, unavailable in Scaleform'
    for label in ('bond', 'trophy', 'trophyUp', 'exp1', 'exp2', 'exp3', 'blank', 'optDevices',
                  'shells', 'consumables', 'battleBoosters', 'commander', 'gunner', 'loader',
                  'driver', 'radioman', 'tankSand'):
        assert package.read(f'res/gui/maps/ctm/{label}.png').startswith(b'\x89PNG')
    assert ElementTree.fromstring(package.read('meta.xml')).findtext('version') == version
    assert package.read('res/scripts/client/gui/mods/mod_clan_cards.pyc')[:4] == bytes.fromhex('03f30d0a')
assert not json.loads(example.read_text(encoding='utf-8-sig'))['key']
with ZipFile(archive, 'w', ZIP_DEFLATED) as output:
    output.write(mod, mod.name)
    output.write(root / 'Update-ClanCards.ps1', 'Update-ClanCards.ps1')
    output.write(example, 'mods/configs/clan_cards.example.json')
    output.write(root / 'README.md', 'README.md')
with ZipFile(archive) as output:
    assert output.testzip() is None
(dist / 'SHA256SUMS.txt').write_text(''.join(
    f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n' for path in (mod, archive)
), encoding='ascii')
print(version)
