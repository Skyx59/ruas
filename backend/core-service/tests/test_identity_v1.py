import sqlite3
from uuid import uuid4

from fastapi.testclient import TestClient

from conftest import DEMO_PASSWORD
from src.config.database import connection_to, initialize_database
from src.main import create_app
from src.modules.identity.security import PASSWORD_HASHER

PROFILE = "/api/auth/me/profile"
TOKEN = "/api/auth/token"


def test_profile_reports_tier_weight_certification_and_plan(client):
    profile = client.get(PROFILE).json()
    assert set(profile) == {"account", "statistics", "contributor", "plan"}
    assert profile["contributor"] == {
        "tier": "baru",
        "weight": 1.0,
        "certification": {
            "status": "not_certified", "guide_version": None, "score": None,
            "completed_at": None, "retry_available_at": None,
        },
    }
    assert profile["plan"] == {"code": "gratis", "active_until": None}
    assert profile["account"]["email"] is None


V030_USERS = """
CREATE TABLE users (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('USER', 'ADMIN')),
    is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
    created_at TEXT NOT NULL
)
"""


def test_v030_database_upgrades_in_place_and_legacy_accounts_keep_working(settings):
    settings.db_path.parent.mkdir()
    user_id, report_id = str(uuid4()), str(uuid4())
    with sqlite3.connect(settings.db_path) as raw:
        raw.execute(V030_USERS)
        raw.execute(
            "INSERT INTO users VALUES (?, ?, ?, 'USER', 1, '2026-11-24T00:00:00+00:00')",
            (user_id, "legacy.user", PASSWORD_HASHER.hash(DEMO_PASSWORD)),
        )
        raw.execute(
            "CREATE TABLE road_reports (id TEXT PRIMARY KEY NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL, "
            "description TEXT NOT NULL, created_at TEXT NOT NULL)"
        )
        raw.execute(
            "INSERT INTO road_reports VALUES (?, -6.9, 107.6, 'Laporan lama', '2026-11-24T00:00:00+00:00')", (report_id,)
        )

    for _ in range(2):  # idempotent
        initialize_database(settings.db_path)
    with connection_to(settings.db_path) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert {"users", "road_reports", "refresh_tokens", "api_clients", "moderation_logs"} <= tables
        row = connection.execute("SELECT username, email, is_active FROM users WHERE id = ?", (user_id,)).fetchone()
        assert tuple(row) == ("legacy.user", None, 1)
        assert connection.execute("SELECT COUNT(*) FROM road_reports").fetchone()[0] == 1
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []

    with TestClient(create_app(settings)) as client:
        response = client.post(TOKEN, data={"username": "legacy.user", "password": DEMO_PASSWORD})
        assert response.status_code == 200
        assert "refresh_token" in response.json()
        assert client.get(f"/api/road-reports/{report_id}").status_code == 200


def test_email_column_is_unique_but_allows_many_legacy_accounts_without_email(settings, make_user):
    initialize_database(settings.db_path)
    make_user("first.legacy")
    make_user("second.legacy")
    make_user("with.email", email="a@example.test")
    try:
        make_user("duplicate.email", email="a@example.test")
    except sqlite3.IntegrityError as exc:
        assert "users.email" in str(exc)
    else:
        raise AssertionError("duplicate email was stored")


def test_api_clients_created_with_english_kinds_are_rebuilt_without_losing_rows(settings, make_user):
    from src.config.database import connection_to, initialize_database

    initialize_database(settings.db_path)
    admin = make_user("old.admin")
    with connection_to(settings.db_path) as connection:
        connection.execute("DROP TABLE api_clients")
        connection.execute(
            "CREATE TABLE api_clients (id TEXT PRIMARY KEY NOT NULL, name TEXT NOT NULL, "
            "kind TEXT NOT NULL CHECK (kind IN ('partner', 'business', 'integration')), key_prefix TEXT NOT NULL, "
            "key_hash TEXT NOT NULL UNIQUE, scopes TEXT NOT NULL, daily_quota INTEGER NOT NULL CHECK (daily_quota > 0), "
            "usage_day TEXT, requests_today INTEGER NOT NULL DEFAULT 0, total_requests INTEGER NOT NULL DEFAULT 0, "
            "last_used_at TEXT, created_by TEXT REFERENCES users(id) ON DELETE SET NULL, created_at TEXT NOT NULL, "
            "revoked_at TEXT, revoked_by TEXT REFERENCES users(id) ON DELETE SET NULL)"
        )
        for index, kind in enumerate(["partner", "business", "integration"]):
            connection.execute(
                "INSERT INTO api_clients (id, name, kind, key_prefix, key_hash, scopes, daily_quota, requests_today, "
                "total_requests, created_by, created_at) VALUES (?, ?, ?, 'ruas_x', ?, '[]', 5, 2, 7, ?, '2026-12-01T00:00:00.000000+00:00')",
                (str(uuid4()), f"Klien {index}", kind, f"hash{index}", str(admin.id)),
            )
    for _ in range(2):
        initialize_database(settings.db_path)
    with connection_to(settings.db_path) as connection:
        rows = connection.execute("SELECT name, kind, key_hash, requests_today, total_requests, created_by FROM api_clients ORDER BY name").fetchall()
        assert [tuple(row) for row in rows] == [
            ("Klien 0", "mitra", "hash0", 2, 7, str(admin.id)),
            ("Klien 1", "bisnis", "hash1", 2, 7, str(admin.id)),
            ("Klien 2", "integrasi", "hash2", 2, 7, str(admin.id)),
        ]
        assert "'mitra'" in connection.execute("SELECT sql FROM sqlite_master WHERE name = 'api_clients'").fetchone()[0]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
