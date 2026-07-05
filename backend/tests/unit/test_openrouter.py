from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services.openrouter import GeminiClient


@patch("app.services.openrouter.httpx.Client")
def test_embed_texts_sync_returns_vectors(mock_client_cls) -> None:
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "embeddings": [
            {"values": [0.1, 0.2]},
            {"values": [0.3, 0.4]},
        ]
    }
    mock_client_cls.return_value.__enter__.return_value.post.return_value = response

    client = GeminiClient()
    vectors = client.embed_texts_sync(["a", "b"])

    assert vectors == [[0.1, 0.2], [0.3, 0.4]]


@patch("app.services.openrouter.httpx.Client")
def test_embed_texts_sync_empty_input(mock_client_cls) -> None:
    client = GeminiClient()
    assert client.embed_texts_sync([]) == []
    mock_client_cls.return_value.__enter__.return_value.post.assert_not_called()


@patch("app.services.openrouter.httpx.Client")
def test_chat_completion_sync_retries_on_failure(mock_client_cls) -> None:
    ok_response = MagicMock()
    ok_response.raise_for_status.return_value = None
    ok_response.json.return_value = {
        "candidates": [
            {"content": {"parts": [{"text": '{"East": "east"}'}]}}
        ]
    }
    mock_client_cls.return_value.__enter__.return_value.post.side_effect = [
        httpx.HTTPError("temporary"),
        ok_response,
    ]

    client = GeminiClient()
    content = client.chat_completion_sync([{"role": "user", "content": "hi"}])
    assert content == '{"East": "east"}'
    assert mock_client_cls.return_value.__enter__.return_value.post.call_count == 2


@patch("app.services.openrouter.httpx.Client")
def test_post_sync_raises_after_retries_exhausted(mock_client_cls) -> None:
    mock_client_cls.return_value.__enter__.return_value.post.side_effect = httpx.HTTPError(
        "down"
    )
    client = GeminiClient()
    with pytest.raises(RuntimeError, match="Gemini request failed"):
        client.chat_completion_sync([{"role": "user", "content": "hi"}])