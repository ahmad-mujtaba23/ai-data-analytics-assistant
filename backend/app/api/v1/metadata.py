import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.dataset import Dataset
from app.models.metadata import DatasetMetadata
from app.models.user import User
from app.schemas.dataset import MetadataResponse

router = APIRouter()


@router.get("/{dataset_id}/metadata", response_model=MetadataResponse)
def get_dataset_metadata(
    dataset_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MetadataResponse:
    dataset = db.scalar(
        select(Dataset).where(
            Dataset.id == dataset_id,
            Dataset.user_id == current_user.id,
        )
    )
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Dataset not found",
        )

    metadata = db.scalar(
        select(DatasetMetadata).where(DatasetMetadata.dataset_id == dataset_id)
    )
    if not metadata:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Metadata not available yet",
        )

    return MetadataResponse(
        dataset_id=dataset_id,
        schema=metadata.schema,
        statistics=metadata.statistics,
        profiling_report=metadata.profiling_report,
        cleaning_report=metadata.cleaning_report,
        column_name_mapping=metadata.column_name_mapping,
    )