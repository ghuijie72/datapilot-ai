from fastapi import APIRouter, File, HTTPException, UploadFile

from backend.app.core.config import settings
from backend.app.services import datasets

router = APIRouter()


@router.post("/upload")
async def upload_dataset(file: UploadFile = File(...)):
    filename = file.filename or "dataset.csv"
    content = await file.read(settings.max_file_bytes + 1)
    await file.close()
    if len(content) > settings.max_file_bytes:
        raise HTTPException(413, "文件不能超过 20 MB。")
    try:
        frame = datasets.parse_file(filename, content)
    except datasets.DatasetValidationError as exc:
        raise HTTPException(400, str(exc)) from exc
    dataset_id = datasets.register_dataset(filename, frame)
    return {
        "dataset_id": dataset_id,
        "filename": filename,
        "profile": datasets.profile(frame),
        "model_configured": bool(settings.openai_api_key),
    }


@router.get("/dataset/{dataset_id}/sample")
def get_sample(dataset_id: str, limit: int = 50):
    if not 1 <= limit <= 200:
        raise HTTPException(400, "limit 必须在 1 到 200 之间。")
    try:
        _, frame = datasets.get_dataset(dataset_id)
    except datasets.DatasetNotFoundError as exc:
        raise HTTPException(404, "数据集不存在或已过期。") from exc
    return datasets.sample(frame, limit)


@router.delete("/dataset/{dataset_id}")
def delete_dataset(dataset_id: str):
    try:
        datasets.remove_dataset(dataset_id)
    except datasets.DatasetNotFoundError as exc:
        raise HTTPException(404, "数据集不存在或已过期。") from exc
    return {"ok": True}
