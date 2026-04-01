# Image minimale : teste uniquement les appels API (pas l’UI tkinter/matplotlib).
FROM python:3.12-alpine

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN pip install --no-cache-dir --root-user-action=ignore requests>=2.28.0

COPY src/smoke_docker_test.py .

CMD ["python", "smoke_docker_test.py"]
