import pytest
from fastapi.testclient import TestClient

from conftest import DEMO_PASSWORD
from src.config.database import connection_to
from src.main import create_app
from src.modules.identity.constants import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH, REGISTER_MAX_PER_IP

REGISTER = "/api/auth/register"
TOKEN = "/api/auth/token"
ME = "/api/auth/me"


def register(client, email="Rina@Example.Test", password=DEMO_PASSWORD, **extra):
    return client.post(REGISTER, json={"email": email, "password": password, "display_name": "Rina Wulandari", **extra})


def test_register_creates_a_user_account_with_normalized_email(anonymous, settings):
    response = register(anonymous)
    assert response.status_code == 201
    account = response.json()
    assert account["email"] == "rina@example.test"
    assert account["username"] == "rina@example.test"
    assert account["display_name"] == "Rina Wulandari"
    assert account["role"] == "USER"
    assert account["is_active"] is True
    assert "password" not in account and "password_hash" not in account
    with connection_to(settings.db_path) as connection:
        stored = connection.execute("SELECT password_hash FROM users WHERE email = ?", ("rina@example.test",)).fetchone()[0]
    assert stored.startswith("$argon2id$") and DEMO_PASSWORD not in stored


def test_registered_account_logs_in_with_email_in_any_case(anonymous):
    created = register(anonymous).json()
    for login_as in ["rina@example.test", "  RINA@example.TEST "]:
        response = anonymous.post(TOKEN, data={"username": login_as, "password": DEMO_PASSWORD})
        assert response.status_code == 200
        headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        assert anonymous.get(ME, headers=headers).json()["id"] == created["id"]


@pytest.mark.parametrize("variant", ["rina@example.test", "RINA@EXAMPLE.TEST", " rina@example.test "])
def test_duplicate_email_is_rejected_whatever_the_case(anonymous, variant):
    assert register(anonymous).status_code == 201
    response = register(anonymous, email=variant)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_email_of_an_existing_cli_account_cannot_be_registered_again(anonymous, make_user):
    make_user("cli.user", email="cli@example.test")
    assert register(anonymous, email="CLI@example.test").status_code == 409


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"email": "not-an-email", "password": DEMO_PASSWORD, "display_name": "Rina"}, "email"),
        ({"email": "a@b", "password": DEMO_PASSWORD, "display_name": "Rina"}, "email"),
        ({"email": "two@@example.test", "password": DEMO_PASSWORD, "display_name": "Rina"}, "email"),
        ({"email": "x" * 250 + "@example.test", "password": DEMO_PASSWORD, "display_name": "Rina"}, "email"),
        ({"email": "ok@example.test", "password": "a" * (PASSWORD_MIN_LENGTH - 1), "display_name": "Rina"}, "password"),
        ({"email": "ok@example.test", "password": "a" * (PASSWORD_MAX_LENGTH + 1), "display_name": "Rina"}, "password"),
        ({"email": "ok@example.test", "display_name": "Rina"}, "password"),
        ({"email": "ok@example.test", "password": DEMO_PASSWORD}, "display_name"),
        ({"email": "ok@example.test", "password": DEMO_PASSWORD, "display_name": "   "}, "display_name"),
        ({"email": "ok@example.test", "password": DEMO_PASSWORD, "display_name": "x" * 51}, "display_name"),
        ({"email": "ok@example.test", "password": DEMO_PASSWORD, "display_name": "Rina", "role": "ADMIN"}, "role"),
    ],
)
def test_invalid_registration_is_rejected(anonymous, payload, field):
    response = anonymous.post(REGISTER, json=payload)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert ["body", field] in [issue["field"][:2] for issue in error["issues"]]


def test_password_length_bounds_are_inclusive(anonymous):
    assert register(anonymous, email="min@example.test", password="a" * PASSWORD_MIN_LENGTH).status_code == 201
    assert register(anonymous, email="max@example.test", password="a" * PASSWORD_MAX_LENGTH).status_code == 201


def test_registration_is_limited_per_client_ip_including_taken_emails(settings):
    with TestClient(create_app(settings), client=("172.18.0.3", 50000)) as client:
        def attempt(index, ip):
            return client.post(
                REGISTER, json={"email": f"user{index}@example.test", "password": DEMO_PASSWORD, "display_name": "Pengguna"},
                headers={"X-Real-IP": ip},
            )

        assert attempt(0, "198.51.100.7").status_code == 201
        for _ in range(REGISTER_MAX_PER_IP - 1):
            assert attempt(0, "198.51.100.7").status_code == 409  # taken email still counts
        blocked = attempt(1, "198.51.100.7")
        assert blocked.status_code == 429
        assert int(blocked.headers["retry-after"]) > 0
        assert attempt(1, "203.0.113.9").status_code == 201


def test_legacy_username_account_still_logs_in(anonymous, make_user, authenticate):
    legacy = make_user("legacy.user")
    assert legacy.email is None
    headers = authenticate(anonymous, "legacy.user")
    assert anonymous.get(ME, headers=headers).json()["username"] == "legacy.user"
    # Usernames are matched exactly; a case variant is a different (unknown) login.
    assert anonymous.post(TOKEN, data={"username": "Legacy.User", "password": DEMO_PASSWORD}).status_code == 401


def test_cli_account_with_email_logs_in_by_email_or_username(anonymous, make_user):
    make_user("ops.user", email="ops@example.test")
    for login_as in ["ops.user", "OPS@example.test"]:
        assert anonymous.post(TOKEN, data={"username": login_as, "password": DEMO_PASSWORD}).status_code == 200


def test_cli_creates_account_with_email(settings, monkeypatch, capsys):
    from src.modules.identity import cli

    monkeypatch.setenv("RUAS_DB_PATH", str(settings.db_path))
    monkeypatch.setenv("RUAS_JWT_SECRET", settings.jwt_secret.get_secret_value())
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(cli, "getpass", lambda prompt: DEMO_PASSWORD)
    monkeypatch.setattr(cli.sys, "argv", ["cli", "field.officer", "--email", "Officer@Example.Test"])
    cli.main()
    assert "field.officer <officer@example.test>" in capsys.readouterr().out
    with connection_to(settings.db_path) as connection:
        row = connection.execute("SELECT username, email, role FROM users").fetchone()
    assert tuple(row) == ("field.officer", "officer@example.test", "USER")

    monkeypatch.setattr(cli.sys, "argv", ["cli", "other.officer", "--email", "OFFICER@example.test"])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 1
    assert "Email already exists." in capsys.readouterr().err

    monkeypatch.setattr(cli.sys, "argv", ["cli", "third.officer", "--email", "bad-email"])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 2
