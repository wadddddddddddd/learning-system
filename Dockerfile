FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LEARNING_SYSTEM_DATA=/data \
    LEARNING_SYSTEM_PORT=8787

WORKDIR /app

COPY server.py /app/
COPY engine /app/engine
COPY web /app/web
COPY packs /app/packs
COPY docs /app/docs
COPY LICENSE README.md /app/

RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin growth \
    && mkdir -p /data \
    && chown -R growth:growth /data

USER growth

VOLUME ["/data"]
EXPOSE 8787

HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8787/api/health', timeout=3)"

# 绑定 0.0.0.0 时必须通过 -e LEARNING_SYSTEM_PASSWORD=... 提供访问口令，否则容器会启动失败并给出提示。
CMD ["python", "server.py", "--host", "0.0.0.0", "--port", "8787"]
