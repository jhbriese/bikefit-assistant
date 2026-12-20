# BikeFit Assistant – container image
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp \
    BIKEFIT_DATA_DIR=/data \
    BIKEFIT_CONFIG_DIR=/config \
    BIKEFIT_MODELS_DIR=/opt/bikefit/models \
    BIKEFIT_HOST=0.0.0.0 \
    BIKEFIT_PORT=8000 \
    FORWARDED_ALLOW_IPS=* \
    BIKEFIT_IN_CONTAINER=1 \
    PUID=99 \
    PGID=100 \
    UMASK=002

# Runtime libraries for MediaPipe/OpenCV (EGL/GLES are loaded even without a GPU)
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgl1 libegl1 libgles2 libglib2.0-0 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install -r backend/requirements.txt

# Put the pose models into the image -> works completely offline
COPY docker/download_models.py /tmp/download_models.py
RUN python /tmp/download_models.py && rm /tmp/download_models.py

COPY backend backend
COPY frontend frontend
COPY config config
COPY locales locales
COPY run.py run.py
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod 755 /entrypoint.sh && python -m compileall -q backend

VOLUME ["/data", "/config"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"BIKEFIT_PORT\"]}/healthz', timeout=4)" || exit 1

ENTRYPOINT ["/entrypoint.sh"]
