FROM python:3.12-slim
WORKDIR /opt/os
COPY common/requirements.txt common/requirements.txt
COPY task3-meeting-scope/requirements.txt task3-meeting-scope/requirements.txt
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca; fi; pip install --no-cache-dir -r task3-meeting-scope/requirements.txt
COPY common common
COPY data data
COPY task3-meeting-scope task3-meeting-scope
ENV OPENBLAS_NUM_THREADS=1 PYTHONPATH=/opt/os
CMD ["python","-m","uvicorn","app.main:app","--host","0.0.0.0","--app-dir","task3-meeting-scope","--port","8103","--no-access-log"]
