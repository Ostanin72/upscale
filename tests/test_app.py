# tests/test_app.py
import base64
import io
from unittest.mock import MagicMock, patch

import pytest

from app.app import UPLOAD_KEY, app, save_image
from app.upscale import upscale


# ---------- фикстуры ----------

@pytest.fixture()
def no_mongo(monkeypatch):
    """save_image не ходит в GridFS, возвращает фиксированный id."""
    from app.app import mongo
    monkeypatch.setattr(
        mongo,
        "save_file",
        lambda filename, fileobj: "507f1f77bcf86cd799439011",
        raising=False
    )


@pytest.fixture()
def client():
    """Тестовый клиент Flask — запросы идут в WSGI, без сети.[^^21,25,28]"""
    app.config.update(TESTING=True)
    with app.test_client() as c:
        yield c


@pytest.fixture()
def png_bytes():
    """Валидный PNG 1x1, сгенерированный самим OpenCV — не битая склейка."""
    import cv2
    import numpy as np
    arr = np.zeros((1, 1, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".png", arr)
    assert ok
    return buf.tobytes()


@pytest.fixture()
def jpeg_bytes():
    """Валидный jpeg 1x1, сгенерированный самим OpenCV — не битая склейка."""
    import cv2
    import numpy as np
    arr = np.zeros((1, 1, 3), dtype=np.uint8)
    ok, buf = cv2.imencode(".jpeg", arr)
    assert ok
    return buf.tobytes()


# ---------- save_image ----------


def test_save_image_missing_field():
    """Нет поля 'image' в request.files -> 400."""
    with app.test_request_context("/", method="POST"):
        err = save_image()
    assert err[1][1] == 400
    assert "обязательно" in err[1][0].get_json()["error"]


def test_save_image_empty_file():
    """Пустой файл -> 400."""
    with app.test_request_context(
            "/",
            method="POST",
            data={UPLOAD_KEY: (io.BytesIO(b""), "lama.png")}
    ):
        err = save_image()
    assert err[1][1] == 400
    assert "Пустой файл" in err[1][0].get_json()["error"]


def test_save_image_success(png_bytes, monkeypatch):
    """Валидный файл -> image_id, без ошибки. Mongo не трогаем."""
    fake_id = "507f1f77bcf86cd799439011"

    class FakeGridOut:
        def read(self): return png_bytes

    def fake_save_file(filename, fileobj):
        return fake_id

    monkeypatch.setattr("app.app.mongo", MagicMock(save_file=fake_save_file))
    with app.test_request_context(
            "/",
            method="POST",
            data={UPLOAD_KEY: (io.BytesIO(png_bytes), "lama.png")}
    ):
        image_id, err = save_image()
    assert err is None
    assert image_id == fake_id


# ---------- POST /upscale ----------

def test_upscale_202(client, png_bytes, monkeypatch, no_mongo):
    """Успешная загрузка -> 202 и task_id. Celery и GridFS не запускаем."""
    class FakeAsync:
        id = "task-1"

    def fake_delay(image_id):
        return FakeAsync()

    from app.celery_app import upscale_task
    monkeypatch.setattr(upscale_task, "delay", fake_delay, raising=False)

    resp = client.post(
        "/upscale",
        data={UPLOAD_KEY: (io.BytesIO(png_bytes), "lama.png")}
    )
    assert resp.status_code == 202
    assert resp.get_json()["task_id"] == "task-1"


def test_upscale_500_on_exception(client, png_bytes, monkeypatch, no_mongo):
    """Исключение в задаче -> 500 с типом ошибки."""
    def boom_delay(image_id):
        raise RuntimeError("boom")

    from app.celery_app import upscale_task
    monkeypatch.setattr(upscale_task, "delay", boom_delay, raising=False)

    resp = client.post(
        "/upscale",
        data={UPLOAD_KEY: (io.BytesIO(png_bytes), "x.png")}
    )
    assert resp.status_code == 500
    assert resp.get_json()["type"] == "RuntimeError"


def test_upscale_400_no_field(client):
    """Без поля image -> 400."""
    resp = client.post("/upscale", data={})
    assert resp.status_code == 400


# ---------- GET /tasks/<task_id> ----------

def _fake_result(status, result=None):
    r = MagicMock()
    r.status = status
    r.result = result
    return r


def test_task_status_success(client):
    with patch(
            "app.app.get_task",
            return_value=_fake_result("SUCCESS", b"abc")
    ):
        resp = client.get("/tasks/abc")
    assert resp.status_code == 200
    payload = resp.get_json()
    assert payload["status"] == "SUCCESS"
    assert payload["image"] == "/processed/abc"


def test_task_status_failure(client):
    with patch(
            "app.app.get_task",
            return_value=_fake_result("FAILURE", "ошибка")
    ):
        resp = client.get("/tasks/abc")
    assert resp.status_code == 500
    assert resp.get_json()["error"] == "ошибка"


def test_task_status_pending(client):
    with patch("app.app.get_task", return_value=_fake_result("PENDING")):
        resp = client.get("/tasks/abc")
    assert resp.status_code == 200
    assert resp.get_json()["status"] == "PENDING"
    assert "image" not in resp.get_json()


# ---------- GET /processed/<task_id> ----------

def test_processed_png(client, png_bytes):
    with patch(
            "app.app.get_task",
            return_value=_fake_result(
                "SUCCESS",
                base64.b64encode(png_bytes).decode()
            )
    ):
        resp = client.get("/processed/abc")
    assert resp.status_code == 200
    assert resp.mimetype == "image/png"
    assert resp.data == png_bytes


def test_processed_jpeg(client, jpeg_bytes):
    with patch(
            "app.app.get_task",
            return_value=_fake_result("SUCCESS", jpeg_bytes)
    ):
        resp = client.get("/processed/abc")
    assert resp.status_code == 200
    assert resp.mimetype == "image/jpeg"


def test_processed_not_ready(client):
    with patch("app.app.get_task", return_value=_fake_result("PENDING")):
        resp = client.get("/processed/abc")
    assert resp.status_code == 404


def test_processed_not_image(client):
    with patch(
            "app.app.get_task",
            return_value=_fake_result("SUCCESS", b"not-an-image")
    ):
        resp = client.get("/processed/abc")
    assert resp.status_code == 500


# ---------- app/upscale.py ----------

def test_upscale_valid_png(png_bytes):
    result = upscale(png_bytes)
    assert isinstance(result, bytes)
    assert result[:8] == b"\x89PNG\r\n\x1a\n"


def test_upscale_bad_bytes():
    with pytest.raises(ValueError, match="Не удалось декодировать"):
        upscale(b"this is not an image")


def test_upscale_wraps_none():
    """cv2.imdecode возвращает None на не-изображении -> ValueError."""
    with pytest.raises(ValueError):
        upscale(b"\x89PNG\r\n\x1a\n" + b"\x00" * 100)


# ---------- app/requests_example.py ----------

def test_upscale_image_post(monkeypatch):
    """
    Проверяет, что POST уходит на /upscale с полем image и task_id извлекается.
    """
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"task_id": "t1"}

    calls = []

    def fake_post(url, files=None, timeout=None):
        calls.append((url, files))
        return FakeResp()

    monkeypatch.setattr("app.requests_example.requests.post", fake_post)
    from app.requests_example import upscale_image
    tid = upscale_image("http://localhost:5000", "images/lama_300px.png")
    assert tid == "t1"
    assert calls[0][0] == "http://localhost:5000/upscale"
    assert "image" in calls[0][1]


