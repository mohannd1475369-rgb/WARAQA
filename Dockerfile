FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV DATA_DIR=/data PORT=8000
VOLUME /data
CMD gunicorn -w 2 --timeout 300 -b 0.0.0.0:${PORT} app:app
