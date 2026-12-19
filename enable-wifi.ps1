if (Get-NetFirewallRule -Group 'Jibo Reborn BEefy' -ErrorAction SilentlyContinue) {exit 4}
$ErrorActionPreference='Stop'
$pc='192.168.1.25'
$wifi='Wi-Fi 2'
if((Get-NetConnectionProfile -InterfaceAlias $wifi).NetworkCategory -ne 'Private' -or (Get-NetIPAddress -InterfaceAlias $wifi -AddressFamily IPv4).IPAddress -ne $pc){exit 2}
if(Get-NetTCPConnection -LocalPort 24667 -State Listen -ErrorAction SilentlyContinue | Where-Object LocalAddress -in $pc,'0.0.0.0'){exit 3}
$p=@{LocalAddress=$pc;LocalPort=24667;Protocol='TCP';Direction='Inbound';Group='Jibo Reborn BEefy'}
New-NetFirewallRule @p -DisplayName 'Jibo Reborn deny other clients' -Profile Any -Action Block -RemoteAddress '0.0.0.1-192.168.1.24','192.168.1.26-192.168.1.127','192.168.1.129-255.255.255.254'
New-NetFirewallRule @p -DisplayName 'Jibo Reborn deny nonprivate' -Profile Public,Domain -Action Block
New-NetFirewallRule @p -DisplayName 'Jibo Reborn private robot' -Profile Private -InterfaceAlias $wifi -Action Allow -RemoteAddress '192.168.1.128'
netsh interface portproxy add v4tov4 listenaddress=192.168.1.25 listenport=24667 connectaddress=127.0.0.1 connectport=24667
exit $LASTEXITCODE
