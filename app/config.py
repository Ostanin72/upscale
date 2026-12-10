# app/config.py
import os


CELERY_BROKER = os.getenv("CELERY_BROKER", "redis://db-redis:6379/0")
MONGO_DSN = os.getenv("MONGO_DSN", "mongodb://app:1234_secret@db-mongo:27017/files?authSource=admin")
# PG_DSN = os.getenv("PG_DSN", 'postgresql://app:1234_secret@db-postgre:5432/app')
