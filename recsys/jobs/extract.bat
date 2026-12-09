@echo off
rem Lance un passage de extract_offer_skills depuis le dossier recsys (Planificateur de taches Windows, toutes les 10 minutes).
cd /d "%~dp0.."
call .venv\Scripts\activate.bat
python -m jobs.extract_offer_skills
exit /b %errorlevel%
