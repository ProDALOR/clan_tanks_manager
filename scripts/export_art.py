"""Build the optional website image pack from local game files (Python 3)."""
import argparse
import os
import re
import tempfile
from collections import Counter
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile

FOLDERS = {
    'gui/maps/shop/vehicles/180x135': 'small',
    'gui/maps/shop/vehicles/600x450': 'large',
    'gui/maps/icons/flags/60x40': 'nation',
    'gui/maps/icons/artefact': 'item',
    'gui/maps/icons/shell/big': 'shell',
    'gui/maps/icons/modules': 'module',
    'gui/maps/icons/tankmen/skills/big': 'skill',
    'gui/maps/icons/tankmen/roles/30x30': 'role',
}
PNG = b'\x89PNG\r\n\x1a\n'


def export(game, output):
    sources = [game / 'res/packages' / ('gui-part%d.pkg' % n) for n in (1, 2)]
    if not all(path.is_file() for path in sources):
        raise SystemExit('Missing gui-part1.pkg or gui-part2.pkg under ' + str(game / 'res/packages'))
    if output.suffix.lower() != '.zip':
        raise SystemExit('Choose a .zip output file')
    output.parent.mkdir(parents=True, exist_ok=True)
    counts = Counter()
    seen = set()
    small_skills = {}
    with tempfile.NamedTemporaryFile(dir=output.parent, delete=False) as temp:
        staging = Path(temp.name)
    try:
        with ZipFile(staging, 'w', ZIP_STORED) as pack:
            for path in reversed(sources):
                with ZipFile(path) as source:
                    for member in source.infolist():
                        folder, _, name = member.filename.rpartition('/')
                        fallback = folder == 'gui/maps/icons/tankmen/skills/22x22'
                        group = 'skill' if fallback else FOLDERS.get(folder)
                        if folder == 'gui/maps/icons/quests/bonuses/big' and name.endswith('BattleBooster.png'):
                            group = 'item'
                        if not group or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}\.png', name):
                            continue
                        entry = group + '/' + name
                        if entry in seen:
                            continue
                        if member.file_size > 4_000_000:
                            raise ValueError('Oversized PNG: ' + entry)
                        data = source.read(member)
                        if not data.startswith(PNG):
                            raise ValueError('Invalid PNG: ' + entry)
                        if fallback:
                            small_skills.setdefault(entry, data)
                            continue
                        pack.writestr(entry, data)
                        seen.add(entry)
                        counts[group] += 1
            for entry, data in small_skills.items():
                if entry not in seen:
                    pack.writestr(entry, data)
                    seen.add(entry)
                    counts['skill'] += 1
        if not counts['large'] or not counts['small']:
            raise ValueError('No vehicle previews found')
        with ZipFile(staging) as check:
            bad = check.testzip()
            if bad:
                raise ValueError('CRC failure: ' + bad)
        os.replace(staging, output)
    finally:
        if staging.exists():
            staging.unlink()
    print(', '.join('%s=%d' % item for item in sorted(counts.items())))
    print('%s: %d PNG, %.1f MiB' % (output, len(seen), output.stat().st_size / 2**20))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--game', type=Path, default=Path('C:/Games/Tanki'))
    parser.add_argument('--output', type=Path, default=Path('dist/clan-art.zip'))
    args = parser.parse_args()
    export(args.game, args.output)
