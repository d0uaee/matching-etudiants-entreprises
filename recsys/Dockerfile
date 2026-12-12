# Conteneur du moteur de recommandation (directive 4 : un conteneur isolé par microservice).
#
# En simple : une « boîte » Linux qui contient Python, les bibliothèques et le code du moteur, et qui lance en continu le
# planificateur (jobs/scheduler.py) : recalcul des profils toutes les 2 min, extraction toutes les 10 min, IDF chaque semaine.
# Elle ne contient NI les données (data/), NI les modèles (models/), NI le fichier .env : ils sont fournis au lancement
# (volumes et variables d'environnement, voir docker-compose.yml). Ainsi l'image reste légère et sans mot de passe.
#
# Construire (depuis recsys/) :  docker build -t reco-engine .
FROM python:3.11-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /app

# Bibliothèques d'abord : Docker réutilise cette couche tant que requirements.txt ne change pas.
# torch en version « processeur seulement » : la version par défaut embarque des bibliothèques GPU (plus de 2 Go) inutiles ici.
COPY requirements.txt .
RUN pip install torch --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt \
 && python -m spacy download en_core_web_sm \
 && python -m spacy download fr_core_news_sm

# Puis le code (le .dockerignore exclut data/, models/, .env, .venv, logs/ ...).
COPY . .

# Les journaux et les modèles téléchargés (Hugging Face) vivent dans des volumes, pas dans l'image.
VOLUME ["/app/logs", "/app/models", "/app/data", "/root/.cache/huggingface"]

# Le conteneur est « sain » si le planificateur tourne ; sinon Docker le redémarre.
CMD ["python", "-m", "jobs.scheduler"]
