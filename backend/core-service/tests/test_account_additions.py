"""Tambahan v1.0.0: nama akun, ganti password, reset password lewat CLI, daftar laporan
per kejadian (pelapor hanya untuk ADMIN), dan progres menuju Terpercaya."""
import json
import sqlite3
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from conftest import DEMO_PASSWORD
from src.config.database import connection_to, initialize_database
from src.main import create_app
from src.modules.credibility.constants import DISPUTED_RATIO_LIMIT, TRUSTED_MIN_SUPPORTED_REPORTS
from src.modules.identity.constants import LOGIN_MAX_ATTEMPTS_PER_ACCOUNT
from src.modules.identity.models import Role

ME = "/api/auth/me"
PASSWORD = "/api/auth/me/password"
TOKEN = "/api/auth/token"
REFRESH = "/api/auth/refresh"
REPORTS = "/api/road-reports"
INCIDENTS = "/api/incidents"
NEW_PASSWORD = "kata-sandi-baru-yang-panjang"
LAT, LON = -6.9147, 107.6098


def login(client, username, password=DEMO_PASSWORD):
    return client.post(TOKEN, data={"username": username, "password": password})


def bearer(pair):
    return {"Authorization": f"Bearer {pair['access_token']}"}


# --- nama akun ------------------------------------------------------------------------------


def test_display_name_can_be_changed_by_the_owner(anonymous):
    created = anonymous.post("/api/auth/register", json={"email": "sari@example.test", "password": DEMO_PASSWORD, "display_name": "  Sari  "})
    assert created.json()["display_name"] == "Sari"
    headers = bearer(login(anonymous, "sari@example.test").json())
    response = anonymous.patch(ME, json={"display_name": "Sari Kusuma"}, headers=headers)
    assert response.status_code == 200
    assert response.json()["display_name"] == "Sari Kusuma"
    assert anonymous.get(ME, headers=headers).json()["display_name"] == "Sari Kusuma"
    assert anonymous.get("/api/auth/me/profile", headers=headers).json()["account"]["display_name"] == "Sari Kusuma"


@pytest.mark.parametrize("payload", [{"display_name": ""}, {"display_name": "   "}, {"display_name": "x" * 51}, {}, {"display_name": "Ok", "role": "ADMIN"}])
def test_invalid_display_name_is_rejected(client, payload):
    assert client.patch(ME, json=payload).status_code == 422


def test_display_name_needs_a_session(anonymous):
    assert anonymous.patch(ME, json={"display_name": "Siapa"}).status_code == 401


def test_legacy_accounts_have_no_display_name_until_set(client):
    assert client.get(ME).json()["display_name"] is None


# --- ganti password -------------------------------------------------------------------------


def test_password_change_revokes_every_refresh_token(anonymous, make_user, settings):
    make_user("pass.user")
    first, second = login(anonymous, "pass.user").json(), login(anonymous, "pass.user").json()
    response = anonymous.post(PASSWORD, json={"current_password": DEMO_PASSWORD, "new_password": NEW_PASSWORD}, headers=bearer(first))
    assert response.status_code == 204
    for pair in (first, second):
        assert anonymous.post(REFRESH, json={"refresh_token": pair["refresh_token"]}).status_code == 401
    assert login(anonymous, "pass.user").status_code == 401
    assert login(anonymous, "pass.user", NEW_PASSWORD).status_code == 200
    with connection_to(settings.db_path) as connection:
        reasons = {row[0] for row in connection.execute("SELECT revoked_reason FROM refresh_tokens WHERE revoked_reason IS NOT NULL")}
    assert reasons == {"password_changed"}


def test_wrong_current_password_is_403_not_401(client):
    response = client.post(PASSWORD, json={"current_password": "salah-sekali-bukan-ini", "new_password": NEW_PASSWORD})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


@pytest.mark.parametrize("new_password", ["pendek", "x" * 129, DEMO_PASSWORD])
def test_new_password_must_be_valid_and_different(client, new_password):
    assert client.post(PASSWORD, json={"current_password": DEMO_PASSWORD, "new_password": new_password}).status_code == 422


def test_password_change_shares_the_login_budget(client):
    # The fixture's own login already used one attempt of the same per-account budget.
    for _ in range(LOGIN_MAX_ATTEMPTS_PER_ACCOUNT - 1):
        assert client.post(PASSWORD, json={"current_password": "tebakan-yang-salah", "new_password": NEW_PASSWORD}).status_code == 403
    blocked = client.post(PASSWORD, json={"current_password": DEMO_PASSWORD, "new_password": NEW_PASSWORD})
    assert blocked.status_code == 429
    assert int(blocked.headers["retry-after"]) > 0


# --- reset password lewat CLI ---------------------------------------------------------------


