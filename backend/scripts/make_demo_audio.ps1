<#
  Generates the "recorded audio" demo clips with Windows' built-in speech
  synthesiser (System.Speech, no download, no account).

  Output: backend/data/demo_audio/<scenario>.wav  (16 kHz, 16-bit, mono PCM —
  exactly the G2 microphone format), one clip per scenario with each line
  placed at its scripted time. These clips are streamed through the real
  speech recogniser in "demo_audio" mode; nothing in them is pre-transcribed.

  Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File backend/scripts/make_demo_audio.ps1
#>
param([string]$Scenario = "all")

Add-Type -AssemblyName System.Speech
$root = Split-Path -Parent $PSScriptRoot
$scripts = Get-Content -Raw -Encoding UTF8 (Join-Path $root "courtcue/samples/demo_scripts.json") | ConvertFrom-Json
$outDir = Join-Path $root "data/demo_audio"
New-Item -ItemType Directory -Force $outDir | Out-Null
$tmp = Join-Path ([System.IO.Path]::GetTempPath()) "courtcue_tts"
New-Item -ItemType Directory -Force $tmp | Out-Null

$fmt = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$voices = $synth.GetInstalledVoices() | Where-Object { $_.Enabled } | ForEach-Object { $_.VoiceInfo.Name }

function Read-PcmData([string]$path) {
  $bytes = [System.IO.File]::ReadAllBytes($path)
  # Find the "data" chunk of the RIFF file.
  for ($i = 12; $i -lt $bytes.Length - 8; ) {
    $id = [System.Text.Encoding]::ASCII.GetString($bytes, $i, 4)
    $size = [BitConverter]::ToInt32($bytes, $i + 4)
    if ($id -eq "data") { return $bytes[($i + 8)..($i + 7 + $size)] }
    $i += 8 + $size
  }
  throw "No data chunk in $path"
}

function Write-Wav([string]$path, [byte[]]$pcm) {
  $fs = [System.IO.File]::Create($path)
  $bw = New-Object System.IO.BinaryWriter($fs)
  $bw.Write([System.Text.Encoding]::ASCII.GetBytes("RIFF")); $bw.Write([int](36 + $pcm.Length))
  $bw.Write([System.Text.Encoding]::ASCII.GetBytes("WAVEfmt ")); $bw.Write([int]16); $bw.Write([int16]1); $bw.Write([int16]1)
  $bw.Write([int]16000); $bw.Write([int]32000); $bw.Write([int16]2); $bw.Write([int16]16)
  $bw.Write([System.Text.Encoding]::ASCII.GetBytes("data")); $bw.Write([int]$pcm.Length); $bw.Write($pcm)
  $bw.Close(); $fs.Close()
}

foreach ($name in $scripts.PSObject.Properties.Name) {
  if ($name -like "_*") { continue }
  if ($Scenario -ne "all" -and $Scenario -ne $name) { continue }
  $lines = $scripts.$name.lines
  $last = $lines[-1]
  $total = [int](($last.at + 8) * 32000)
  $mix = New-Object byte[] $total
  $n = 0
  foreach ($line in $lines) {
    # Two voices when available, so speaker turns are audible.
    if ($voices.Count -gt 1) {
      if ($line.role -eq "self") { $synth.SelectVoice($voices[1]) } else { $synth.SelectVoice($voices[0]) }
    }
    $clip = Join-Path $tmp "$name-$n.wav"
    $synth.SetOutputToWaveFile($clip, $fmt)
    $synth.Speak($line.text)
    $synth.SetOutputToNull()
    $pcm = Read-PcmData $clip
    $offset = [int]($line.at * 32000)
    $offset -= $offset % 2
    $len = [Math]::Min($pcm.Length, $total - $offset)
    [Array]::Copy($pcm, 0, $mix, $offset, $len)
    $n++
  }
  $out = Join-Path $outDir "$name.wav"
  Write-Wav $out $mix
  Write-Host "Wrote $out ($([Math]::Round($total / 32000, 1)) s, $n lines)"
}
$synth.Dispose()
