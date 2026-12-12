@echo off
rem Lance un passage de refresh_gaps depuis le dossier recsys (Planificateur de taches Windows, chaque semaine).
cd /d "%~dp0.."
call .venv\Scripts\activate.bat
python -m jobs.refresh_gaps
exit /b %errorlevel%
