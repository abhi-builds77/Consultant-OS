FROM python:3.12-slim
WORKDIR /opt/os
COPY common common
COPY task1-knowledge-brain/requirements.txt task1-knowledge-brain/requirements.txt
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; pip install --no-cache-dir -r task1-knowledge-brain/requirements.txt
COPY data data
COPY task1-knowledge-brain task1-knowledge-brain
ENV OPENBLAS_NUM_THREADS=1 PYTHONPATH=/opt/os
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--app-dir","task1-knowledge-brain","--port","8101","--no-access-log"]
