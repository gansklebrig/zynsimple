@echo off
rem Zynthian-Stems: richtet beim ersten Mal alles ein und startet dann das Programm.
rem Diese Datei kommt bei jedem Start frisch vom Zynthian (Updates kommen so von selbst).
chcp 65001 >nul
set PYTHONUTF8=1
set PYTHONIOENCODING=utf-8
set "ADR=%~1"
set "UV_CACHE_DIR=%CD%\zwischenspeicher"
set "UV_PYTHON_INSTALL_DIR=%CD%\python"
set SOLL=1
rem Reste abgebrochener Downloads und alter Laeufe wegraeumen
del /q *.neu *.teil uv.zip 2>nul
if exist arbeit rmdir /s /q arbeit 2>nul

:skript
rem Fester Starter (starten.cmd, Verknuepfungen, Knopf in der Zentrale): fehlt er noch, kam dieser Aufruf von einem
rem alten Einrichter aus dem Download-Ordner - dann jetzt einrichten. Sonst nur den Starter fuer das naechste Mal erneuern.
curl -fsS -m 20 -o starten.cmd.neu "http://%ADR%/pc/starten.cmd" 2>nul
if exist starten.cmd.neu if not exist starten.cmd move /y starten.cmd.neu starten.cmd >nul & >adresse.txt echo %ADR%& call starten.cmd einrichten
if exist starten.cmd.neu if defined ZS_STARTER move /y starten.cmd.neu starten.cmd >nul
if exist starten.cmd.neu del starten.cmd.neu
curl -fsS -m 20 -o link.ps1.neu "http://%ADR%/pc/link.ps1" 2>nul && move /y link.ps1.neu link.ps1 >nul
curl -fsS -m 20 -o zynstems.py.neu "http://%ADR%/pc/zynstems.py" && move /y zynstems.py.neu zynstems.py >nul
curl -fsS -m 20 -o stemdatei.py.neu "http://%ADR%/pc/stemdatei.py" && move /y stemdatei.py.neu stemdatei.py >nul
rem Titel analysieren (Tempo, Beatgrid, Tonart): Programm und gemeinsamer Rechenweg; die .exe holt es selbst
curl -fsS -m 20 -o zynanalyse.py.neu "http://%ADR%/pc/zynanalyse.py" && move /y zynanalyse.py.neu zynanalyse.py >nul
curl -fsS -m 20 -o mixxx_analyse.py.neu "http://%ADR%/pc/mixxx_analyse.py" && move /y mixxx_analyse.py.neu mixxx_analyse.py >nul
if not exist stemdatei.py if exist zynstems.py del zynstems.py
if not exist zynstems.py (
  if defined ZS_HINTERGRUND exit /b 1
  echo Der Zynthian ist unter %ADR% nicht erreichbar und das Programm wurde noch nie geladen.
  echo Bitte den Zynthian einschalten und diese Datei noch einmal starten.
  pause
  exit /b 1
)

set IST=
if exist umgebung.ok set /p IST=<umgebung.ok
if "%IST%"=="%SOLL%" goto lauf
rem Im Hintergrund (Autostart) nie einrichten - das braucht ein sichtbares Fenster
if defined ZS_HINTERGRUND exit /b 1

echo.
echo Einmalige Einrichtung: Python, PyTorch fuer die Grafikkarte und Demucs werden geladen.
echo Das sind mehrere GB und dauert je nach Internet 5 bis 20 Minuten.
echo Bricht es ab, einfach noch einmal starten - es geht dort weiter.
echo.
if not exist uv.exe (
  echo [1/4] Lade das Installations-Werkzeug ...
  curl -fL --retry 3 -o uv.zip https://github.com/astral-sh/uv/releases/latest/download/uv-x86_64-pc-windows-msvc.zip || goto fehler
  tar -xf uv.zip || goto fehler
  if not exist uv.exe for /r %%f in (uv.exe) do if not exist uv.exe copy "%%f" . >nul
  del /q uv.zip 2>nul
)
if not exist uv.exe goto fehler
echo [2/4] Richte Python ein ...
if exist umgebung\Scripts\python.exe goto pakete
if exist umgebung rmdir /s /q umgebung
uv.exe venv --python 3.11 umgebung || goto fehler
:pakete
echo [3/4] Lade PyTorch fuer die Grafikkarte (das groesste Stueck) ...
uv.exe pip install --python umgebung\Scripts\python.exe torch==2.5.1 torchaudio==2.5.1 --index-url https://download.pytorch.org/whl/cu124 || goto fehler
echo [4/4] Lade Demucs und Zubehoer ...
uv.exe pip install --python umgebung\Scripts\python.exe demucs==4.0.1 soundfile imageio-ffmpeg numpy || goto fehler
>umgebung.ok echo %SOLL%
rem Die geladenen Installationsdateien werden nicht mehr gebraucht
if exist zwischenspeicher rmdir /s /q zwischenspeicher 2>nul
echo Einrichtung fertig.
echo.

:lauf
set "EXTRA="
if defined ZS_HINTERGRUND set "EXTRA=--hintergrund"
umgebung\Scripts\python.exe zynstems.py %ADR% %EXTRA%
if %errorlevel%==3 goto skript
if %errorlevel%==0 exit /b 0
echo.
if defined ZS_HINTERGRUND exit /b 1
echo Das Programm wurde mit einem Fehler beendet (siehe oben).
pause
exit /b 1

:fehler
echo.
echo Die Einrichtung wurde nicht fertig (Internet weg? Platte voll?).
echo Beim naechsten Start geht es an derselben Stelle weiter.
pause
exit /b 1
