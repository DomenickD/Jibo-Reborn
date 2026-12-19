$ErrorActionPreference='Stop'
$pc='192.168.1.25'
$wifi='Wi-Fi 2'
if((Get-NetConnectionProfile -InterfaceAlias $wifi).NetworkCategory -ne 'Private' -or (Get-NetIPAddress -InterfaceAlias $wifi -AddressFamily IPv4).IPAddress -ne $pc){exit 2}
if(Get-NetFirewallRule -Name 'JiboRebornDashboard11435' -ErrorAction SilentlyContinue){exit 0}
New-NetFirewallRule -Name 'JiboRebornDashboard11435' -DisplayName 'Jibo Reborn dashboard from Jibo only' -Protocol TCP -Direction Inbound -LocalAddress $pc -LocalPort 11435 -InterfaceAlias $wifi -RemoteAddress '192.168.1.128' -Action Allow -Profile Private
