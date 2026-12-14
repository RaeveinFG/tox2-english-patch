import struct, subprocess, sys, os, tempfile

PKG_KEY = bytes.fromhex('2e7b71d7c9c9a14ea3221f188828b8f8')

def be16(b,o): return struct.unpack('>H', b[o:o+2])[0]
def be32(b,o): return struct.unpack('>I', b[o:o+4])[0]
def be64(b,o): return struct.unpack('>Q', b[o:o+8])[0]

def decrypt_ctr(data, key, iv):
    with tempfile.NamedTemporaryFile(delete=False) as f:
        f.write(data); inp = f.name
    outp = inp + '.dec'
    subprocess.run(['openssl','enc','-d','-aes-128-ctr','-K',key.hex(),'-iv',iv.hex(),'-in',inp,'-out',outp], check=True)
    with open(outp,'rb') as f: dec = f.read()
    os.unlink(inp); os.unlink(outp)
    return dec

def extract(pkg_path, out_dir):
    with open(pkg_path,'rb') as f: pkg = f.read()
    assert pkg[0:4] == b'\x7fPKG', 'bad magic'
    rev = be16(pkg, 0x04)
    item_count = be32(pkg, 0x14)
    data_offset = be64(pkg, 0x20)
    data_size = be64(pkg, 0x28)
    content_id = pkg[0x30:0x60].split(b'\x00')[0].decode()
    riv = pkg[0x70:0x80]
    print(f'{content_id}: rev=0x{rev:04x} items={item_count} data_off={data_offset} data_size={data_size} pkg_size={len(pkg)}')
    assert data_offset + data_size <= len(pkg)
    dec = decrypt_ctr(pkg[data_offset:data_offset+data_size], PKG_KEY, riv)
    entries = []
    for i in range(item_count):
        e = i * 0x20
        name_off, name_size = be32(dec,e), be32(dec,e+4)
        foff, fsize = be64(dec,e+8), be64(dec,e+16)
        flags = be32(dec,e+24)
        name = dec[name_off:name_off+name_size].decode('utf-8','replace')
        entries.append((name, foff, fsize, flags))
    for name, foff, fsize, flags in entries:
        print(f'  type={flags>>24} size={fsize:>9}  {name}')
    os.makedirs(out_dir, exist_ok=True)
    names = [e[0] for e in entries]
    dirs = {n for n in names if any(m.startswith(n + '/') for m in names)}
    for name, foff, fsize, flags in entries:
        dest = os.path.join(out_dir, name)
        if name in dirs:
            os.makedirs(dest, exist_ok=True)
        else:
            d = os.path.dirname(dest)
            if d: os.makedirs(d, exist_ok=True)
            with open(dest,'wb') as f: f.write(dec[foff:foff+fsize])
    return content_id

if __name__ == '__main__':
    extract(sys.argv[1], sys.argv[2])
