from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class DatasetResponse(BaseModel):
    id: UUID
    name: str
    file_path: str
    duckdb_table: str | None
    status: str
    row_count: int | None
    column_count: int | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DatasetListResponse(BaseModel):
    datasets: list[DatasetResponse]
    total: int


class DatasetRename(BaseModel):
    name: str = Field(min_length=1, max_length=255)


class DatasetUploadResponse(BaseModel):
    job_id: UUID
    dataset_id: UUID
    name: str
    status: str
    file_path: str


class MetadataResponse(BaseModel):
    dataset_id: UUID
    schema: dict | None = None
    statistics: dict | None = None
    profiling_report: dict | None = None
    cleaning_report: dict | None = None
    column_name_mapping: dict | None = None