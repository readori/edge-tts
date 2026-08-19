$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$DevKit = Join-Path $Root "DevKit"
$Venv = Join-Path $Root ".venv"
$Python = Join-Path $Venv "Scripts\python.exe"
$InputDir = Join-Path $Root "Input"
$OutputDir = Join-Path $Root "Output"
$WorkDir = Join-Path $Root "Work"
$LogDir = Join-Path $Root "Logs"
New-Item -ItemType Directory -Force -Path $InputDir,$OutputDir,$WorkDir,$LogDir | Out-Null

function Banner {
 Clear-Host
 Write-Host "============================================================" -ForegroundColor Cyan
 Write-Host " Readori TTS Voice Catalog - Windows One Click v1" -ForegroundColor Cyan
 Write-Host "============================================================" -ForegroundColor Cyan
 Write-Host " Root: $Root"
 Write-Host " CPU-only acoustic audit; default threads = 1" -ForegroundColor DarkGray
 Write-Host ""
}
function Clean-Path([string]$p) {
 if ($null -eq $p) { return "" }
 $p=$p.Trim(); if ($p.StartsWith('"') -and $p.EndsWith('"')) {$p=$p.Substring(1,$p.Length-2)}
 return $p
}
function Get-Py312 {
 try {
  $x = & py -3.12 -c "import sys;print(sys.executable)" 2>$null | Select-Object -First 1
  if ($LASTEXITCODE -eq 0 -and $x) { return $x }
 } catch {}
 $candidates=@(
  (Join-Path $env:LOCALAPPDATA 'Programs\Python\Python312\python.exe'),
  'C:\Program Files\Python312\python.exe'
 )
 foreach($c in $candidates){ if(Test-Path $c){ return $c } }
 return $null
}
function Ensure-Python {
 $p = Get-Py312
 if ($p) { return $p.Trim() }
 Write-Host "[INFO] Python 3.12 x64 was not found." -ForegroundColor Yellow
 if (Get-Command winget.exe -ErrorAction SilentlyContinue) {
  Write-Host "[INFO] Installing Python 3.12 for current user with winget..." -ForegroundColor Yellow
  & winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
  $env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')
  $p = Get-Py312
  if ($p) { return $p.Trim() }
 }
 throw "Python 3.12 x64 is required. Install it, then run 00_START_HERE.bat again."
}
function Ensure-Environment {
 if (-not (Test-Path $Python)) {
  $base = Ensure-Python
  Write-Host "[1/3] Creating virtual environment..." -ForegroundColor Cyan
  & $base -m venv $Venv
 }
 Write-Host "[2/3] Updating pip..." -ForegroundColor Cyan
 & $Python -m pip install --upgrade pip setuptools wheel
 Write-Host "[3/3] Installing Readori audit dependencies..." -ForegroundColor Cyan
 & $Python -m pip install -r (Join-Path $Root 'requirements-win.txt')
 & $Python -c "import sherpa_onnx,numpy,soundfile,pyloudnorm,sys; print('Python:',sys.version.split()[0]); print('sherpa_onnx:',getattr(sherpa_onnx,'__version__','installed')); print('Dependencies: PASS')"
 Write-Host "Environment ready." -ForegroundColor Green
}
function Need-Environment { if (-not (Test-Path $Python)) { Ensure-Environment } }
function Ask-File([string]$msg) {
 $p=Clean-Path (Read-Host $msg)
 if (-not (Test-Path $p -PathType Leaf)) { throw "File not found: $p" }
 return (Resolve-Path $p).Path
}
function Validate-Pack([string]$zip) {
 Need-Environment
 & $Python (Join-Path $Root 'validate-readori-pack-win.py') --input $zip
 if ($LASTEXITCODE -ne 0) { throw "Validation failed: $zip" }
}
function Audit-Pack([string]$zip,[bool]$keepWavs=$false) {
 Need-Environment
 Validate-Pack $zip
 $base=[IO.Path]::GetFileNameWithoutExtension($zip)
 $auditDir=Join-Path $OutputDir ($base + '_Audit')
 if (Test-Path $auditDir) { Remove-Item -Recurse -Force $auditDir }
 $args=@((Join-Path $DevKit 'readori-tts-voice-audit-v13.py'),'--input',$zip,'--output-dir',$auditDir,'--threads','1')
 if ($keepWavs) { $args += '--keep-wavs' }
 Write-Host "[AUDIT] $base" -ForegroundColor Cyan
 & $Python @args
 if ($LASTEXITCODE -ne 0) { throw "Acoustic audit failed: $base" }
 return $auditDir
}
function Repack-Pack([string]$zip,[string]$catalog) {
 Need-Environment
 $base=[IO.Path]::GetFileNameWithoutExtension($zip)
 $out=Join-Path $OutputDir ($base + '-Audited.zip')
 & $Python (Join-Path $Root 'repack-audited-catalog.py') --input $zip --catalog $catalog --output $out
 if ($LASTEXITCODE -ne 0) { throw "Repack failed: $base" }
 Validate-Pack $out
 return $out
}
function Full-Audit([string]$zip,[bool]$keepWavs=$false) {
 $auditDir=Audit-Pack $zip $keepWavs
 $cat=Join-Path $auditDir 'readori-voices.audited.json'
 if (-not (Test-Path $cat)) { throw "Audited catalog was not generated: $cat" }
 $out=Repack-Pack $zip $cat
 Write-Host ""; Write-Host "DONE: $out" -ForegroundColor Green
}
function Auto-Preset([string]$name) {
 $n=$name.ToLowerInvariant()
 if ($n -match 'aishell') { return 'aishell3' }
 if ($n -match 'kokoro') { return 'kokoroint8' }
 if ($n -match 'melo') { return 'melo-zh-en' }
 if ($n -match 'canton|yue') { return 'cantonese' }
 if ($n -match 'piper') { return 'piper-zh' }
 return $null
}
function Build-Pack {
 Need-Environment
 $src=Ask-File 'Drag upstream model .zip/.tar/.tar.bz2 here, then Enter'
 $preset=Read-Host 'Preset [aishell3 / kokoroint8 / melo-zh-en / cantonese / piper-zh / auto]'
 if ([string]::IsNullOrWhiteSpace($preset) -or $preset -eq 'auto') { $preset=Auto-Preset ([IO.Path]::GetFileName($src)) }
 $catRaw=Clean-Path (Read-Host 'Optional readori-voices.json path (Enter to skip)')
 $out=Join-Path $OutputDir ('Readori-' + [IO.Path]::GetFileNameWithoutExtension($src) + '.zip')
 $a=@((Join-Path $DevKit 'build-readori-offline-tts-pack-v13.py'),'--input',$src,'--output',$out)
 if ($preset) {
  $a+=@('--preset',$preset)
 } else {
  Write-Host '[INFO] Unknown/custom model: please provide the runtime facts.' -ForegroundColor Yellow
  $mt=Read-Host 'Model type [vits/kokoro]'
  $sc=Read-Host 'speakerCount'
  $ds=Read-Host 'defaultSpeaker [0]'; if([string]::IsNullOrWhiteSpace($ds)){$ds='0'}
  $la=Read-Host 'language, e.g. zh-CN,en-US (optional)'
  $a+=@('--model-type',$mt,'--speaker-count',$sc,'--default-speaker',$ds)
  if($la){$a+=@('--language',$la)}
 }
 if ($catRaw) {$a+=@('--voice-catalog',$catRaw)}
 & $Python @a
 if ($LASTEXITCODE -ne 0) { throw 'Builder failed.' }
 Validate-Pack $out
 Write-Host "DONE: $out" -ForegroundColor Green
}
function Init-Catalog {
 Need-Environment
 $count=Read-Host 'speakerCount (e.g. 174)'; $def=Read-Host 'defaultSpeaker (e.g. 0)'; $id=Read-Host 'catalogId (e.g. my-model-v1)'; $lang=Read-Host 'language (e.g. zh-CN,en-US; optional)'
 $speaker=Clean-Path (Read-Host 'Optional speakers.txt path (Enter to skip)')
 $out=Join-Path $OutputDir ($id + '-readori-voices.json')
 $a=@((Join-Path $DevKit 'init-readori-voice-catalog-v13.py'),'--speaker-count',$count,'--default-speaker',$def,'--catalog-id',$id,'--output',$out)
 if ($lang) {$a+=@('--language',$lang)}; if ($speaker) {$a+=@('--speaker-file',$speaker)}
 & $Python @a
 if ($LASTEXITCODE -ne 0) { throw 'Catalog initialization failed.' }
 Write-Host "DONE: $out" -ForegroundColor Green
}
function Batch-FullAudit {
 Need-Environment
 $zips=Get-ChildItem -Path $InputDir -Filter '*.zip' -File
 if (-not $zips) { throw "No ZIP found. Put Readori model ZIPs in: $InputDir" }
 Write-Host "Found $($zips.Count) ZIP(s). Full audit will run sequentially with threads=1." -ForegroundColor Cyan
 $ok=@(); $bad=@()
 foreach($z in $zips) {
  try { Full-Audit $z.FullName $false; $ok += $z.Name }
  catch { Write-Host "FAILED $($z.Name): $($_.Exception.Message)" -ForegroundColor Red; $bad += $z.Name }
 }
 Write-Host ""; Write-Host "Batch completed. PASS=$($ok.Count) FAIL=$($bad.Count)" -ForegroundColor Cyan
 if($bad.Count){ Write-Host ('Failed: '+($bad -join ', ')) -ForegroundColor Yellow }
}

