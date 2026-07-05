from pydantic import BaseModel


class ExportResponse(BaseModel):
    download_url: str
    expires_in_seconds: int = 3600
    compressed: bool = False