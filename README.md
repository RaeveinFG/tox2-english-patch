# Tales of Xillia 2 — English Text Patch for TOX2-recomp

The TOX2 recompilation (by **yuias**) only supports the Japanese release
(BLJS10188), so the game ships with Japanese text only. This project moves
the official English text from the North American release (BLUS31397) into
the Japanese build — **English text, Japanese voices**, running natively.

**This repo contains tools only. No game data.** You must own both the
Japanese and North American PS3 releases and dump them yourself.

## Result

- All 1,013 string-database files (`.SDBJPN`) rebuilt with English values
- ~84% of strings in English (the remainder have no NA counterpart and
  stay Japanese)
- Menus, tutorials, dialogue, subtitles, quests — everything text
- Japanese voice acting untouched, on purpose

## How it works

PS3 Xillia 2 stores text in SDB string tables inside `TLFILE.TLDAT`.
The NA archive's `.SDBENG` files hold the same string keys as the JP
archive's `.SDBJPN` files. The merger pairs each JP file with its NA twin
(bridged through the JP disc's own `.SDBENG` key skeletons), replaces
values by key, and rebuilds each table.

The patched files are stored **raw** (`Length == CompressedLength`) and
appended to the end of `TLFILE.TLDAT`; only each entry's three header
fields are rewritten. Recompressing with off-the-shelf LZMA does *not*
work — the game's SPU decoder rejects streams that standard decoders
accept — and wholesale repacking breaks the archive header (1,103
entries are invisible to the hash table). The surgical append is the
route that boots.

## Requirements

- TOX2-recomp (yuias) built and booting from your own JP dump
- Your own NA (BLUS31397) dump, for the English donor files
- [TLTool](https://github.com/DaZombieKiller/TalesOfTools) (tested 1.91)
- Python 3

## Steps

1. Back up the recomp's installed `TLFILE.TLDAT` + `FILEHEADER.TOFHDB`
   (from `dev_hdd0/game/BLJS10188_INSTALL/USRDIR`). Keep them pristine —
   they are your undo button.
2. Unpack both archives with TLTool. PS3 Xillia 2 needs both flags:
   `tltool unpack <FILEHEADER.TOFHDB> <TLFILE.TLDAT> <out> --bit32 --big-endian`
3. Merge, pointing each flag at an unpack folder (the merger picks out
   the `.SDB*` files itself - no need to sort or zip anything):
   `python merge_all.py --jpn <jp unpack> --jpeng <jp unpack> --eng <na unpack> --header <JP FILEHEADER.TOFHDB> --out .`
   Produces `english-blob.bin` + `english-manifest.csv`. Sanity check in
   its output: `GROUND TRUTH quest pair: 05613E80 -> 0563FE17` and
   ~84% English.
4. Apply (PowerShell, from the folder with the blob + manifest):
   `.\apply_patch.ps1 -BackupDir <folder holding your pristine pair>`
   Writes `final-pair\FILEHEADER.TOFHDB` + `final-pair\TLFILE.TLDAT`.
5. Copy the resulting `final-pair` files over the install pair and boot.

## DLC

The JP DLC packs work too — including the JP-exclusive costume sets
(Code Geass / Madoka Magica collaborations) that the West never got.
The `dlc/` folder holds the full pipeline:

1. `pkg_extract.py` — extract a retail JP DLC `.pkg` (AES-128-CTR,
   standard PS3 PKG key; needs the `openssl` CLI).
2. `edat_decrypt.py` — decrypt the pack's `FILEHEADER.EDAT` /
   `TLFILE.EDAT` using the license key derived from **your own** `.rap`
   file (RPCS3-compatible NPD v4 implementation, HMAC-verified).
3. `build_dlc.py` — merge English strings into each DLC archive's
   `.SDBJPN` members (same raw-append surgical patch as the main game).
   DLC text is only 76 unique strings; the NA release never sold these
   packs, so `translations.py` carries a hand translation in official
   NA style.
4. Install in the **merged layout** the game actually reads:
   `dev_hdd0/game/BLJS10188/` holds one pack's `PARAM.SFO` at its root,
   and every pack's archives under `USRDIR/<archive-number>/`
   (`FILEHEADER.EDAT` + `TLFILE.EDAT`, decrypted). Costume items then
   appear in Items → Downloadable Content; use them to unlock the
   outfits under Fashion.

Verified in game with 12 packs / 14 archives, including the three
Madoka Magica sets.

## Not planned

- English voices — deliberately out of scope; the JP cast stays

## Credits

- **yuias** — TOX2-recomp
- **DaZombieKiller** — TLTool / TalesOfTools
- Patch by **RaeveinFG** & **Raven** — built live in one night, Dec 14, 2026
