from celery import Celery

from app.core.config import Settings


def create_celery_app(settings: Settings | None = None) -> Celery:
    configuration = settings or Settings()
    celery = Celery(
        "deribit_price_tracker",
        broker=configuration.redis_url,
        backend=configuration.celery_result_backend,
        include=["app.tasks.prices"],
    )
    celery.conf.update(
        timezone="UTC",
        enable_utc=True,
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        beat_schedule={
            "collect-deribit-prices-every-minute": {
                "task": "app.tasks.prices.collect_prices",
                "schedule": 60.0,
                "options": {"expires": 55},
            }
        },
    )
    return celery


celery_app = create_celery_app()
