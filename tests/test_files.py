"""File uploads with size and type limits, and downloads that resume with Range (api/v2/routes/files.py)."""

import pytest
from cheema import status
from test_v110_features import HOST, _csrf, make_token

from cheema_api_sample.core.problems import FILE_TYPE_NOT_ALLOWED

STAFF = {"authorization": f"Bearer {make_token('staff')}"}
BOUNDARY = "sample-boundary"


def multipart(filename: str, content_type: str, data: bytes, **fields: str) -> tuple[bytes, str]:
    """A multipart/form-data body, as a browser form or ``curl -F`` sends it."""
    parts = [
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        for name, value in fields.items()
    ]
    parts.append(
        f'--{BOUNDARY}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: {content_type}\r\n\r\n".encode()
        + data
        + b"\r\n"
    )
    parts.append(f"--{BOUNDARY}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={BOUNDARY}"


def upload(client, filename="notes.txt", content_type="text/plain", data=b"hello, cheema", auth=STAFF, **fields):
    body, form_type = multipart(filename, content_type, data, **fields)
    return client.post("/api/v2/files/", content=body, headers={**_csrf(client), **auth, "content-type": form_type})


@pytest.fixture
def client():
    from cheema import TestClient

    from cheema_api_sample.main import app

    with TestClient(app) as running:
        yield running


def test_upload_and_download_a_file(client):
    response = upload(client, data=b"0123456789abcdef", note="March invoice")
    assert response.status_code == status.HTTP_201_CREATED, response.text
    stored = response.json()
    assert stored["filename"] == "notes.txt"
    assert stored["size"] == 16
    assert stored["note"] == "March invoice"
    assert stored["uploaded_by"] == "sam"
    assert response.headers["location"] == stored["download_url"]

    download = client.get(stored["download_url"], headers={**HOST, **STAFF})
    assert download.status_code == status.HTTP_200_OK
    assert download.content == b"0123456789abcdef"
    assert download.headers["content-type"].startswith("text/plain")
    assert "notes.txt" in download.headers["content-disposition"]
    assert download.headers["accept-ranges"] == "bytes"
    assert download.headers["x-content-type-options"] == "nosniff"


def test_range_requests_resume_a_download(client):
    stored = upload(client, data=b"0123456789abcdef").json()
    part = client.get(stored["download_url"], headers={**HOST, **STAFF, "range": "bytes=10-"})
    assert part.status_code == status.HTTP_206_PARTIAL_CONTENT
    assert part.content == b"abcdef"
    assert part.headers["content-range"] == "bytes 10-15/16"


def test_a_file_over_the_size_limit_is_refused(client):
    # [uploads] max_file_kb is 512 in config/app.toml.
    response = upload(client, data=b"x" * (513 * 1024))
    assert response.status_code == status.HTTP_413_CONTENT_TOO_LARGE


def test_only_allowed_types_are_stored(client):
    response = upload(client, filename="page.html", content_type="text/html", data=b"<script>alert(1)</script>")
    assert response.status_code == status.HTTP_415_UNSUPPORTED_MEDIA_TYPE
    assert response.json()["type"] == FILE_TYPE_NOT_ALLOWED


def test_empty_files_and_long_notes_are_refused(client):
    assert upload(client, data=b"").status_code == status.HTTP_400_BAD_REQUEST
    assert upload(client, note="x" * 201).status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


def test_a_path_in_the_file_name_is_dropped(client):
    stored = upload(client, filename="../../etc/passwd.txt").json()
    assert stored["filename"] == "passwd.txt"


def test_uploads_and_downloads_are_staff_only(client):
    assert upload(client, auth={}).status_code == status.HTTP_401_UNAUTHORIZED
    viewer = {"authorization": f"Bearer {make_token('viewer')}"}
    assert upload(client, auth=viewer).status_code == status.HTTP_403_FORBIDDEN

    stored = upload(client).json()
    assert client.get(stored["download_url"], headers=HOST).status_code == status.HTTP_401_UNAUTHORIZED


def test_unknown_and_malformed_ids_are_not_found(client):
    missing = client.get("/api/v2/files/" + "0" * 32, headers={**HOST, **STAFF})
    assert missing.status_code == status.HTTP_404_NOT_FOUND
    malformed = client.get("/api/v2/files/..%2F..%2Fsample.db", headers={**HOST, **STAFF})
    assert malformed.status_code in (status.HTTP_404_NOT_FOUND, status.HTTP_422_UNPROCESSABLE_CONTENT)
