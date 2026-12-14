#!/usr/bin/env python3
"""TOX2 full English text build.
Merges every JP SDBJPN with its NA SDBENG twin (paired via the JP
SDBENG skeleton bridge + key overlap), falls back to a global
key->English map, rebuilds each SDB, concatenates them into one
blob, and emits a manifest for the PowerShell patcher.
"""
import os, struct, sys, json
from collections import Counter, defaultdict

import argparse
_ap = argparse.ArgumentParser(description='Merge NA English text into JP Tales of Xillia 2 SDB files.')
_ap.add_argument('--jpn', required=True, help='folder of JP .SDBJPN files (tltool unpack of JP disc)')
_ap.add_argument('--jpeng', required=True, help='folder of JP .SDBENG skeleton files (same unpack)')
_ap.add_argument('--eng', required=True, help='folder of NA .SDBENG files (tltool unpack of NA disc)')
_ap.add_argument('--header', required=True, help='JP FILEHEADER.TOFHDB (from your backup of the install pair)')
_ap.add_argument('--out', default='.', help='output folder for english-blob.bin + english-manifest.csv')
_a = _ap.parse_args()
JPN_DIR, JPENG_DIR, ENG_DIR, HEADER = _a.jpn, _a.jpeng, _a.eng, _a.header
BASE = _a.out

# ---------- SDB parse / rebuild (format cracked Dec 14) ----------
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

def read_cstr(data, pos):
    end = data.index(b'\x00', pos)
    return data[pos:end].decode('utf-8')

def build_sdb(pairs):
    """pairs: list of (key, value-or-None). Rebuild with self-relative ptrs."""
    count = len(pairs)
    table_end = 8 + count * 8
    blob = bytearray()
    ptrs = []
    for i, (key, val) in enumerate(pairs):
        field_off = 8 + i * 8
        kpos = table_end + len(blob)
        kb = key.encode('utf-8') + b'\x00'
        blob += kb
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

def load_dir(d, ext):
    out = {}
    for f in sorted(os.listdir(d)):
        if f.upper().endswith(ext):
            name = f.lstrip('$')[:8].upper()  # $XXXXXXXX from TLTool unpack
            with open(os.path.join(d, f), 'rb') as fh:
                out[name] = parse_sdb(fh.read())
    return out

print('parsing...')
jpn = load_dir(JPN_DIR, '.SDBJPN')
jpeng = load_dir(JPENG_DIR, '.SDBENG')
eng = load_dir(ENG_DIR, '.SDBENG')
print(f'jpn={len(jpn)} jpeng={len(jpeng)} eng={len(eng)}')

# ---------- global English map ----------
global_map = {}
collisions = 0
for name, entries in eng.items():
    for k, v in entries:
        if v is None or v == '':
            continue
        if k in global_map and global_map[k] != v:
            collisions += 1
        else:
            global_map[k] = v
print(f'global map: {len(global_map)} keys, {collisions} conflicting duplicates')

# ---------- pairing: JP JPN -> JP ENG skeleton (key overlap) -> NA ENG by name ----------
jpeng_keys = {n: set(k for k, _ in e) for n, e in jpeng.items()}
# inverted index: key -> jpeng names containing it
inv = defaultdict(list)
for n, ks in jpeng_keys.items():
    for k in ks:
        inv[k].append(n)

pairs = {}
pair_scores = {}
for n, entries in jpn.items():
    keys = [k for k, _ in entries]
    score = Counter()
    for k in keys:
        for cand in inv.get(k, ()):  # noqa
            score[cand] += 1
    if score:
        best, cnt = score.most_common(1)[0]
        pairs[n] = best
        pair_scores[n] = (cnt, len(keys))
    else:
        pairs[n] = None
        pair_scores[n] = (0, len(keys))

gt = pairs.get('05613E80')
print(f'GROUND TRUTH quest pair: 05613E80 -> {gt} (expect 0563FE17)')

