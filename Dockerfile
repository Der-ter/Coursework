FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /srv

# сначала зависимости (слой кэшируется), потом код
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY pytest.ini .
COPY app ./app
COPY db ./db
COPY tests ./tests

# папка exchange подключается томом при запуске (см. docker-compose.yml)
CMD ["python", "-m", "app.main", "calc"]