@pytest.fixture
def cli_env(settings, monkeypatch):
    from src.modules.identity import cli

    initialize_database(settings.db_path)
    monkeypatch.setenv("RUAS_DB_PATH", str(settings.db_path))
    monkeypatch.setenv("RUAS_JWT_SECRET", settings.jwt_secret.get_secret_value())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli, "getpass", lambda prompt: NEW_PASSWORD)
    return cli


def test_admin_resets_a_forgotten_password_and_it_is_logged(anonymous, make_user, settings, cli_env, capsys):
    admin = make_user("ops.admin", Role.ADMIN, email="ops@example.test")
    user = make_user("lupa.user", email="lupa@example.test")
    old = login(anonymous, "lupa@example.test").json()
    cli_env.main(["reset-password", "LUPA@example.test", "--admin", "ops@example.test", "--reason", "Verifikasi KTM di sekretariat"])
    assert "1 session(s) signed out" in capsys.readouterr().out
    assert anonymous.post(REFRESH, json={"refresh_token": old["refresh_token"]}).status_code == 401
    assert login(anonymous, "lupa@example.test").status_code == 401
    assert login(anonymous, "lupa@example.test", NEW_PASSWORD).status_code == 200
    with connection_to(settings.db_path) as connection:
        log = dict(connection.execute("SELECT * FROM moderation_logs").fetchone())
        reason = connection.execute("SELECT revoked_reason FROM refresh_tokens WHERE revoked_reason IS NOT NULL").fetchone()[0]
    assert (log["actor_id"], log["action"], log["target_id"], log["reason"]) == (str(admin.id), "user.password_reset", str(user.id), "Verifikasi KTM di sekretariat")
    assert json.loads(log["details"]) == {"refresh_tokens_revoked": 1}
    assert reason == "password_reset"


@pytest.mark.parametrize(("admin", "message"), [("biasa@example.test", "active ADMIN"), ("tidak.ada@example.test", "active ADMIN")])
def test_reset_needs_an_active_admin(make_user, cli_env, capsys, admin, message):
    make_user("biasa.user", email="biasa@example.test")
    with pytest.raises(SystemExit) as exit_info:
        cli_env.main(["reset-password", "biasa@example.test", "--admin", admin, "--reason", "Permintaan pemilik akun"])
    assert exit_info.value.code == 1
    assert message in capsys.readouterr().err


def test_reset_needs_a_reason_and_a_known_account(make_user, cli_env, capsys):
    make_user("ops.admin", Role.ADMIN, email="ops@example.test")
    with pytest.raises(SystemExit) as exit_info:
        cli_env.main(["reset-password", "siapa@example.test", "--admin", "ops@example.test", "--reason", "abc"])
    assert exit_info.value.code == 2
    with pytest.raises(SystemExit) as exit_info:
        cli_env.main(["reset-password", "siapa@example.test", "--admin", "ops@example.test", "--reason", "Permintaan pemilik"])
    assert exit_info.value.code == 1
    assert "Account not found." in capsys.readouterr().err


def test_cli_creates_account_with_display_name(settings, cli_env, capsys):
    cli_env.main(["petugas.lapangan", "--email", "petugas@example.test", "--display-name", "Petugas Lapangan"])
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT display_name FROM users").fetchone()[0] == "Petugas Lapangan"


# --- laporan di dalam kejadian --------------------------------------------------------------


@pytest.fixture
def people(anonymous, make_user):
    security = anonymous.app.state.identity_security

    def account(name, role=Role.USER, display_name=None):
        user = make_user(name, role)
        if display_name:
            anonymous.app.state.user_repository.set_display_name(user.id, display_name)
        return SimpleNamespace(id=user.id, headers={"Authorization": f"Bearer {security.issue_access(user.id)}"})

    return account


def post(client, user, description="Air setinggi mata kaki", severity="medium", lat=LAT):
    return client.post(REPORTS, json={"latitude": lat, "longitude": LON, "description": description, "incident_type": "flood", "severity": severity,
                                     "position": {"latitude": lat, "longitude": LON, "accuracy_meters": 10}}, headers=user.headers).json()


def test_incident_lists_reports_without_identity_for_public_and_users(anonymous, people):
    dimas, sinta, viewer = people("dimas", display_name="Dimas A."), people("sinta", display_name="Sinta N."), people("viewer")
    first = post(anonymous, dimas, "Air setinggi mata kaki di lajur kiri")
    post(anonymous, sinta, "Genangan dekat halte", severity="high")
    for headers in (None, viewer.headers, dimas.headers):
        detail = anonymous.get(f"{INCIDENTS}/{first['incident_id']}", headers=headers)
        assert detail.status_code == 200
        body = detail.json()
        assert [report["description"] for report in body["reports"]] == ["Air setinggi mata kaki di lajur kiri", "Genangan dekat halte"]
        assert all(report["reporter"] is None and report["has_photo"] is False for report in body["reports"])
        text = detail.text
        assert "Dimas" not in text and "Sinta" not in text and str(dimas.id) not in text and str(sinta.id) not in text


