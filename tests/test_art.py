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
    binary = Path(binary).resolve()
    for mode in ('absent', 'automatic', 'explicit', 'missing'):
        check_mode(binary, mode)


def check_mode(binary, mode):
    with tempfile.TemporaryDirectory() as tmp:
        pack = Path(tmp) / 'clan-art.zip'
        env = dict(os.environ, CLAN_PORT='0', CLAN_BIND='127.0.0.1', CLAN_DB=':memory:')
        env.pop('CLAN_ART_PACK', None)
        if mode in ('explicit', 'missing'):
            env['CLAN_ART_PACK'] = str(pack.with_name('custom.zip'))
        if mode == 'missing':
            fixture(pack)
            result = subprocess.run([binary], cwd=tmp, env=env, capture_output=True, timeout=5)
            assert result.returncode and b'Cannot open image pack' in result.stderr
            return
        if mode != 'absent':
            pack = Path(env.get('CLAN_ART_PACK', pack))
            fixture(pack)
            with ZipFile(pack, 'a') as archive:
                archive.writestr('large/fallback.png', pixel)
                archive.writestr('private/sample.png', pixel)
                archive.writestr('item/invalid.png', b'not a png')
                archive.writestr('item/bad.name.png', pixel)
        proc = subprocess.Popen([binary], cwd=tmp, env=env, stdout=subprocess.PIPE, text=True)
        try:
            url = proc.stdout.readline().strip().split()[-1]
            with urlopen(url + 'healthz', timeout=5) as response:
                assert response.status == 200
            names = [group + '/sample.png' for group in FOLDERS.values()] + ['small/fallback.png']
            missing = ['item/missing.png', 'large/hidden.png', 'private/sample.png',
                       'item/invalid.png', 'item/bad.name.png']
            if mode == 'absent':
                missing.extend(names)
                names = []
            for name in names:
                req = Request(url + 'art/' + name,
                              headers={'X-Forwarded-For': '127.0.0.1'})
                with urlopen(req, timeout=5) as response:
                    assert response.headers['Content-Type'] == 'image/png'
                    assert response.read() == pixel
            for name in missing:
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
