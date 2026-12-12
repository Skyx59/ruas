"""Foto laporan (P2): satu JPG per laporan, maksimal 500 KB, di volume terpisah, total 2 GB."""
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from src.config.database import connection_to
from src.modules.identity.models import Role
from src.modules.road_conditions import photos as photos_module
from src.modules.road_conditions.constants import PHOTO_MAX_BYTES

LAT, LON = -6.9147, 107.6098
JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 2048 + b"\xff\xd9"


@pytest.fixture
def people(anonymous, make_user):
    security = anonymous.app.state.identity_security

    def account(name, role=Role.USER):
        user = make_user(name, role)
        return SimpleNamespace(id=user.id, headers={"Authorization": f"Bearer {security.issue_access(user.id)}"})

    return account


def create_report(client, user, kind="flood"):
    body = {"latitude": LAT, "longitude": LON, "description": "Genangan uji foto", "incident_type": kind, "severity": "medium",
            "position": {"latitude": LAT, "longitude": LON, "accuracy_meters": 10}}
    response = client.post("/api/road-reports", json=body, headers=user.headers)
    assert response.status_code == 201, response.text
    return response.json()


def upload(client, user, report_id, data=JPEG, content_type="image/jpeg"):
    return client.post(f"/api/road-reports/{report_id}/photo", files={"photo": ("laporan.jpg", data, content_type)}, headers=user.headers)


def photo_path(client, report_id):
    return client.app.state.photos._path(report_id)


def test_owner_uploads_and_anyone_reads_the_photo(anonymous, people):
    owner = people("pelapor")
    report = create_report(anonymous, owner)
    response = upload(anonymous, owner, report["id"])
    assert response.status_code == 201
    assert response.json() == {"report_id": report["id"], "bytes": len(JPEG)}
    photo = anonymous.get(f"/api/road-reports/{report['id']}/photo")
    assert photo.status_code == 200 and photo.content == JPEG and photo.headers["content-type"] == "image/jpeg"
    detail = anonymous.get(f"/api/incidents/{report['incident_id']}").json()
    assert detail["reports"][0]["has_photo"] is True
    assert photo_path(anonymous, report["id"]).exists()


def test_photo_is_kept_outside_the_database(anonymous, people, settings):
    owner = people("pelapor")
    report = create_report(anonymous, owner)
    upload(anonymous, owner, report["id"])
    assert photo_path(anonymous, report["id"]).parent == settings.db_path.parent / "photos"
    with connection_to(settings.db_path) as connection:
        row = connection.execute("SELECT photo_bytes FROM road_reports WHERE id = ?", (report["id"],)).fetchone()
    assert row["photo_bytes"] == len(JPEG)


def test_replacing_keeps_a_single_photo(anonymous, people):
    owner = people("pelapor")
    report = create_report(anonymous, owner)
    upload(anonymous, owner, report["id"])
    second = b"\xff\xd8\xff\xe1" + b"\x01" * 100
    assert upload(anonymous, owner, report["id"], second).status_code == 201
    assert anonymous.get(f"/api/road-reports/{report['id']}/photo").content == second


@pytest.mark.parametrize(("data", "content_type", "status"), [
    (b"\x89PNG\r\n" + b"\x00" * 100, "image/png", 415),
    (b"\x89PNG\r\n" + b"\x00" * 100, "image/jpeg", 415),
    (JPEG, "image/png", 415),
    (b"\xff\xd8\xff" + b"\x00" * PHOTO_MAX_BYTES, "image/jpeg", 413),
])
def test_only_jpeg_up_to_500_kb(anonymous, people, data, content_type, status):
    owner = people("pelapor")
    report = create_report(anonymous, owner)
    assert upload(anonymous, owner, report["id"], data, content_type).status_code == status


def test_only_the_reporter_can_upload(anonymous, people):
    owner, other, admin = people("pelapor"), people("orang.lain"), people("moderator", Role.ADMIN)
    report = create_report(anonymous, owner)
    assert upload(anonymous, other, report["id"]).status_code == 403
    assert upload(anonymous, admin, report["id"]).status_code == 403
    assert anonymous.post(f"/api/road-reports/{report['id']}/photo", files={"photo": ("a.jpg", JPEG, "image/jpeg")}).status_code == 401
    assert upload(anonymous, owner, "00000000-0000-4000-8000-000000000000").status_code == 404


def test_spam_removal_deletes_the_photo(anonymous, people):
    owner, admin = people("pelapor"), people("moderator", Role.ADMIN)
    report = create_report(anonymous, owner)
    upload(anonymous, owner, report["id"])
    response = anonymous.patch(f"/api/road-reports/{report['id']}/moderation", json={"status": "spam", "reason": "Foto iklan, bukan jalan"}, headers=admin.headers)
    assert response.status_code == 204
    assert anonymous.get(f"/api/road-reports/{report['id']}/photo").status_code == 404
    assert not photo_path(anonymous, report["id"]).exists()


def test_photo_of_an_expired_incident_is_deleted_when_read(anonymous, people, settings):
    owner = people("pelapor")
    report = create_report(anonymous, owner, kind="traffic")
    upload(anonymous, owner, report["id"])
    old = (datetime.fromisoformat(report["created_at"]) - timedelta(hours=3)).isoformat(timespec="microseconds")
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE road_reports SET created_at = ? WHERE id = ?", (old, report["id"]))
        connection.execute("UPDATE incidents SET created_at = ?, last_activity_at = ? WHERE id = ?", (old, old, report["incident_id"]))
    assert anonymous.get(f"/api/road-reports/{report['id']}/photo").status_code == 404
    assert not photo_path(anonymous, report["id"]).exists()
    assert upload(anonymous, owner, report["id"]).status_code == 409


def test_full_storage_refuses_new_photos(anonymous, people, monkeypatch):
    owner = people("pelapor")
    first, second = create_report(anonymous, owner), create_report(anonymous, owner, kind="traffic")
    monkeypatch.setattr(photos_module, "PHOTO_TOTAL_MAX_BYTES", len(JPEG) + 10)
    assert upload(anonymous, owner, first["id"]).status_code == 201
    response = upload(anonymous, owner, second["id"])
    assert response.status_code == 507 and response.json()["error"]["code"] == "insufficient_storage"
    assert upload(anonymous, owner, first["id"]).status_code == 201  # replacing your own photo still fits


def test_hand_built_multipart_body_from_the_mobile_app_is_accepted(anonymous, people):
    # Bentuk body yang sama persis dengan multipartJpeg() di mobile (expo/fetch tidak mendukung FormData uri).
    owner = people("pelapor.manual")
    report = create_report(anonymous, owner)
    boundary = "ruas-18c2f0a1b2c3d4e5"
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"photo\"; filename=\"laporan.jpg\"\r\n"
            f"Content-Type: image/jpeg\r\n\r\n").encode() + JPEG + f"\r\n--{boundary}--\r\n".encode()
    response = anonymous.post(f"/api/road-reports/{report['id']}/photo", content=body,
                              headers={**owner.headers, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    assert response.status_code == 201, response.text
    assert anonymous.get(f"/api/road-reports/{report['id']}/photo").content == JPEG
