# Imagen única para las instancias web, el worker y el job de inicialización (mismo código, distinto comando).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY data ./data
COPY scripts ./scripts

# Usuario sin privilegios; /app/storage es el volumen compartido de PDFs (A5).
RUN useradd --create-home --uid 10001 kg \
    && mkdir -p /app/storage/cotizaciones \
    && chown -R kg:kg /app
USER kg

EXPOSE 8000
# Los workers por contenedor se ajustan con UVICORN_WORKERS (≈ núcleos de CPU).
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers ${UVICORN_WORKERS:-2} --proxy-headers --forwarded-allow-ips='*'"]
