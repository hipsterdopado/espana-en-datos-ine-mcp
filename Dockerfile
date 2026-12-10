FROM python:3.12-slim AS build
ARG INE_MCP_COMMIT=36cba9cd601a14de1853b8f3fa6a58d87f646609
RUN apt-get update && apt-get install -y --no-install-recommends git ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt /build/requirements.txt
RUN --mount=type=secret,id=build_ca \
    if [ -f /run/secrets/build_ca ]; then \
      cat /etc/ssl/certs/ca-certificates.crt /run/secrets/build_ca > /tmp/build-ca.pem; \
      export PIP_CERT=/tmp/build-ca.pem GIT_SSL_CAINFO=/tmp/build-ca.pem SSL_CERT_FILE=/tmp/build-ca.pem; \
    fi \
    && python -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir -r /build/requirements.txt \
       "ine-mcp @ git+https://github.com/es-ine/mcp.git@${INE_MCP_COMMIT}" \
    && rm -f /tmp/build-ca.pem

FROM python:3.12-slim
COPY --from=build /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY --chown=10001:10001 app ./app
COPY --chown=10001:10001 frontend ./frontend
USER 10001:10001
EXPOSE 3000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-3000}\" --no-access-log"]
