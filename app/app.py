# app/app.py
import base64
from io import BytesIO

from flask import Flask, jsonify, request, send_file

from app.celery_app import celery, upscale_task

UPLOAD_KEY = "image"

app = Flask('app')
app.config["UPLOAD_FOLDER"] = "uploads"  # не используется, оставлено для совместимости



@app.post("/upscale")
def create_task():
    """Принимает файл с изображением и возвращает id задачи"""
    if UPLOAD_KEY not in request.files:
        return jsonify({"error": "Поле 'image' обязательно"}), 400

    f = request.files[UPLOAD_KEY]
    data = f.read()
    if not data:
        return jsonify({"error": "Пустой файл"}), 400

    task = upscale_task.delay(data)
    return jsonify({"task_id": task.id}), 202


@app.get("/tasks/<task_id>")
def task_status(task_id: str):
    """
    Принимает ID задачи.
    Возвращает статус задачи и ссылку на обработанный файл, если задача выполнена
    """
    result = celery.AsyncResult(task_id, app=celery)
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
    result = celery.AsyncResult(task_id, app=celery)
    if result.status != "SUCCESS":
        return jsonify({"error": "Задача ещё не выполнена или не существует"}), 404

    image_bytes = base64.b64decode(result.result)
    # Определяем MIME по сигнатуре байтов, как в upscale.py.
    is_png = image_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    mime = "image/png" if is_png else "image/jpeg"
    return send_file(BytesIO(image_bytes), mimetype=mime)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)
