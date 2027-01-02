# Backend image: API aur worker dono isi se chalte hain (command compose mein alag hai).
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

# DejaVu: PDF reports ke liye (Latin/Greek/Cyrillic). Iske baghair PDF mein sirf basic font hota hai.
RUN apt-get update \
    && apt-get install -y --no-install-recommends fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Sirf runtime packages: "# testing" se neeche ki lines (pytest) image mein nahi jati.
COPY requirements.txt .
RUN sed '/^# testing/,$d' requirements.txt > requirements.runtime.txt \
    && pip install -r requirements.runtime.txt

# Root nahi: app aur worker ek aam user se chalte hain. /data/uploads image mein bana kar is user ko diya
# jata hai, taa-ke named volume pehli dafa mount hone par writable rahe.
RUN useradd --system --uid 10001 --home-dir /app --shell /usr/sbin/nologin aiw \
    && mkdir -p /data/uploads \
    && chown -R aiw:aiw /data

COPY --chown=aiw:aiw . .

USER aiw
ENV AIW_UPLOAD_DIR=/data/uploads
EXPOSE 8000

# API. Worker ka command compose mein hai: python -m app.worker
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
