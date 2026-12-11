# Upscale API

Flask + Celery сервис апскейлинга изображений через EDSR-модель. 
Изображение принимается по HTTP, обрабатывается в фоне воркером, 
результат отдаётся по ссылке — без записи файлов на диск 
(байты живут в GridFS и результате задачи Celery).

### Запуск

```docker-compose build```
```docker-compose up```

### Запрос


```docker compose exec app python /app/app/requests_example.py```

-сохраняет обработанное изображение в директории images




