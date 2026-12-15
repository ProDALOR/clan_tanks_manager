import os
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
fd, path = tempfile.mkstemp()
os.close(fd)
try:
    py_compile.compile('client/' + name + '.py', path, name + '.py', doraise=True)
    with zipfile.ZipFile('dist/clan.cards_0.6.3.mtmod', 'w', zipfile.ZIP_STORED) as out:
        out.writestr('meta.xml', '<root><id>clan.cards</id><version>0.6.3</version><name>Clan Cards</name><description>Clan room vehicle cards</description></root>')
        out.write(path, 'res/scripts/client/gui/mods/' + name + '.pyc')
finally:
    os.unlink(path)
