import logging

from fastapi import FastAPI, Response, status
from prometheus_fastapi_instrumentator import Instrumentator

from app.db import check_db_ready

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("trendex")

app = FastAPI(title="TrendeX API")

Instrumentator().instrument(app).expose(app)


@app.get("/health/live")
def health_live():
    # 프로세스 생존만 확인한다. DB 등 외부 의존성은 절대 검사하지 않는다.
    return {"status": "ok"}


@app.get("/health/ready")
def health_ready(response: Response):
    try:
        check_db_ready()
        return {"status": "ready"}
    except Exception as exc:
        logger.warning("readiness check failed: %s", exc)
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "not_ready"}


@app.on_event("shutdown")
def on_shutdown():
    logger.info("graceful shutdown")
