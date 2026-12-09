# app/run_celery.sh
celery -A celery_app.celery_app worker -c 4
