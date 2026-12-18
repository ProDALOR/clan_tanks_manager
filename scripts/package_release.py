from pathlib import Path
from archive_layout import archive_path
import os
import re
from zipfile import ZipFile, ZIP_DEFLATED

os.chdir(Path(__file__).resolve().parent.parent)
version = re.search(r'(?m)^version\s*=\s*"(\d+\.\d+\.\d+)"', Path('Cargo.toml').read_text()).group(1)
mod = f'clan.cards_{version}.mtmod'
archive = Path('dist') / ('ClanTanksManager-' + version + '.zip')
with ZipFile(Path('dist') / mod) as z:
    assert z.testzip() is None
    assert z.read('res/scripts/client/gui/mods/mod_clan_cards.pyc')[:4] == bytes.fromhex('03f30d0a')
with ZipFile(archive, 'w', ZIP_DEFLATED) as z:
    z.write(Path('dist') / mod, archive_path(mod))
    z.write(Path('dist') / mod, 'server/dist/' + mod)
    z.write('client/config.example.json', 'mods/configs/clan_cards.json')
    z.write('README.md')
    z.write('target/release/clan-cards.exe', 'server/clan-cards.exe')
    z.write('Start-ClanCards.cmd')
    z.write('Update-ClanCards.ps1')
    for name in ['index.html', 'app.js', 'style.css', 'hero.png']:
        z.write(Path('web') / name, 'server/web/' + name)
with ZipFile(archive) as z:
    assert z.testzip() is None
    print(z.namelist())
