# app/celery_app
import base64

from celery import Celery
from app.upscale import upscale as upscale_fn


# Celery: брокер и бэкенд — Redis. В docker-compose ниже поднимается redis:6379.
celery = Celery(
    "app",
    broker="redis://redis:6379/0",
    backend="redis://redis:6379/1",
)
celery.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
)


@celery.task(bind=True, name="tasks.upscale")
def upscale_task(self, image_bytes: bytes):
    """Фоновая задача: апскейл в памяти, результат — base64-строка."""
    return base64.b64encode(upscale_fn(image_bytes)).decode("ascii")
