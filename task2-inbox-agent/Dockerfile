FROM node:24-bookworm-slim
WORKDIR /opt/os/task2-inbox-agent
COPY task2-inbox-agent/package*.json ./
RUN --mount=type=secret,id=proxy_ca if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi; npm ci --no-audit --no-fund
COPY task2-inbox-agent .
RUN npm run build
COPY data ../data
COPY results ../results
CMD ["node","dist/src/server.js"]
