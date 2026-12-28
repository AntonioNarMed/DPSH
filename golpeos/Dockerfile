ARG BUILD_FROM
FROM ${BUILD_FROM}
RUN apk add --no-cache python3 py3-pip py3-pillow py3-lxml py3-matplotlib font-carlito fontconfig \
 && python3 -m venv --system-site-packages /venv \
 && /venv/bin/pip install --no-cache-dir fastapi==0.115.* "uvicorn==0.32.*" "httpx==0.27.*" openpyxl==3.1.* python-multipart==0.0.* "python-docx==1.*" "reportlab==4.*"
COPY app /app
COPY web /web
ENV GOLPEOS_DATA=/data GOLPEOS_WEB=/web
WORKDIR /app
CMD ["/venv/bin/uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8099", "--proxy-headers"]
