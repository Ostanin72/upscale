# app/app.py
import base64
from io import BytesIO

import nanoid
from flask import Flask, jsonify, request, send_file, Response
from flask_pymongo import PyMongo

from app import config
from app.celery_app import celery_app, upscale_task, get_task

UPLOAD_KEY = "image"

app = Flask('app')
mongo = PyMongo(app, uri=config.MONGO_DSN)
celery_app.conf.update(app.config)

class ContextTask(celery_app.Task):
    def __call__(self, *args, **kwargs):
        with app.app_context():
            return self.run(*args, **kwargs)


celery_app.Task = ContextTask


def save_image() -> tuple[str | None, tuple[Response, int] | None]:
    """Принимает файл с изображением и возвращает id файла в Mongo"""
    if UPLOAD_KEY not in request.files:
        return None, (jsonify({"error": "Поле 'image' обязательно"}), 400)

    image = request.files[UPLOAD_KEY]
    data = image.read()
    if not data:
        return  None, (jsonify({"error": "Пустой файл"}), 400)

    filename = f"{nanoid.generate()}_{image.filename}"
    return str(mongo.save_file(filename, BytesIO(data))), None


@app.post("/upscale")
def create_task():
    """Принимает файл с изображением и возвращает id задачи"""
    try:
        image_id, err = save_image()
        if err:
            return err
        task = upscale_task.delay(image_id)
        return jsonify({"task_id": task.id}), 202
    except Exception as e:
        return {"error": str(e), "type": type(e).__name__}, 500

@app.get("/tasks/<task_id>")
def task_status(task_id: str):
    """
    Принимает ID задачи.
    Возвращает статус задачи и ссылку на обработанный файл, если задача выполнена
    """
    result = get_task(task_id)
    status = result.status

    payload = {"task_id": task_id, "status": status}
    if status == "SUCCESS":
        # Result.result — байты результата; отдаём клиенту ссылку на Роут, который их отдаст.
        # Храним байты в результате задачи (в Redis backend), на диск не пишем.
        payload["image"] = f"/processed/{task_id}"
    elif status == "FAILURE":
        payload["error"] = str(result.result) if result.result else "Ошибка обработки"
    return jsonify(payload), 200 if status != "FAILURE" else 500


@app.get("/processed/<task_id>")
def get_processed(task_id: str):
    """
    Принимает ID задачи.
    Возвращает обработанный файл.
    """
    result = get_task(task_id)
    if result.status != "SUCCESS":
        return jsonify({"error": "Задача ещё не выполнена или не существует"}), 404
    if result.result is None:
        return jsonify({"error": "Задача выполнена без результата"}), 500
    image_bytes = result.result if isinstance(result.result, bytes) else base64.b64decode(result.result)
    # Определяем MIME по сигнатуре байтов, как в upscale.py.
    is_png = image_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    if is_png:
        mime = "image/png"
    elif image_bytes[:2] == b"\xff\xd8":
        mime = "image/jpeg"
    else:
        return jsonify({"error": "Результат задачи не является изображением"}), 500
    return send_file(BytesIO(image_bytes), mimetype=mime)
