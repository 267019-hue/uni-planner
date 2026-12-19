FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

RUN groupadd --system --gid 1000 appuser \
    && useradd --system --uid 1000 --gid 1000 --no-create-home appuser

COPY --chown=appuser:appuser app.py /app/app.py

USER appuser

EXPOSE 8080

CMD ["python", "app.py"]
