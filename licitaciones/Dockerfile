ARG BUILD_FROM
FROM ${BUILD_FROM}
RUN apk add --no-cache python3 py3-pip tzdata \
 && python3 -m venv /venv \
 && /venv/bin/pip install --no-cache-dir fastapi==0.115.* "uvicorn==0.32.*" "httpx==0.27.*" openpyxl==3.1.*
COPY app /app
COPY web /web
ENV LICI_DATA=/data LICI_WEB=/web
WORKDIR /app
CMD ["/venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8098"]
