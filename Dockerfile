FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg ca-certificates && rm -rf /var/lib/apt/lists/* && useradd --system --uid 10001 gift && mkdir -p /data && chown gift /data
WORKDIR /app
COPY . .
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 BATTLE_DB=/data/gift.sqlite GUEST_DB=/data/visitors.sqlite PORT=3000
USER gift
RUN python -m unittest -q
EXPOSE 3000
# Only the mount initializer adjusts ownership. The application always runs as gift.
USER 0
ENTRYPOINT ["/usr/local/bin/python", "-I", "/app/init_volume.py"]
