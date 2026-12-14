# TOX2 English patch - applier
# Copies your pristine backup pair, appends english-blob.bin to the
# TLDAT, and patches every SDBJPN header entry to point at the merged
# English file stored RAW (Length == CompressedLength).
#
# Usage (from the folder holding english-blob.bin + english-manifest.csv):
#   .\apply_patch.ps1 -BackupDir <folder with pristine FILEHEADER.TOFHDB + TLFILE.TLDAT>
# Optional: -PatchDir <folder with blob+manifest>  (default: current folder)
#           -OutDir   <where final-pair is written> (default: .\final-pair)
param(
  [Parameter(Mandatory = $true)][string]$BackupDir,
  [string]$PatchDir = '.',
  [string]$OutDir   = '.\final-pair'
)
$ErrorActionPreference = 'Stop'
foreach ($f in 'FILEHEADER.TOFHDB','TLFILE.TLDAT') {
  if (-not (Test-Path "$BackupDir\$f")) { throw "missing $BackupDir\$f - point -BackupDir at your pristine backup pair" }
}
foreach ($f in 'english-blob.bin','english-manifest.csv') {
  if (-not (Test-Path "$PatchDir\$f")) { throw "missing $PatchDir\$f - run merge_all.py first, or pass -PatchDir" }
}
New-Item -ItemType Directory $OutDir -Force | Out-Null
Copy-Item "$BackupDir\FILEHEADER.TOFHDB","$BackupDir\TLFILE.TLDAT" $OutDir -Force
$dat = "$OutDir\TLFILE.TLDAT"; $hdr = "$OutDir\FILEHEADER.TOFHDB"
$blob = [IO.File]::ReadAllBytes("$PatchDir\english-blob.bin")
$base = (Get-Item $dat).Length
$fs = [IO.File]::OpenWrite($dat); $fs.Seek(0,'End') | Out-Null
$fs.Write($blob,0,$blob.Length); $fs.Close()
function BE64($v){ $b=[BitConverter]::GetBytes([uint64]$v); [Array]::Reverse($b); $b }
$hs = [IO.File]::Open($hdr,'Open','ReadWrite'); $n = 0
foreach($r in (Get-Content "$PatchDir\english-manifest.csv")){
  if (-not $r.Trim()) { continue }
  $p = $r -split ','
  $hs.Seek([int64]$p[0],'Begin') | Out-Null
  $x = BE64 ([int64]$p[1]); $hs.Write($x,0,8); $hs.Write($x,0,8)
  $x = BE64 ($base + [int64]$p[2]); $hs.Write($x,0,8); $n++
}
$hs.Close()
"final-pair ready: $n entries -> copy FILEHEADER.TOFHDB + TLFILE.TLDAT into your tox2 install USRDIR and boot."
