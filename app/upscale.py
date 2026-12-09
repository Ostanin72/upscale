# app/upscale.py
import cv2
import numpy as np
from cv2 import dnn_superres

# Модель загружается один раз при импорте модуля, а не при каждом вызове upscale.
# Если файла нет — упадём сразу с понятной ошибкой, а не молча в рантайме.
import os
_MODEL_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "models", "EDSR_x2.pb")

_scaler = dnn_superres.DnnSuperResImpl_create()
_scaler.readModel(_MODEL_PATH)
_scaler.setModel("edsr", 2)


def upscale(image_bytes: bytes) -> bytes:
    """
    Апскейл изображения из байтов в байты. На диск ничего не пишет.

    :param image_bytes: исходное изображение (PNG/JPEG/...), прочитанное в память
    :return: обработанное изображение в том же формате (байты)
    :raises ValueError: если байты не удалось декодировать как изображение
    """
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_UNCHANGED)
    if image is None:
        raise ValueError("Не удалось декодировать изображение: передан не файл изображения или битые данные")

    result = _scaler.upsample(image)

    # Определяем формат по входным байтам: PNG, JPEG и т.д.
    # imencode пишет в буфер в памяти — на диск не попадает.
    is_png = image_bytes[:8] == b"\x89PNG\r\n\x1a\n"
    ext = ".png" if is_png else ".jpg"
    ok, encoded = cv2.imencode(ext, result)
    if not ok:
        raise ValueError("Не удалось закодировать результат")
    return encoded.tobytes()


def example():
    with open("../images/lama_300px.png", "rb") as f:
        out = upscale(f.read())
    with open("../images/lama_600px.png", "wb") as f:
        f.write(out)

    ## чтобы не сохранять файлы изображений на диск возвращаем байты,
    # которые в дальнейшем можно использовать для передачи, сохранения в БД
    # или выводе на HTML-страницу
    # print(len(out))
    # return out


if __name__ == "__main__":
    example()
