# Dockerfile
FROM python:3.12-slim

RUN apt update && apt-get install -y --no-install-recommends\
    build-essential libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . /app
WORKDIR /app
ENV PYTHONPATH=/app/app
CMD ["gunicorn", "-b", "0.0.0.0:5000", "app.app:app", "--capture-output"]
