"""Exercise the image pack with synthetic data only. No game installation needed."""
import base64
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'scripts'))
from export_art import FOLDERS, export

pixel = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=')


def fixture(path):
    with tempfile.TemporaryDirectory() as tmp:
        game = Path(tmp)
        packages = game / 'res/packages'
        packages.mkdir(parents=True)
        for part in (1, 2):
            with ZipFile(packages / f'gui-part{part}.pkg', 'w') as archive:
                for i, folder in enumerate(FOLDERS):
                    if i % 2 == part - 1:
                        archive.writestr(folder + '/sample.png', pixel)
                archive.writestr('gui/maps/shop/vehicles/600x450/../hidden.png', pixel)
                archive.writestr('unrelated.png', pixel)
                archive.writestr('mods/configs/clan_cards.json', '{}')
        export(game, path)
        with ZipFile(path) as pack:
            assert set(pack.namelist()) == {group + '/sample.png' for group in FOLDERS.values()}


def check(binary):
    with tempfile.TemporaryDirectory() as tmp:
        pack = Path(tmp) / 'clan-art.zip'
        fixture(pack)
        env = dict(os.environ, CLAN_PORT='0', CLAN_ART_PACK=str(pack), TANKI_DIR=tmp,
                   CLAN_BIND='127.0.0.1', CLAN_DB=':memory:')
        proc = subprocess.Popen([binary], env=env, stdout=subprocess.PIPE, text=True)
        try:
            url = proc.stdout.readline().strip().split()[-1]
            for group in FOLDERS.values():
                req = Request(url + 'art/' + group + '/sample.png',
                              headers={'X-Forwarded-For': '127.0.0.1'})
                with urlopen(req, timeout=5) as response:
                    assert response.headers['Content-Type'] == 'image/png'
                    assert response.read() == pixel
            for name in ['item/missing.png', 'large/hidden.png', 'private/sample.png']:
                try:
                    urlopen(url + 'art/' + name, timeout=5)
                except HTTPError as error:
                    assert error.code == 404
                else:
                    raise AssertionError(name)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == '__main__':
    if sys.argv[1] == '--fixture':
        fixture(Path(sys.argv[2]))
    else:
        check(sys.argv[1])
