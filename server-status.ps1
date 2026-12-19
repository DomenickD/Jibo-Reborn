$ErrorActionPreference='Stop'
$base='192.168.1.25'
foreach($server in '127.0.0.1',$base) {
  $health=Invoke-RestMethod "http://${server}:24667/health" -TimeoutSec 5
  if(!$health.ok){throw 'BEefy not ready'}
  Write-Output "$server BEefy $($health.version) OK"
  $models=(Invoke-RestMethod "http://${server}:11434/api/tags" -TimeoutSec 5).models.name
  if($models -notcontains 'qwen3:4b-instruct'){throw 'Ollama model missing'}
  Write-Output "$server Ollama qwen3:4b-instruct OK"
}

$ErrorActionPreference='Stop'
foreach($path in 'listen','proactive'){
 $ws=[Net.WebSockets.ClientWebSocket]::new()
 try {
 $ct=[Threading.CancellationTokenSource]::new(5000)
 $null=$ws.ConnectAsync("ws://192.168.1.25:24667/v1/$path",$ct.Token).GetAwaiter().GetResult()
 Write-Output "$path $($ws.State)"
 } finally {$ws.Dispose()}
}

Write-Output 'PC checks only. Confirm a real voice turn separately on Jibo.'