while ($true) {
 Banner
 Write-Host '[1] One-click setup / repair environment'
 Write-Host '[2] ONE-CLICK: audit + repack ONE existing Readori model ZIP'
 Write-Host '[3] ONE-CLICK: audit + repack ALL ZIPs in Input folder'
 Write-Host '[4] Validate a Readori model ZIP'
 Write-Host '[5] Build Readori package from upstream model archive'
 Write-Host '[6] Create generic readori-voices.json for a future model'
 Write-Host '[7] Acoustic audit only (JSON output, no repack)'
 Write-Host '[8] Repack an audited JSON into original ZIP'
 Write-Host '[9] Open Input / Output folders'
 Write-Host '[0] Exit'
 Write-Host ''
 $choice=Read-Host 'Choose'
 try {
  switch($choice) {
   '1' { Ensure-Environment }
   '2' { $z=Ask-File 'Drag a Readori model ZIP here, then Enter'; Full-Audit $z $false }
   '3' { Batch-FullAudit }
   '4' { $z=Ask-File 'Drag a Readori model ZIP here, then Enter'; Validate-Pack $z }
   '5' { Build-Pack }
   '6' { Init-Catalog }
   '7' { $z=Ask-File 'Drag a Readori model ZIP here, then Enter'; $keep=((Read-Host 'Keep every WAV? y/N') -match '^[Yy]'); Audit-Pack $z $keep | Out-Null }
   '8' { $z=Ask-File 'Original Readori ZIP'; $c=Ask-File 'readori-voices.audited.json'; Repack-Pack $z $c | Out-Null }
   '9' { Start-Process explorer.exe $InputDir; Start-Process explorer.exe $OutputDir }
   '0' { exit 0 }
   default { Write-Host 'Invalid choice.' -ForegroundColor Yellow }
  }
 } catch { Write-Host "ERROR: $($_.Exception.Message)" -ForegroundColor Red }
 Write-Host ''; Read-Host 'Press Enter to return to menu' | Out-Null
}
