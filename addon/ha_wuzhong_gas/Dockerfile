ARG BUILD_FROM=ghcr.io/home-assistant/amd64-base-python:3.12-alpine3.20
FROM ${BUILD_FROM}

ENV LANG=C.UTF-8
ENV TZ=Asia/Shanghai
ENV PYTHON_IN_DOCKER=PYTHON_IN_DOCKER

WORKDIR /app

# 与仓库根目录同步：安装/发布前请确保本目录含 requirements.txt 与 scripts/
COPY requirements.txt /app/requirements.txt
RUN pip3 install --no-cache-dir --break-system-packages -r /app/requirements.txt \
  || pip3 install --no-cache-dir -r /app/requirements.txt

COPY scripts/ /app/scripts/
COPY run.sh /run.sh
RUN chmod a+x /run.sh \
  && test -f /app/scripts/main.py \
  && test -f /app/scripts/static/dashboard/index.html

ENV PYTHONUNBUFFERED=1 \
    PYTHONPATH=/app/scripts \
    WEB_DASHBOARD=true \
    WEB_DASHBOARD_PORT=8099

CMD ["/run.sh"]
