FROM python:3.12-slim

RUN groupadd --gid 10001 testora \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin testora \
    && python -m pip install --no-cache-dir pytest==8.3.4 pytest-json-report==1.5.0

USER 10001:10001
WORKDIR /project
