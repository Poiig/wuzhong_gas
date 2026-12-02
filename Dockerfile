# 多阶段 + Alpine：运行时镜像尽量小（依赖均为纯 Python / 有 musl wheel）
FROM python:3.12-alpine AS builder

WORKDIR /build
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-alpine

ARG VERSION=dev
ARG BUILD_DATE

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LANG=C.UTF-8 \
    TZ=Asia/Shanghai \
    PYTHON_IN_DOCKER=PYTHON_IN_DOCKER \
    VERSION=${VERSION} \
    BUILD_DATE=${BUILD_DATE} \
    WEB_DASHBOARD=true \
    WEB_DASHBOARD_PORT=8099 \
    PATH="/usr/local/bin:${PATH}" \
    PYTHONPATH=/usr/local/lib/python3.12/site-packages:/app/scripts

LABEL org.opencontainers.image.title="wuzhong_gas" \
      org.opencontainers.image.description="吴中燃气用气数据同步到 Home Assistant" \
      org.opencontainers.image.source="https://github.com/Poiig/wuzhong_gas" \
      org.opencontainers.image.version="${VERSION}" \
      org.opencontainers.image.created="${BUILD_DATE}"

RUN apk add --no-cache tzdata \
    && cp /usr/share/zoneinfo/Asia/Shanghai /etc/localtime \
    && echo Asia/Shanghai > /etc/timezone

COPY --from=builder /install/lib /usr/local/lib
COPY --from=builder /install/bin /usr/local/bin
COPY scripts/ /app/scripts/

WORKDIR /app
RUN mkdir -p /data \
    && find /usr/local/lib -type d -name '__pycache__' -exec rm -rf {} + 2>/dev/null || true \
    && find /usr/local/lib -type f -name '*.pyc' -delete 2>/dev/null || true

CMD ["python3", "-u", "/app/scripts/main.py"]
