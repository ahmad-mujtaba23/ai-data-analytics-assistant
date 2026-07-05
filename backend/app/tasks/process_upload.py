"""Upload processing task — validation, profiling, cleaning, DuckDB ingest."""

from __future__ import annotations

import tempfile
import uuid
from pathlib import Path

from app.core.database import SessionLocal
from app.models.dataset import Dataset, DatasetStatus
from app.models.job import Job, JobStatus
from app.models.metadata import DatasetMetadata
from app.services.cleaning import run_cleaning_pipeline
from app.services.embedding import compute_column_embeddings
from app.services.profiling import profile_csv
from app.services.storage import (
    drop_table_if_exists,
    duckdb_connection,
    staging_table_name,
    table_name,
)
from app.services.validation import validate_csv_file
from app.tasks.worker import celery_app
from app.utils.logger import get_logger, job_id_var
from app.utils.r2_client import download_file, move_file

logger = get_logger(__name__)


def _update_job_and_dataset(
    db,
    job: Job,
    dataset: Dataset,
    *,
    job_status: JobStatus,
    job_progress: int,
    dataset_status: DatasetStatus,
    error_message: str | None = None,
) -> None:
    job.status = job_status.value
    job.progress = job_progress
    job.error_message = error_message
    dataset.status = dataset_status.value
    db.commit()


def _cleanup_duckdb_tables(user_id: str, dataset_id: str) -> None:
    final_table = table_name(user_id, dataset_id)
    staging = staging_table_name(user_id, dataset_id)
    with duckdb_connection() as conn:
        drop_table_if_exists(conn, staging)
        drop_table_if_exists(conn, final_table)


def _build_sanitised_schema(
    original_schema: dict[str, str],
    column_name_mapping: dict[str, str],
) -> dict[str, str]:
    sanitised: dict[str, str] = {}
    for original, dtype in original_schema.items():
        sanitised_name = column_name_mapping.get(original, original)
        sanitised[sanitised_name] = dtype
    return sanitised


@celery_app.task(name="process_upload", bind=True, max_retries=2)
def process_upload(
    self,
    job_id: str,
    dataset_id: str,
    user_id: str,
    r2_key: str,
    filename: str,
) -> None:
    token = job_id_var.set(job_id)
    db = SessionLocal()
    try:
        job_uuid = uuid.UUID(job_id)
        dataset_uuid = uuid.UUID(dataset_id)

        job = db.get(Job, job_uuid)
        dataset = db.get(Dataset, dataset_uuid)
        if not job or not dataset:
            logger.error(
                "process_upload_missing_records",
                dataset_id=dataset_id,
                user_id=user_id,
            )
            return

        _update_job_and_dataset(
            db,
            job,
            dataset,
            job_status=JobStatus.PROCESSING,
            job_progress=10,
            dataset_status=DatasetStatus.PROCESSING,
        )

        validation_result = None
        profile_result = None
        clean_result = None

        with tempfile.TemporaryDirectory() as tmp_dir:
            local_path = Path(tmp_dir) / filename
            download_file(r2_key, str(local_path))

            _update_job_and_dataset(
                db,
                job,
                dataset,
                job_status=JobStatus.PROCESSING,
                job_progress=30,
                dataset_status=DatasetStatus.PROCESSING,
            )

            encoding = "utf-8"
            validation_result = validate_csv_file(local_path)
            if not validation_result.valid:
                quarantine_key = f"quarantine/{user_id}/{filename}"
                move_file(r2_key, quarantine_key)
                dataset.file_path = quarantine_key
                _update_job_and_dataset(
                    db,
                    job,
                    dataset,
                    job_status=JobStatus.FAILED,
                    job_progress=100,
                    dataset_status=DatasetStatus.FAILED,
                    error_message=validation_result.error.message
                    if validation_result.error
                    else "Validation failed",
                )
                logger.warning(
                    "process_upload_validation_failed",
                    dataset_id=dataset_id,
                    error=validation_result.error.message if validation_result.error else None,
                )
                return

            encoding = validation_result.encoding or "utf-8"

            _update_job_and_dataset(
                db,
                job,
                dataset,
                job_status=JobStatus.PROCESSING,
                job_progress=45,
                dataset_status=DatasetStatus.PROCESSING,
            )
            profile_result = profile_csv(local_path, encoding)

            _update_job_and_dataset(
                db,
                job,
                dataset,
                job_status=JobStatus.PROCESSING,
                job_progress=55,
                dataset_status=DatasetStatus.PROCESSING,
            )

            embeddings: dict[str, list[float]] = {}
            try:
                with duckdb_connection() as conn:
                    clean_result = run_cleaning_pipeline(
                        conn,
                        local_path,
                        user_id,
                        dataset_id,
                        encoding,
                    )
                    _update_job_and_dataset(
                        db,
                        job,
                        dataset,
                        job_status=JobStatus.PROCESSING,
                        job_progress=85,
                        dataset_status=DatasetStatus.PROCESSING,
                    )
                    sanitised_schema = _build_sanitised_schema(
                        profile_result.schema,
                        clean_result.column_name_mapping,
                    )
                    try:
                        embeddings = compute_column_embeddings(
                            conn,
                            clean_result.table_name,
                            sanitised_schema,
                        )
                    except Exception as embed_exc:
                        logger.warning(
                            "column_embeddings_failed",
                            dataset_id=dataset_id,
                            error=str(embed_exc),
                        )
                        embeddings = {}
            except Exception as ingest_exc:
                _cleanup_duckdb_tables(user_id, dataset_id)
                raise ingest_exc

            existing_metadata = dataset.metadata_record
            if existing_metadata:
                db.delete(existing_metadata)
                db.flush()

            metadata_row = DatasetMetadata(
                dataset_id=dataset.id,
                schema=sanitised_schema,
                statistics=profile_result.statistics,
                profiling_report=profile_result.profiling_report,
                cleaning_report=clean_result.cleaning_report,
                column_name_mapping=clean_result.column_name_mapping,
                column_embeddings=embeddings,
            )
            db.add(metadata_row)

            dataset.duckdb_table = clean_result.table_name
            dataset.row_count = clean_result.row_count
            dataset.column_count = clean_result.column_count

        _update_job_and_dataset(
            db,
            job,
            dataset,
            job_status=JobStatus.COMPLETED,
            job_progress=100,
            dataset_status=DatasetStatus.READY,
        )
        logger.info(
            "process_upload_completed",
            dataset_id=dataset_id,
            duckdb_table=clean_result.table_name,
            row_count=clean_result.row_count,
            column_count=clean_result.column_count,
            rows_removed=clean_result.cleaning_report.get("rows_removed"),
        )
    except Exception as exc:
        db.rollback()
        logger.exception("process_upload_failed", dataset_id=dataset_id)
        if self.request.retries >= self.max_retries:
            try:
                job = db.get(Job, uuid.UUID(job_id))
                dataset = db.get(Dataset, uuid.UUID(dataset_id))
                if job and dataset:
                    _cleanup_duckdb_tables(user_id, dataset_id)
                    _update_job_and_dataset(
                        db,
                        job,
                        dataset,
                        job_status=JobStatus.FAILED,
                        job_progress=100,
                        dataset_status=DatasetStatus.FAILED,
                        error_message=str(exc),
                    )
            except Exception:
                db.rollback()
        raise self.retry(exc=exc, countdown=2 ** self.request.retries) from exc
    finally:
        db.close()
        job_id_var.reset(token)