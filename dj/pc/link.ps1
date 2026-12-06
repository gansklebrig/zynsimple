# Zynthian-Stems – Helfer für den festen Starter (liegt in %LOCALAPPDATA%\ZynStems, kommt vom Zynthian).
#   link.ps1 "zynstems://192.168.0.247:8091/"   Knopf in der Zentrale: Adresse übernehmen (nur Heimnetz) und starten
#   link.ps1 -Einrichten                         Verknüpfungen anlegen, alte Einrichter-Kopien im Download-Ordner löschen
# Der Link kommt aus dem Browser und ist darum nicht vertrauenswürdig: er wird nur gelesen, nie ausgeführt, und eine
# Adresse wird nur übernommen, wenn sie im Heimnetz liegt (192.168.x.x, 10.x.x.x, 172.16–31.x.x, Tailscale 100.64–127,
# name.local). Sonst startet das Programm mit der zuletzt gemerkten Adresse.
param([string]$Link = "", [switch]$Einrichten)
$ErrorActionPreference = "SilentlyContinue"
$zs = Join-Path $env:LOCALAPPDATA "ZynStems"
$starter = Join-Path $zs "starten.cmd"

if ($Einrichten) {
    $sh = New-Object -ComObject WScript.Shell
    $ziele = @(
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "Zynthian-Stems.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Programs")) "Zynthian-Stems.lnk")
    )
    foreach ($z in $ziele) {
        $l = $sh.CreateShortcut($z)
        $l.TargetPath = $starter
        $l.WorkingDirectory = $zs
        $l.WindowStyle = 7                      # Konsole klein – das eigentliche Fenster kommt vom Programm
        $l.Description = "Zynthian-Stems: Stems, Analyse und Sicherung für den Zynthian"
        $l.IconLocation = "$env:SystemRoot\System32\imageres.dll,103"
        $l.Save()
    }
    # Restmüll: jede frühere Kopie des Einrichters im Download-Ordner („Zynthian-Stems (3).bat“ …)
    $dl = (New-Object -ComObject Shell.Application).NameSpace("shell:Downloads").Self.Path
    if (-not $dl) { $dl = Join-Path $env:USERPROFILE "Downloads" }
    $selbst = $env:ZS_SELBST
    $weg = 0
    Get-ChildItem -LiteralPath $dl -Filter "Zynthian-Stems*.bat" -File | ForEach-Object {
        if (-not $selbst -or $_.FullName -ne $selbst) { Remove-Item -LiteralPath $_.FullName -Force; $weg++ }
    }
    # Reste im Programmordner (abgebrochene Downloads)
    Get-ChildItem -LiteralPath $zs -File | Where-Object { $_.Name -like "*.neu" -or $_.Name -like "*.teil" } |
        ForEach-Object { Remove-Item -LiteralPath $_.FullName -Force }
    Write-Output "Eingerichtet: Verknuepfung auf dem Desktop und im Startmenue, Knopf in der Zentrale. Alte Kopien geloescht: $weg"
    exit 0
}

$adr = ($Link -replace '^zynstems:/*', '') -replace '[/?#].*$', ''
$heim = '^((192\.168|10\.\d{1,3})\.\d{1,3}\.\d{1,3}|172\.(1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3}|[A-Za-z0-9-]{1,40}\.local):\d{2,5}$'
if ($adr -match $heim) {
    Set-Content -LiteralPath (Join-Path $zs "adresse.txt") -Value $adr -Encoding ascii
}
Start-Process -FilePath $starter -WorkingDirectory $zs -WindowStyle Minimized
