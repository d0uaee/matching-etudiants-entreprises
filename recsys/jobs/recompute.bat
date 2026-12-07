@echo off
rem Lance un passage de recompute_profiles depuis le dossier recsys (sert au Planificateur de taches Windows).
cd /d "%~dp0.."
call .venv\Scripts\activate.bat
python -m jobs.recompute_profiles
exit /b %errorlevel%
