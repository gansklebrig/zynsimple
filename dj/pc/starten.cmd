@echo off
rem Zynthian-Stems - der feste Starter am PC. Liegt in %LOCALAPPDATA%\ZynStems und bleibt dort.
rem Aufgerufen von: Verknuepfung auf dem Desktop / im Startmenue, Knopf in der Zentrale (zynstems://, ueber link.ps1),
rem Windows-Autostart (still) und einmalig vom heruntergeladenen Einrichter (einrichten).
rem   starten.cmd                     Fenster oeffnen - laeuft es schon, kommt das offene Fenster nach vorn
rem   starten.cmd still               mit Windows im Hintergrund starten (Fenster klein in der Taskleiste)
rem   starten.cmd einrichten [DATEI]  Verknuepfungen, Knopf fuer die Zentrale, alte Einrichter-Kopien wegraeumen
rem Neue Fassungen dieser Datei holt lauf.cmd vom Zynthian. Darum endet der Aufruf von lauf.cmd in derselben Zeile
rem mit exit: cmd liest danach keine Zeile mehr aus dieser (inzwischen vielleicht ersetzten) Datei.
setlocal EnableExtensions
chcp 65001 >nul
set "STARTER=2"
set "ZS=%LOCALAPPDATA%\ZynStems"
if not exist "%ZS%" mkdir "%ZS%"
cd /d "%ZS%"
set "ADR="
if exist adresse.txt set /p ADR=<adresse.txt
if not defined ADR set "ADR=zynthian.local:8091"
set "ZS_STARTER=%STARTER%"
set "ZS_HINTERGRUND="
if /i "%~1"=="einrichten" goto einrichten
if /i "%~1"=="still" set "ZS_HINTERGRUND=1"

rem Ist der Zynthian unter der gemerkten Adresse da? Sonst zynthian.local versuchen (die IP kann sich aendern).
curl -fsS -m 4 -o nul "http://%ADR%/pc/lauf.cmd" 2>nul || (
  curl -fsS -m 4 -o nul "http://zynthian.local:8091/pc/lauf.cmd" 2>nul && set "ADR=zynthian.local:8091"
)
curl -fsS -m 20 -o lauf.cmd.neu "http://%ADR%/pc/lauf.cmd" 2>nul && move /y lauf.cmd.neu lauf.cmd >nul
if not exist lauf.cmd goto nicht_da
call lauf.cmd %ADR% & exit /b

:nicht_da
if defined ZS_HINTERGRUND exit /b 1
echo Der Zynthian ist unter %ADR% nicht erreichbar und das Programm wurde noch nie geladen.
echo Bitte den Zynthian einschalten und noch einmal starten.
pause
exit /b 1

:einrichten
rem Helfer fuer den Knopf in der Zentrale, die Verknuepfungen und das Aufraeumen
curl -fsS -m 20 -o link.ps1.neu "http://%ADR%/pc/link.ps1" && move /y link.ps1.neu link.ps1 >nul
if not exist link.ps1 exit /b 1
rem Knopf "Starten" in der Zentrale: zynstems://adresse oeffnet dieses Programm (nur fuer diesen Benutzer, ohne Admin).
rem Die Adresse aus dem Link prueft link.ps1 (nur Heimnetz) - sie landet nie ungeprueft in einem Befehl.
reg add "HKCU\Software\Classes\zynstems" /ve /d "URL:Zynthian-Stems" /f >nul
reg add "HKCU\Software\Classes\zynstems" /v "URL Protocol" /d "" /f >nul
reg add "HKCU\Software\Classes\zynstems\shell\open\command" /ve /d "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"%ZS%\link.ps1\" \"%%1\"" /f >nul
set "ZS_SELBST=%~2"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%ZS%\link.ps1" -Einrichten
>starter.txt echo %STARTER%
exit /b 0
