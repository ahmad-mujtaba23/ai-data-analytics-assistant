import json
import uuid
from pathlib import Path
from unittest.mock import patch

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models.dataset import Dataset, DatasetStatus
from app.models.job import Job, JobStatus
from app.models.metadata import DatasetMetadata
from app.models.user import User
from app.services.storage import duckdb_connection, table_exists
from app.tasks.process_upload import process_upload


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    monkeypatch.setattr("app.services.cleaning.settings.DUCKDB_PATH", str(path))
    return path


@compiles(JSONB, "sqlite")
def compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _mock_gemini_client(mock_factory):
    mock_client = mock_factory.return_value
    mock_client.chat_completion_sync.return_value = json.dumps({"East": "east"})
    mock_client.embed_texts_sync.return_value = [[0.1, 0.2], [0.3, 0.4]]
    return mock_client


def _seed_job(db_session, filename: str = "sample.csv"):
    user = User(
        id=uuid.uuid4(),
        email="worker@example.com",
        hashed_password="hashed",
    )
    dataset = Dataset(
        id=uuid.uuid4(),
        user_id=user.id,
        name=filename,
        file_path=f"uploads/{user.id}/{uuid.uuid4()}.csv",
        status=DatasetStatus.PENDING.value,
    )
    job = Job(
        id=uuid.uuid4(),
        user_id=user.id,
        dataset_id=dataset.id,
        status=JobStatus.PENDING.value,
        progress=0,
    )
    db_session.add_all([user, dataset, job])
    db_session.commit()
    return user, dataset, job


@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.move_file")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_process_upload_creates_metadata_and_ready_dataset(
    mock_session_local,
    mock_download_file,
    mock_move_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    db_session,
    duckdb_path,
):
    _mock_gemini_client(mock_cleaning_openrouter)
    _mock_gemini_client(mock_embedding_openrouter)
    user, dataset, job = _seed_job(db_session)
    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]

    def fake_download(key: str, dest_path: str) -> None:
        Path(dest_path).write_text(
            "Customer Name,value\nalice,1\n",
            encoding="utf-8",
        )

    mock_download_file.side_effect = fake_download

    process_upload.run(
        str(job.id),
        str(dataset.id),
        str(user.id),
        dataset.file_path,
        dataset.name,
    )

    db_session.refresh(job)
    db_session.refresh(dataset)
    metadata = db_session.query(DatasetMetadata).filter_by(dataset_id=dataset.id).one()

    assert job.status == JobStatus.COMPLETED.value
    assert dataset.status == DatasetStatus.READY.value
    assert dataset.duckdb_table
    assert dataset.row_count == 1
    assert metadata.profiling_report is not None
    assert metadata.cleaning_report is not None
    assert metadata.column_name_mapping is not None
    assert metadata.column_embeddings is not None
    assert "column_embeddings" not in metadata.__dict__ or metadata.column_embeddings
    with duckdb_connection() as conn:
        assert table_exists(conn, dataset.duckdb_table) is True
    mock_move_file.assert_not_called()


@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.move_file")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_process_upload_succeeds_when_embeddings_fail(
    mock_session_local,
    mock_download_file,
    mock_move_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    db_session,
    duckdb_path,
):
    _mock_gemini_client(mock_cleaning_openrouter)
    mock_embedding_openrouter.return_value.embed_texts_sync.side_effect = RuntimeError(
        "Gemini unavailable"
    )

    user, dataset, job = _seed_job(db_session)
    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]

    def fake_download(key: str, dest_path: str) -> None:
        Path(dest_path).write_text("name,value\nalice,1\n", encoding="utf-8")

    mock_download_file.side_effect = fake_download

    process_upload.run(
        str(job.id),
        str(dataset.id),
        str(user.id),
        dataset.file_path,
        dataset.name,
    )

    db_session.refresh(job)
    db_session.refresh(dataset)
    metadata = db_session.query(DatasetMetadata).filter_by(dataset_id=dataset.id).one()
    assert job.status == JobStatus.COMPLETED.value
    assert dataset.status == DatasetStatus.READY.value
    assert metadata.column_embeddings == {}


@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.move_file")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_process_upload_quarantines_invalid_file(
    mock_session_local,
    mock_download_file,
    mock_move_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    db_session,
):
    user, dataset, job = _seed_job(db_session, filename="empty.csv")
    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]
    mock_move_file.return_value = f"quarantine/{user.id}/empty.csv"

    def fake_download(key: str, dest_path: str) -> None:
        Path(dest_path).write_bytes(b"")

    mock_download_file.side_effect = fake_download

    process_upload.run(
        str(job.id),
        str(dataset.id),
        str(user.id),
        dataset.file_path,
        dataset.name,
    )

    db_session.refresh(job)
    db_session.refresh(dataset)
    assert job.status == JobStatus.FAILED.value
    assert dataset.status == DatasetStatus.FAILED.value
    assert db_session.query(DatasetMetadata).filter_by(dataset_id=dataset.id).count() == 0
    mock_move_file.assert_called_once()