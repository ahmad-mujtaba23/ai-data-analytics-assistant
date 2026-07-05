from jose import JWTError

from app.core.security import (
    TOKEN_TYPE_ACCESS,
    TOKEN_TYPE_REFRESH,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    validate_token_type,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    hashed = hash_password("secure-password")
    assert verify_password("secure-password", hashed)
    assert not verify_password("wrong-password", hashed)


def test_access_token_payload() -> None:
    token = create_access_token("user-123")
    payload = decode_token(token)
    assert payload["sub"] == "user-123"
    assert payload["type"] == TOKEN_TYPE_ACCESS
    assert validate_token_type(payload, TOKEN_TYPE_ACCESS) == "user-123"


def test_refresh_token_type_validation() -> None:
    token = create_refresh_token("user-456")
    payload = decode_token(token)
    assert payload["type"] == TOKEN_TYPE_REFRESH

    try:
        validate_token_type(payload, TOKEN_TYPE_ACCESS)
        raise AssertionError("Expected JWTError")
    except JWTError:
        pass