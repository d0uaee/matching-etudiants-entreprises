FROM python:3.11-slim

WORKDIR /app

# PyMySQL est pur Python ; reportlab et les autres packages n'ont pas besoin
# de bibliothèques système supplémentaires sur slim.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Dossiers de stockage (montés comme volume à l'exécution pour persistance)
RUN mkdir -p storage/cv storage/photos storage/logos

EXPOSE 5000

CMD ["waitress-serve", "--host=0.0.0.0", "--port=5000", "--call", "app:create_app"]
