FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py ga4.py ranking.py sites.json ./
# max-instances=1 前提のメモリキャッシュ。スレッド間で共有するためワーカーは1つ。
CMD exec gunicorn --bind :${PORT:-8080} --workers 1 --threads 4 --timeout 60 app:app
