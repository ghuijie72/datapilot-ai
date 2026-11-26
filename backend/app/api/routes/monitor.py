from datetime import datetime, timezone

from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.core.config import settings
from backend.app.services import monitor
from backend.app.services.datasets import DatasetValidationError

router = APIRouter()


@router.get("/source")
def get_monitor_source():
    return monitor.source_status()


@router.post("/upload")
async def upload_monitor_data(file: UploadFile = File(...)):
    filename = file.filename or "repurchase_data.csv"
    content = await file.read(settings.max_file_bytes + 1)
    await file.close()
    if len(content) > settings.max_file_bytes:
        raise HTTPException(413, "文件不能超过 20 MB。")
    try:
        frame = monitor.load_upload(filename, content)
    except DatasetValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    monitor.set_source(
        frame,
        filename,
        {
            "type": "upload",
            "label": "上传文件",
            "connected": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return monitor.upload_metadata(frame)


@router.post("/connect")
def connect_monitor_data():
    frame = monitor.connect_sql()
    monitor.set_source(
        frame,
        "已连接数据集",
        {
            "type": "sql",
            "label": "数据库 / 数据集查询",
            "connected": True,
            "updated_at": datetime.now(timezone.utc).isoformat(),
        },
    )
    return monitor.upload_metadata(frame)


@router.get("/repurchase")
def get_monitor_repurchase(
    date_start: str | None = None,
    date_end: str | None = None,
    country: str = "ALL",
    channel: str = "ALL",
):
    return monitor.filtered_result(date_start, date_end, country, channel)
