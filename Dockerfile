FROM python:3.10-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system app \
    && useradd --system --gid app --home-dir /app app \
    && mkdir -p /app/data \
    && chown app:app /app/data

FROM base AS test

COPY . .
USER app
CMD ["python", "-m", "unittest", "discover", "-s", "tests", "-v"]

FROM base AS runtime

COPY main.py .
COPY f1_schedule ./f1_schedule
COPY discord_bot ./discord_bot
COPY telegram_bot ./telegram_bot

USER app
CMD ["python", "main.py"]
