import struct, subprocess, tempfile, os, hmac, hashlib, sys

RAP_KEY = bytes.fromhex('869f7745c13fd890ccf29188e3cc3edf')
RAP_PBOX = [0x0C,0x03,0x06,0x04,0x01,0x0B,0x0F,0x08,0x02,0x07,0x00,0x05,0x0A,0x0E,0x0D,0x09]
RAP_E1 = bytes.fromhex('a93e1fd67c55a329b75fdda62a95c7a5')
RAP_E2 = bytes.fromhex('67d45da3296d006a4e7c537bf5538c74')
EDAT_KEY_1 = bytes.fromhex('4ca9c14b01c95309969bec68aa0bc081')

def openssl_aes(mode, key, data, iv=None):
    # mode: 'enc' or 'dec' for aes-128-ecb/cbc via openssl
    cipher = 'aes-128-ecb' if iv is None else 'aes-128-cbc'
    args = ['openssl','enc','-aes-128-ecb' if iv is None else '-aes-128-cbc','-K',key.hex(),'-nopad']
    if mode == 'dec': args.append('-d')
    if iv is not None: args += ['-iv', iv.hex()]
    r = subprocess.run(args, input=data, capture_output=True)
    if r.returncode != 0: raise RuntimeError(r.stderr.decode())
    return r.stdout

def aes_ecb_enc(key, data): return openssl_aes('enc', key, data)
def aes_ecb_dec(key, data): return openssl_aes('dec', key, data)
def aes_cbc_enc(key, iv, data): return openssl_aes('enc', key, data, iv)
def aes_cbc_dec(key, iv, data): return openssl_aes('dec', key, data, iv)

def rap_to_rif(rap):
    key = bytearray(aes_cbc_dec(RAP_KEY, bytes(16), rap))
    for _ in range(5):
        for i in range(16):
            p = RAP_PBOX[i]; key[p] ^= RAP_E1[p]
        for i in range(15, 0, -1):
            p = RAP_PBOX[i]; pp = RAP_PBOX[i-1]; key[p] ^= key[pp]
        o = 0
        for i in range(16):
            p = RAP_PBOX[i]
            kc = (key[p] - o) & 0xFF
            ec2 = RAP_E2[p]
            if o == 1 and kc == 0xFF:
                key[p] = (kc - ec2) & 0xFF
            else:
                o = 1 if kc < ec2 else 0
                key[p] = (kc - ec2) & 0xFF
    return bytes(key)

def decrypt_edat(path, crypt_key):
    d = open(path,'rb').read()
    assert d[0:4] == b'NPD\x00', 'not NPD'
    version, license_, typ = struct.unpack('>iii', d[4:16])
    content_id = d[16:64].split(b'\x00')[0].decode()
    digest = d[64:80]; dev_hash = d[96:112]
    flags, block_size, file_size = struct.unpack('>iIQ', d[0x80:0x90])
    assert flags & 0x20 and flags & 0x10 and flags & 0x08 and not (flags & 1), f'unhandled flags 0x{flags:x}'
    total_blocks = (file_size + block_size - 1) // block_size
    out = bytearray()
    for b in range(total_blocks):
        meta_off = 0x100 + b * (0x20 + block_size)
        meta = d[meta_off:meta_off+0x20]
        hash_result = bytearray(meta[0:0x14])
        for j in range(0x10): hash_result[j] = meta[j] ^ meta[j+0x10]
        length = block_size if b < total_blocks-1 else (file_size % block_size or block_size)
        pad = (length + 0xF) & ~0xF
        enc = d[meta_off+0x20:meta_off+0x20+pad]
        # block key chain
        bkey = dev_hash[0:12] + struct.pack('>i', b)
        key_result = aes_ecb_enc(crypt_key, bkey)
        hash_pre = aes_ecb_enc(crypt_key, key_result)
        # ENCRYPTED_KEY flag: finalize key and hash via EDAT_KEY_1 CBC decrypt, zero IV
        key_final = aes_cbc_dec(EDAT_KEY_1, bytes(16), key_result)
        hash_final = aes_cbc_dec(EDAT_KEY_1, bytes(16), hash_pre) + b'\x00'*4
        # verify HMAC-SHA1 over encrypted data
        hm = hmac.new(hash_final, enc, hashlib.sha1).digest()
        assert hm == bytes(hash_result), f'block {b}: HMAC mismatch'
        dec = aes_cbc_dec(key_final, digest, enc)
        out += dec[:length]
    assert len(out) == file_size
    return bytes(out), content_id

if __name__ == '__main__':
    pkg_dir, out_dir = sys.argv[1], sys.argv[2]
    import glob
    rap = glob.glob(os.path.join(pkg_dir,'..','extract','*','*.rap'))
    # find this pack's rap by matching folder name
    pack = os.path.basename(pkg_dir.rstrip('/'))
    rap_path = os.path.join(os.path.dirname(os.path.dirname(pkg_dir.rstrip('/'))), 'extract', pack, f'JP0700-BLJS10188_00-{pack}.rap')
    klic = rap_to_rif(open(rap_path,'rb').read())
    print(pack, 'klic:', klic.hex())
    os.makedirs(out_dir, exist_ok=True)
    for edat in sorted(glob.glob(os.path.join(pkg_dir,'USRDIR','*','*.EDAT'))):
        data, cid = decrypt_edat(edat, klic)
        sub = os.path.basename(os.path.dirname(edat))
        dest = os.path.join(out_dir, sub, os.path.basename(edat)[:-5])
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest,'wb').write(data)
        print('  decrypted', sub, os.path.basename(edat), len(data))
