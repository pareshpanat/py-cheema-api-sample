from __future__ import annotations

from datetime import datetime

from cheema import Model


class StoredFile(Model):
    id: str
    filename: str
    content_type: str
    size: int
    note: str | None = None
    uploaded_by: str
    uploaded_at: datetime
    download_url: str
