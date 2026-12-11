# app/requests_example.py
import os
import time

import requests


PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))


def upscale_image(
        api_url: str,
        image_rel_path: str,
        field_name: str = "image",
        timeout: int = 30
) -> str:
    """Отправляет изображение, возвращает task_id."""
    url = f"{api_url.rstrip('/')}/upscale"

    image_path = os.path.join(PROJECT_ROOT, image_rel_path)

    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Файл не найден: {image_path}")

    with open(image_path, "rb") as f:
        file = {field_name: (os.path.basename(image_path), f)}
        response = requests.post(url, files=file, timeout=timeout)

    response.raise_for_status()
    data = response.json()
    if "task_id" not in data:
        raise ValueError(f"Ожидался task_id в ответе, получено: {data}")
    return data["task_id"]


def wait_for_result(
        api_url: str,
        task_id: str,
        poll_interval: float = 5.0,
        max_wait: int = 300
) -> str:
    """Опрашивает статус, возвращает ссылку на готовый файл."""
    url = f"{api_url.rstrip('/')}/tasks/{task_id}"
    deadline = time.monotonic() + max_wait
    status = None
    while time.monotonic() < deadline:
        print(f"Ожидаем результат, пока {status}")
        response = requests.get(url, timeout=1)
        response.raise_for_status()
        payload = response.json()

        status = payload.get("status", "")
        if status == "SUCCESS":
            if "image" not in payload:
                raise ValueError(f"Нет ссылки на файл в ответе: {payload}")
            return f"{api_url.rstrip('/')}{payload['image']}"

            # чтобы не сохранять файлы изображений на диск возвращаем байты,
            # которые в дальнейшем можно использовать для передачи
            # или выводе на HTML-страницу
            # r = requests.get(f"{api_url.rstrip('/')}/processed/{task_id}")
            # result_bytes = r.content
            # print(f"Получено {len(result_bytes)} байт результата")
            # return result_bytes

        if status == "FAILURE":
            raise RuntimeError(
                f"Задача упала: {payload.get('error', 'без деталей')}"
            )

        time.sleep(poll_interval)

    raise TimeoutError(f"Задача {task_id} не завершилась за {max_wait} с")


def download_result(file_url: str, save_path: str):
    """Скачивает готовое изображение и сохраняет на диск."""
    # Создаём папку, если её нет
    os.makedirs(os.path.dirname(save_path), exist_ok=True)

    response = requests.get(f"{file_url}")
    response.raise_for_status()

    with open(save_path, "wb") as f:
        f.write(response.content)
    print(f"Результат сохранён в {save_path}")
    return save_path


if __name__ == "__main__":
    api = "http://localhost:5000"
    task_id = upscale_image(api, "images/lama_300px.png")
    print(f"Задача запущена, id: {task_id}")

    file_url = wait_for_result(api, task_id)

    out = download_result(file_url, f"{PROJECT_ROOT}/images/lama_600px.png")
    print(f"Готово: {out}")
