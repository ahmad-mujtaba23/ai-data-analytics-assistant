import os
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.dataset import Dataset, DatasetStatus
from app.models.job import Job, JobStatus
from app.models.user import User
from app.tasks.process_upload import process_upload
from app.schemas.dataset import (
    DatasetListResponse,
    DatasetRename,
    DatasetResponse,
    DatasetUploadResponse,
)
from app.services.storage import (
    drop_table_if_exists,
    duckdb_connection,
    staging_table_name,
)
from app.utils.r2_client import delete_file, upload_file

router = APIRouter()

ALLOWED_EXTENSIONS = {".csv"}


def _get_owned_dataset(
    dataset_id: uuid.UUID, user: User, db: Session
) -> Dataset:
    dataset = db.scalar(
        select(Dataset).where(
            Dataset.id == dataset_id,
            Dataset.user_id == user.id,
        )
    )
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )
    return dataset


@router.post("/upload", response_model=DatasetUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_dataset(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetUploadResponse:
    if not file.filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is required",
        )

    _, ext = os.path.splitext(file.filename.lower())
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only CSV files are supported",
        )

    dataset_id = uuid.uuid4()
    r2_key = f"uploads/{current_user.id}/{dataset_id}.csv"

    file.file.seek(0, os.SEEK_END)
    size_bytes = file.file.tell()
    file.file.seek(0)
    max_bytes = settings.MAX_UPLOAD_SIZE_GB * 1024 * 1024 * 1024
    if size_bytes > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.MAX_UPLOAD_SIZE_GB} GB limit",
        )

    if not settings.CELERY_BROKER_URL:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Async processing is unavailable — configure CELERY_BROKER_URL",
        )

    upload_file(r2_key, file.file, content_type=file.content_type or "text/csv")

    dataset = Dataset(
        id=dataset_id,
        user_id=current_user.id,
        name=file.filename,
        file_path=r2_key,
        status=DatasetStatus.PENDING.value,
    )
    job = Job(
        user_id=current_user.id,
        dataset_id=dataset_id,
        status=JobStatus.PENDING.value,
        progress=0,
    )
    db.add(dataset)
    db.add(job)
    db.commit()
    db.refresh(dataset)
    db.refresh(job)

    process_upload.delay(
        str(job.id),
        str(dataset.id),
        str(current_user.id),
        r2_key,
        file.filename,
    )

    return DatasetUploadResponse(
        job_id=job.id,
        dataset_id=dataset.id,
        name=dataset.name,
        status=dataset.status,
        file_path=dataset.file_path,
    )


@router.get("", response_model=DatasetListResponse)
def list_datasets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DatasetListResponse:
    datasets = db.scalars(
        select(Dataset)
        .where(Dataset.user_id == current_user.id)
        .order_by(Dataset.created_at.desc())
    ).all()
    return DatasetListResponse(
        datasets=[DatasetResponse.model_validate(d) for d in datasets],
        total=len(datasets),
    )


@router.get("/{dataset_id}", response_model=DatasetResponse)
def get_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dataset:
    return _get_owned_dataset(dataset_id, current_user, db)


@router.patch("/{dataset_id}", response_model=DatasetResponse)
def rename_dataset(
    dataset_id: uuid.UUID,
    payload: DatasetRename,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Dataset:
    dataset = _get_owned_dataset(dataset_id, current_user, db)
    dataset.name = payload.name
    db.commit()
    db.refresh(dataset)
    return dataset


@router.delete("/{dataset_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dataset(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    dataset = _get_owned_dataset(dataset_id, current_user, db)
    try:
        delete_file(dataset.file_path)
    except Exception:
        pass
    if dataset.duckdb_table:
        try:
            with duckdb_connection() as conn:
                drop_table_if_exists(conn, dataset.duckdb_table)
                drop_table_if_exists(
                    conn,
                    staging_table_name(str(current_user.id), str(dataset.id)),
                )
        except Exception:
            pass
    db.delete(dataset)
    db.commit()