import struct, glob, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sdb_tool import parse_sdb, build_sdb
from tlzc import tlzc_decompress
from translations import ENG

def parse_header(d):
    vals = struct.unpack('>8I', d[8:40])
    file_off = 0x18 + vals[4]
    files = []
    for i in range(vals[5]):
        e = file_off + i*40
        ln, cln, off = struct.unpack('>QQQ', d[e:e+24])
        h = struct.unpack('>I', d[e+24:e+28])[0]
        ext = d[e+28:e+38].split(b'\x00')[0].decode('ascii','replace')
        files.append({'idx': i, 'hash': h, 'len': ln, 'clen': cln, 'off': off, 'ext': ext, 'hdr_off': e})
    return files

missing = set()
for hdr_path in sorted(glob.glob('decrypted/*/1*/FILEHEADER')):
    pack, sub = hdr_path.split('/')[1], hdr_path.split('/')[2]
    hdr = bytearray(open(hdr_path,'rb').read())
    tldat = bytearray(open(os.path.join(os.path.dirname(hdr_path),'TLFILE'),'rb').read())
    files = parse_header(bytes(hdr))
    patched = 0
    for f in files:
        if f['ext'] != 'SDBJPN': continue
        raw = bytes(tldat[f['off']:f['off']+f['clen']])
        data = tlzc_decompress(raw) if f['clen'] != f['len'] else raw
        pairs = parse_sdb(data)
        new_pairs = []
        for k, v in pairs:
            if k in ENG: new_pairs.append((k, ENG[k]))
            else:
                if v: missing.add(k)
                new_pairs.append((k, v))
        merged = build_sdb(new_pairs)
        assert parse_sdb(merged) == new_pairs
        new_off = len(tldat)
        tldat += merged
        e = f['hdr_off']
        hdr[e:e+24] = struct.pack('>QQQ', len(merged), len(merged), new_off)
        patched += 1
    dest = os.path.join('final', pack, sub)
    os.makedirs(dest, exist_ok=True)
    open(os.path.join(dest,'FILEHEADER.EDAT'),'wb').write(bytes(hdr))
    open(os.path.join(dest,'TLFILE.EDAT'),'wb').write(bytes(tldat))
    print(pack, sub, 'patched SDBJPN members:', patched)
print('keys left in Japanese (should be none):', missing if missing else 'NONE')
