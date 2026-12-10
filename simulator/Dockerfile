FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY lab/ lab/
COPY LICENSE THIRD_PARTY_NOTICES.md /usr/share/doc/better-baby-cam-simulator/
COPY licenses/ /usr/share/doc/better-baby-cam-simulator/licenses/
USER 10001:10001
ENTRYPOINT ["python","-m","lab.server","--config","/config/config.json"]
