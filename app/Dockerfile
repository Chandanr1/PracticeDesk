FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OMP_THREAD_LIMIT=1 \
    PRIVATE_ROOT=/var/lib/practicedesk TESSDATA=/opt/tessdata
WORKDIR /srv/app
COPY requirements.lock assets.py ./
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir --only-binary=:all: --require-hashes -r requirements.lock \
    && python -m pip check \
    && python assets.py /opt/tessdata \
    && mkdir -p /var/lib/practicedesk && chown 10001:10001 /var/lib/practicedesk
COPY manage.py init_db.py verify.py hosted.py image_smoke.py ./
COPY config/ config/
COPY desk/ desk/
USER 10001:10001
RUN python image_smoke.py
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--timeout", "45"]
