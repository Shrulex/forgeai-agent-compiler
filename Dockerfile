FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PORT=10000

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir --no-compile -r requirements.txt \
    && useradd --system --uid 10001 --create-home forgeai

COPY --chown=forgeai:forgeai . .

# WORKDIR is created as root by Docker. The app persists its local SQLite
# database beneath /app/data, so make that directory writable by the runtime user.
RUN mkdir -p /app/data \
    && chown forgeai:forgeai /app /app/data

USER forgeai

EXPOSE 10000

CMD ["sh", "-c", "streamlit run app.py --server.address=0.0.0.0 --server.port=${PORT:-10000}"]