def test_wait_for_result_success(monkeypatch):
    """Опрос до SUCCESS, возврат ссылки на /processed."""
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"status": "SUCCESS", "image": "/processed/t1"}

    monkeypatch.setattr(
        "app.requests_example.requests.get",
        lambda *a, **k: FakeResp()
    )
    from app.requests_example import wait_for_result
    url = wait_for_result(
        "http://localhost:5000",
        "t1",
        poll_interval=0.01,
        max_wait=1
    )
    assert url == "http://localhost:5000/processed/t1"


def test_wait_for_result_failure(monkeypatch):
    """FAILURE -> RuntimeError."""
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"status": "FAILURE", "error": "boom"}

    monkeypatch.setattr(
        "app.requests_example.requests.get",
        lambda *a, **k: FakeResp()
    )
    from app.requests_example import wait_for_result
    with pytest.raises(RuntimeError, match="Задача упала"):
        wait_for_result(
            "http://localhost:5000",
            "t1",
            poll_interval=0.01,
            max_wait=1
        )


def test_wait_for_result_timeout(monkeypatch):
    """Не завершилась за max_wait -> TimeoutError."""
    class FakeResp:
        status_code = 200
        def raise_for_status(self): pass
        def json(self): return {"status": "PENDING"}

    monkeypatch.setattr(
        "app.requests_example.requests.get",
        lambda *a, **k: FakeResp()
    )
    from app.requests_example import wait_for_result
    with pytest.raises(TimeoutError):
        wait_for_result(
            "http://localhost:5000",
            "t1",
            poll_interval=0.01,
            max_wait=1
        )
