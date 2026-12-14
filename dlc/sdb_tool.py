import struct
def read_cstr(data, pos):
    end = data.index(b'\x00', pos)
    return data[pos:end].decode('utf-8')
def parse_sdb(data):
    assert struct.unpack('>I', data[0:4])[0] == 8, 'bad magic'
    count = struct.unpack('>I', data[4:8])[0]
    entries = []
    for i in range(count):
        base = 8 + i * 8
        kp, vp = struct.unpack('>II', data[base:base + 8])
        kpos = base + kp if kp else None
        vpos = (base + 4) + vp if vp else None
        key = read_cstr(data, kpos) if kpos is not None else ''
        val = read_cstr(data, vpos) if vpos is not None else None
        entries.append((key, val))
    return entries
def build_sdb(pairs):
    count = len(pairs)
    table_end = 8 + count * 8
    blob = bytearray()
    ptrs = []
    for i, (key, val) in enumerate(pairs):
        field_off = 8 + i * 8
        kpos = table_end + len(blob)
        blob += key.encode('utf-8') + b'\x00'
        if val is None:
            ptrs.append((kpos - field_off, 0))
        else:
            vpos = table_end + len(blob)
            blob += val.encode('utf-8') + b'\x00'
            ptrs.append((kpos - field_off, vpos - (field_off + 4)))
    out = bytearray()
    out += struct.pack('>II', 8, count)
    for kp, vp in ptrs:
        out += struct.pack('>II', kp, vp)
    out += blob
    return bytes(out)
