# Envia um modo de LED usando a HidLibrary do app original
# (a HidLibrary.dll vem junto com o app do fabricante)
param([int]$Mode = 1, [string]$Dll = "$env:USERPROFILE\Downloads\3 key Keyboard software\HidLibrary.dll")
Add-Type -Path $Dll
$dev = [HidLibrary.HidDevices]::Enumerate(0x1189) | Where-Object { $_.DevicePath -match 'mi_01' } | Select-Object -First 1
$dev.OpenDevice()
function Send-Pkt([byte[]]$bytes) {
    $r = $dev.CreateReport(); $r.ReportId = 3
    for ($i = 0; $i -lt $bytes.Length; $i++) { $r.Data[$i] = $bytes[$i] }
    [void]$dev.WriteReport($r, 500)
}
Send-Pkt @(0xA1, 0x01)
Send-Pkt @(0xB0, 0x18, $Mode)
Send-Pkt @(0xAA, 0xA1)
$dev.CloseDevice()
