# app/celery_app
import base64

import pymongo
from bson import ObjectId
from cachetools import cached
from celery import Celery
from celery.result import AsyncResult
from gridfs import GridFS

from app.upscale import upscale as upscale_fn

from app.config import CELERY_BROKER, MONGO_DSN


celery_app = Celery(
    "app",
    broker=CELERY_BROKER,
    backend=CELERY_BROKER
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
)


def get_task(task_id: str) -> AsyncResult:
    """Возвращает объект задачи Celery по её id."""
    return AsyncResult(task_id, app=celery_app)


def get_fs() -> GridFS:
    """Создаёт подключение к GridFS в базе `files`."""
    mongo = pymongo.MongoClient(MONGO_DSN)
    return GridFS(mongo["files"])


@celery_app.task
def upscale_task(image_id: str) -> str:
    """Фоновая задача: читает изображение из GridFS, апскейлит, возвращает base64."""
    fs = get_fs()
    grid_out = fs.get(ObjectId(image_id))
    image_bytes = grid_out.read()
    return base64.b64encode(upscale_fn(image_bytes)).decode("ascii")
