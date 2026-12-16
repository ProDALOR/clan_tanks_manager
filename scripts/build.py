import os
import re
import sys
import struct
import zlib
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
def panel_movie():
    # Scaleform loads the child named "main". Link our Haxe class to a one-frame
    # sprite instead of running the standalone Haxe application bootstrap.
    with open('dist/ctm-roster.swf', 'rb') as f:
        swf = f.read()
    if swf[:3] != 'CWS':
        raise ValueError('Expected compressed Haxe SWF')
    raw = zlib.decompress(swf[8:])
    start = 4 + (5 + 4*(ord(raw[0]) >> 3) + 7)//8
    pos = start
    def tag(code, body):
        return struct.pack('<HI', (code<<6)|63, len(body)) + body
    frame = tag(1, '') + tag(0, '')
    output = [raw[:start]]
    linked = False
    while pos < len(raw):
        header, = struct.unpack_from('<H', raw, pos)
        pos += 2
        code, size = header>>6, header&63
        if size == 63:
            size, = struct.unpack_from('<I', raw, pos)
            pos += 4
        data = raw[pos:pos+size]
        pos += size
        if code == 76:
            if linked or data[:4] != struct.pack('<HH', 1, 0):
                raise ValueError('Unexpected Haxe symbol table')
            output.append(tag(39, struct.pack('<HH', 1, 1) + frame))
            output.append(tag(76, struct.pack('<HH', 1, 1) + 'CtmRoster\0'))
            output.append(tag(26, struct.pack('<BHHB', 0x26, 1, 1, 0) + 'main\0'))
            linked = True
        else:
            output.append(tag(code, data))
    if not linked or not all(v in raw for v in ('as_setPanel','ctmAction','AbstractWindowView')):
        raise ValueError('Recompile client/scaleform/build.hxml with Haxe')
    body = ''.join(output)
    return swf[:4] + struct.pack('<I', len(body)+8) + zlib.compress(body, 9)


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
        py_compile.compile('client/ctm_roster.py', path, 'ctm_roster.py', doraise=True)
        out.write(path, 'res/scripts/client/gui/mods/ctm_roster.pyc')
        out.writestr('res/gui/flash/ctmRoster.swf', panel_movie())
        for label in sorted(os.listdir('client/tooltip')):
            if label.endswith('.png'):
                out.write('client/tooltip/' + label, 'res/gui/maps/ctm/' + label)
finally:
    os.unlink(path)
    if os.path.exists(path + ".py"):
        os.unlink(path + ".py")