def test_admin_sees_reporters_with_level_and_refuted_ratio(anonymous, people):
    admin, dimas = people("moderator", Role.ADMIN), people("dimas", display_name="Dimas A.")
    created = post(anonymous, dimas)
    report = anonymous.get(f"{INCIDENTS}/{created['incident_id']}", headers=admin.headers).json()["reports"][0]
    assert report["reporter"] == {"id": str(dimas.id), "display_name": "Dimas A.", "level": "baru", "refuted_ratio": 0.0}


def test_spam_reports_are_left_out_of_the_list(anonymous, people):
    admin, a, b = people("moderator", Role.ADMIN), people("pelapor.a"), people("pelapor.b")
    kept = post(anonymous, a, "Laporan asli")
    spam = post(anonymous, b, "Iklan pinjol")
    assert anonymous.patch(f"{REPORTS}/{spam['id']}/moderation", json={"status": "spam", "reason": "Isi iklan, bukan kondisi jalan"}, headers=admin.headers).status_code == 204
    reports = anonymous.get(f"{INCIDENTS}/{kept['incident_id']}").json()["reports"]
    assert [report["id"] for report in reports] == [kept["id"]]


def test_incident_list_stays_without_reports(anonymous, people):
    post(anonymous, people("pelapor"))
    item = anonymous.get(INCIDENTS).json()["items"][0]
    assert "reports" not in item


# --- progres menuju Terpercaya --------------------------------------------------------------


def test_credibility_progress_uses_the_domain_thresholds(client):
    progress = client.get("/api/credibility/me").json()["progress"]
    assert progress == {
        "certified": False, "supported_reports": 0, "supported_required": TRUSTED_MIN_SUPPORTED_REPORTS,
        "refuted_ratio": 0.0, "refuted_max": DISPUTED_RATIO_LIMIT, "next_level": "tersertifikasi",
    }
    assert (TRUSTED_MIN_SUPPORTED_REPORTS, DISPUTED_RATIO_LIMIT) == (5, 0.2)


@pytest.mark.parametrize(("tier", "next_level"), [("baru", "tersertifikasi"), ("tersertifikasi", "terpercaya"), ("terpercaya", None)])
def test_next_level(tier, next_level):
    from src.modules.credibility.models import TrackRecord
    from src.modules.credibility.service import progress_for

    record = TrackRecord(reports=0, supported=0, disputed=0, disputed_ratio=0.0)
    assert progress_for(tier, tier != "baru", record).next_level == next_level


# --- migrasi --------------------------------------------------------------------------------


def test_migration_adds_display_name_and_password_reasons_without_losing_tokens(tmp_path):
    db = tmp_path / "lama.sqlite3"
    with sqlite3.connect(db) as connection:
        connection.executescript(
            """
            CREATE TABLE users (id TEXT PRIMARY KEY NOT NULL, username TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                role TEXT NOT NULL, is_active INTEGER NOT NULL, created_at TEXT NOT NULL, email TEXT);
            CREATE TABLE refresh_tokens (id TEXT PRIMARY KEY NOT NULL, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                token_hash TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL, expires_at TEXT NOT NULL, revoked_at TEXT,
                revoked_reason TEXT CHECK (revoked_reason IN ('rotated', 'logout', 'reuse_detected', 'account_blocked')), replaced_by TEXT);
            """
        )
        user_id = str(uuid4())
        connection.execute("INSERT INTO users VALUES (?, 'lama', 'x', 'USER', 1, '2026-11-01T00:00:00+00:00', NULL)", (user_id,))
        connection.execute("INSERT INTO refresh_tokens VALUES ('t1', ?, 'hash', '2026-11-01', '2026-12-31', NULL, NULL, NULL)", (user_id,))
    initialize_database(db)
    initialize_database(db)  # idempotent
    with connection_to(db) as connection:
        assert connection.execute("SELECT display_name FROM users").fetchone()[0] is None
        assert connection.execute("SELECT COUNT(*) FROM refresh_tokens").fetchone()[0] == 1
        connection.execute("UPDATE refresh_tokens SET revoked_reason = 'password_changed', revoked_at = 'now'")
        indexes = {row[1] for row in connection.execute("PRAGMA index_list(refresh_tokens)")}
    assert {"refresh_tokens_user_active", "refresh_tokens_expiry"} <= indexes


def test_display_name_never_appears_in_public_report_lists(anonymous, people):
    post(anonymous, people("pelapor", display_name="Nama Rahasia"))
    assert "Nama Rahasia" not in anonymous.get(REPORTS).text
    assert "Nama Rahasia" not in anonymous.get(INCIDENTS).text
