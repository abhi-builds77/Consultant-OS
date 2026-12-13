FROM python:3.12-slim
WORKDIR /opt/os
RUN --mount=type=secret,id=proxy_ca,mode=0444 set -eu; \
    sed -i 's|http://deb.debian.org|https://deb.debian.org|g' /etc/apt/sources.list.d/debian.sources; \
    if [ -f /run/secrets/proxy_ca ]; then echo 'Acquire::https::CAInfo "/run/secrets/proxy_ca";' > /etc/apt/apt.conf.d/99local; fi; \
    apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng && rm -rf /var/lib/apt/lists/* /etc/apt/apt.conf.d/99local
COPY common/requirements.txt common/requirements.txt
COPY task1-knowledge-brain/requirements.txt task1-knowledge-brain/requirements.txt
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; pip install --no-cache-dir -r task1-knowledge-brain/requirements.txt
COPY common common
COPY data data
COPY task1-knowledge-brain task1-knowledge-brain
ENV OPENBLAS_NUM_THREADS=1 PYTHONPATH=/opt/os
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--app-dir","task1-knowledge-brain","--port","8101","--no-access-log"]
