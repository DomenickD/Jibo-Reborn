param([switch]$Once)
$ErrorActionPreference='Stop'
$paths=@(
  "$env:USERPROFILE\.gemini\antigravity\brain\bd80e654-999f-48ab-b5db-0f9b4b051624\.system_generated\tasks\task-119.log",
  "$env:LOCALAPPDATA\Ollama\server.log"
)
$source=$paths | Where-Object {Test-Path -LiteralPath $_} | ForEach-Object {Get-Item -LiteralPath $_} | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if(!$source){throw 'No known Ollama log found.'}
function Show-JiboTurn([string]$line) {
  if($line -match '\[GIN\]\s+(\d{4}/\d\d/\d\d - \d\d:\d\d:\d\d)\s*\|\s*(\d{3})\s*\|\s*([\d.]+[a-zµ]+)\s*\|\s*192\.168\.1\.128\s*\|\s*POST\s+"(/api/chat|/v1/chat/completions)"'){
    '{0}   HTTP {1}   {2,14}   {3}' -f $Matches[1],$Matches[2],$Matches[3],$Matches[4]
  }
}
Write-Output "Reading $($source.Name) for Jibo at 192.168.1.128. Times are request completion times."
Write-Output 'HTTP 200 does not guarantee an answer was spoken. Reopen if Ollama restarts. A new launcher may log elsewhere.'
if($Once){
  Get-Content -LiteralPath $source.FullName -Tail 1500 | ForEach-Object {Show-JiboTurn $_} | Select-Object -Last 15
} else {
  Write-Output 'Watching for new calls. Press Ctrl+C to stop.'
  Get-Content -LiteralPath $source.FullName -Tail 1500 -Wait | ForEach-Object {Show-JiboTurn $_}
}