# ---------- header: hash -> (entry header offset) ----------
hdr = open(HEADER, 'rb').read()
# TOFHDB header (big-endian, 32-bit): u64 creation time, then self-relative
# pointers - hash array pointer at +8 (value 32 -> array at byte 40),
# hash count at +12, file array pointer at +16.
hash_arr_off = 8 + struct.unpack('>I', hdr[8:12])[0]
hash_arr_len = struct.unpack('>I', hdr[12:16])[0]
file_arr_abs = 16 + struct.unpack('>I', hdr[16:20])[0]
assert hash_arr_off + hash_arr_len * 8 == file_arr_abs, 'unexpected TOFHDB layout'
hash2idx = {}
for i in range(hash_arr_len):
    h, idx = struct.unpack('>II', hdr[hash_arr_off + i * 8: hash_arr_off + i * 8 + 8])
    hash2idx[h] = idx

def entry_hdr_off(idx):
    return file_arr_abs + idx * 40

# verify target known: 05613E80 -> idx 210123, hdr off 10159528
ti = hash2idx.get(0x05613E80)
print(f'verify 05613E80: idx={ti} hdr_off={entry_hdr_off(ti) if ti is not None else None} (expect 210123 / 10159528)')

# ---------- merge ----------
blob = bytearray()
manifest = []
stats = Counter()
unpaired = []
missing_hdr = []
for n in sorted(jpn.keys()):
    entries = jpn[n]
    twin_name = pairs[n]
    twin = {}
    if twin_name and twin_name in eng:
        twin = {k: v for k, v in eng[twin_name] if v}
    elif twin_name:
        unpaired.append((n, twin_name))
    merged = []
    for k, v in entries:
        if k in twin:
            merged.append((k, twin[k])); stats['from_twin'] += 1
        elif k in global_map:
            merged.append((k, global_map[k])); stats['from_global'] += 1
        else:
            merged.append((k, v)); stats['kept_jp'] += 1
    data = build_sdb(merged)
    # round-trip check
    rt = parse_sdb(data)
    assert len(rt) == len(merged), f'roundtrip count {n}'
    for (k1, v1), (k2, v2) in zip(merged, rt):
        assert k1 == k2 and v1 == v2, f'roundtrip mismatch {n} {k1}'
    h = int(n, 16)
    if h not in hash2idx:
        missing_hdr.append(n)
        continue
    manifest.append({
        'name': n, 'hdr_off': entry_hdr_off(hash2idx[h]),
        'length': len(data), 'blob_pos': len(blob),
        'twin': twin_name, 'overlap': pair_scores[n][0], 'keys': pair_scores[n][1],
    })
    blob += data

os.makedirs(BASE, exist_ok=True)
with open(os.path.join(BASE, 'english-blob.bin'), 'wb') as f:
    f.write(blob)
with open(os.path.join(BASE, 'english-manifest.csv'), 'w') as f:
    for m in manifest:
        f.write(f"{m['hdr_off']},{m['length']},{m['blob_pos']}\n")
with open(os.path.join(BASE, 'manifest.json'), 'w') as f:
    json.dump(manifest, f, indent=1)

total = stats['from_twin'] + stats['from_global'] + stats['kept_jp']
print(f'manifest entries: {len(manifest)}  blob: {len(blob)} bytes')
print(f'values: twin={stats["from_twin"]} global={stats["from_global"]} kept_jp={stats["kept_jp"]} '
      f'-> English {100*(stats["from_twin"]+stats["from_global"])/total:.1f}%')
print(f'unpaired (twin name not in NA set): {len(unpaired)} {unpaired[:5]}')
print(f'missing from header hash array: {len(missing_hdr)} {missing_hdr[:5]}')
low = [m for m in manifest if m['keys'] > 0 and m['overlap'] / m['keys'] < 0.5]
print(f'low-overlap pairs (<50% keys): {len(low)}', [(m['name'], m['twin'], m['overlap'], m['keys']) for m in low[:10]])
