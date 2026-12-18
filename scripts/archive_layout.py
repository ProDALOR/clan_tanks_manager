import json
import re
from pathlib import Path


def archive_path(filename):
    settings = Path(__file__).resolve().parents[1] / 'frontend/installer.json'
    version = json.loads(settings.read_text(encoding='utf-8'))['archiveGameVersion']
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){2,3}', version):
        raise ValueError('Invalid archiveGameVersion')
    return f'mods/{version}/{filename}'
