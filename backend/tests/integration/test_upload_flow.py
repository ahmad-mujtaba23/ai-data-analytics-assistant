import json
import uuid
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.dataset import Dataset
from app.models.job import Job
from app.models.metadata import DatasetMetadata
from app.models.user import User
from app.services.storage import duckdb_connection, get_table_stats, table_name
from app.tasks.process_upload import process_upload

pytestmark = pytest.mark.integration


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


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def auth_headers(db_session):
    user = User(
        id=uuid.uuid4(),
        email="upload-flow@example.com",
        hashed_password=hash_password("password123"),
        full_name="Upload Flow",
    )
    db_session.add(user)
    db_session.commit()
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


@patch("app.api.v1.datasets.process_upload.delay")
@patch("app.api.v1.datasets.upload_file")
def test_upload_returns_job_id_and_enqueues_task(
    mock_upload_file,
    mock_delay,
    client,
    auth_headers,
    db_session,
):
    files = {"file": ("sample.csv", "name,value\nalice,1\n", "text/csv")}
    response = client.post("/api/v1/datasets/upload", files=files, headers=auth_headers)

    assert response.status_code == 201
    payload = response.json()
    assert payload["job_id"]
    assert payload["dataset_id"]
    assert payload["status"] == "pending"
    mock_upload_file.assert_called_once()
    mock_delay.assert_called_once()

    job_response = client.get(f"/api/v1/jobs/{payload['job_id']}", headers=auth_headers)
    assert job_response.status_code == 200
    assert job_response.json()["status"] == "pending"


@pytest.fixture
def duckdb_path(tmp_path, monkeypatch):
    path = tmp_path / "test.duckdb"
    monkeypatch.setattr("app.services.storage.settings.DUCKDB_PATH", str(path))
    monkeypatch.setattr("app.services.cleaning.settings.DUCKDB_PATH", str(path))
    return path


def _mock_gemini_client(mock_factory, column_count: int = 2):
    mock_client = mock_factory.return_value
    mock_client.chat_completion_sync.return_value = json.dumps({})
    mock_client.embed_texts_sync.return_value = [[0.1, 0.2] for _ in range(column_count)]
    return mock_client


@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_upload_ingests_into_duckdb(
    mock_session_local,
    mock_download_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    db_session,
    duckdb_path,
):
    _mock_gemini_client(mock_cleaning_openrouter)
    _mock_gemini_client(mock_embedding_openrouter)
    user = User(
        id=uuid.uuid4(),
        email="duckdb-ingest@example.com",
        hashed_password=hash_password("password123"),
    )
    dataset = Dataset(
        id=uuid.uuid4(),
        user_id=user.id,
        name="ingest.csv",
        file_path=f"uploads/{user.id}/ingest.csv",
        status="pending",
    )
    job = Job(
        id=uuid.uuid4(),
        user_id=user.id,
        dataset_id=dataset.id,
        status="pending",
        progress=0,
    )
    db_session.add_all([user, dataset, job])
    db_session.commit()

    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]

    def fake_download(key: str, dest_path: str) -> None:
        from pathlib import Path

        Path(dest_path).write_text("name,value\nalice,1\nbob,2\n", encoding="utf-8")

    mock_download_file.side_effect = fake_download

    process_upload.run(
        str(job.id),
        str(dataset.id),
        str(user.id),
        dataset.file_path,
        dataset.name,
    )

    db_session.refresh(dataset)
    db_session.refresh(job)
    expected_table = table_name(str(user.id), str(dataset.id))

    assert job.status == "completed"
    assert dataset.status == "ready"
    assert dataset.duckdb_table == expected_table
    assert dataset.row_count == 2
    assert dataset.column_count == 2

    with duckdb_connection() as conn:
        assert get_table_stats(conn, expected_table) == (2, 2)


@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_metadata_endpoint_returns_reports(
    mock_session_local,
    mock_download_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    client,
    auth_headers,
    db_session,
    duckdb_path,
):
    _mock_gemini_client(mock_cleaning_openrouter)
    _mock_gemini_client(mock_embedding_openrouter)

    user = db_session.query(User).filter_by(email="upload-flow@example.com").one()
    dataset = Dataset(
        id=uuid.uuid4(),
        user_id=user.id,
        name="meta.csv",
        file_path=f"uploads/{user.id}/meta.csv",
        status="pending",
    )
    job = Job(
        id=uuid.uuid4(),
        user_id=user.id,
        dataset_id=dataset.id,
        status="pending",
        progress=0,
    )
    db_session.add_all([dataset, job])
    db_session.commit()

    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]

    def fake_download(key: str, dest_path: str) -> None:
        from pathlib import Path

        Path(dest_path).write_text(
            "Customer Name,region\nEast,1\nEAST,2\n",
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

    response = client.get(f"/api/v1/datasets/{dataset.id}/metadata", headers=auth_headers)
    assert response.status_code == 200
    payload = response.json()
    assert payload["profiling_report"]
    assert payload["cleaning_report"]
    assert payload["column_name_mapping"]
    assert "column_embeddings" not in payload


def test_metadata_endpoint_404_when_missing(client, auth_headers, db_session):
    user = db_session.query(User).filter_by(email="upload-flow@example.com").one()
    dataset = Dataset(
        id=uuid.uuid4(),
        user_id=user.id,
        name="no-meta.csv",
        file_path="uploads/no-meta.csv",
        status="pending",
    )
    db_session.add(dataset)
    db_session.commit()

    response = client.get(f"/api/v1/datasets/{dataset.id}/metadata", headers=auth_headers)
    assert response.status_code == 404


@pytest.mark.slow
@patch("app.services.embedding.get_gemini_client")
@patch("app.services.cleaning.get_gemini_client")
@patch("app.tasks.process_upload.download_file")
@patch("app.tasks.process_upload.SessionLocal")
def test_upload_ingests_100k_rows(
    mock_session_local,
    mock_download_file,
    mock_cleaning_openrouter,
    mock_embedding_openrouter,
    db_session,
    duckdb_path,
    tmp_path,
    monkeypatch,
):
    _mock_gemini_client(mock_cleaning_openrouter)
    _mock_gemini_client(mock_embedding_openrouter, column_count=2)
    monkeypatch.setattr("app.services.cleaning.settings.CHUNK_ROW_COUNT", 100_000)

    user = User(
        id=uuid.uuid4(),
        email="large-ingest@example.com",
        hashed_password=hash_password("password123"),
    )
    dataset = Dataset(
        id=uuid.uuid4(),
        user_id=user.id,
        name="large.csv",
        file_path=f"uploads/{user.id}/large.csv",
        status="pending",
    )
    job = Job(
        id=uuid.uuid4(),
        user_id=user.id,
        dataset_id=dataset.id,
        status="pending",
        progress=0,
    )
    db_session.add_all([user, dataset, job])
    db_session.commit()

    mock_session_local.return_value = db_session
    db_session.close = lambda: None  # type: ignore[method-assign]

    large_csv = tmp_path / "large.csv"
    with large_csv.open("w", encoding="utf-8") as handle:
        handle.write("id,value\n")
        for i in range(100_001):
            handle.write(f"{i},{i}\n")

    def fake_download(key: str, dest_path: str) -> None:
        from pathlib import Path

        Path(dest_path).write_bytes(large_csv.read_bytes())

    mock_download_file.side_effect = fake_download

    process_upload.run(
        str(job.id),
        str(dataset.id),
        str(user.id),
        dataset.file_path,
        dataset.name,
    )

    db_session.refresh(dataset)
    assert dataset.status == "ready"
    assert dataset.row_count == 100_001