import os
import re
import sys
import py_compile
import tempfile
import zipfile

if sys.version_info[:2] != (2, 7):
    sys.exit('Build with Python 2.7')
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if not os.path.isdir('dist'):
    os.makedirs('dist')
name = 'mod_clan_cards'
with open('Cargo.toml', 'rb') as manifest:
    version = re.search(r'(?m)^version\s*=\s*"(\d+\.\d+\.\d+)"', manifest.read()).group(1)
with open('client/' + name + '.py', 'rb') as source:
    if "VERSION = '%s'" % version not in source.read().splitlines():
        sys.exit('Client VERSION must match Cargo.toml')
fd, path = tempfile.mkstemp()
os.close(fd)
try:
    with open('client/' + name + '.py', 'rb') as src, open('client/progress.js', 'rb') as parser:
        code = src.read().replace("PROGRESSION_JS = None", "PROGRESSION_JS = " + repr(parser.read()))
    with open(path + '.py', 'wb') as script:
        script.write(code)
    py_compile.compile(path + '.py', path, name + '.py', doraise=True)
    with zipfile.ZipFile('dist/clan.cards_%s.mtmod' % version, 'w', zipfile.ZIP_STORED) as out:
        out.writestr('meta.xml', '<root><id>clan.cards</id><version>%s</version><name>Clan Tanks Manager</name><description>Clan room vehicle cards</description></root>' % version)
        out.write(path, 'res/scripts/client/gui/mods/' + name + '.pyc')
        for label in sorted(os.listdir('client/tooltip')):
            if label.endswith('.png'):
                out.write('client/tooltip/' + label, 'res/gui/maps/ctm/' + label)
finally:
    os.unlink(path)
    if os.path.exists(path + ".py"):
        os.unlink(path + ".py")
