import threading
from datetime import UTC, datetime, timedelta

import pytest

from conftest import DEMO_PASSWORD
from src.config.database import connection_to
from src.modules.identity.constants import ACCESS_TOKEN_TTL_SECONDS, REFRESH_TOKEN_TTL_SECONDS
from src.modules.identity.models import Role
from src.modules.identity.security import hash_secret_token
from src.modules.identity.tokens import RefreshTokenRepository, Rotation

TOKEN = "/api/auth/token"
REFRESH = "/api/auth/refresh"
LOGOUT = "/api/auth/logout"
ME = "/api/auth/me"


def login(client, username="demo.user"):
    response = client.post(TOKEN, data={"username": username, "password": DEMO_PASSWORD})
    assert response.status_code == 200
    return response.json()


def refresh(client, token):
    return client.post(REFRESH, json={"refresh_token": token})


def me_status(client, access_token):
    return client.get(ME, headers={"Authorization": f"Bearer {access_token}"}).status_code


def active_tokens(settings):
    with connection_to(settings.db_path) as connection:
        return connection.execute("SELECT COUNT(*) FROM refresh_tokens WHERE revoked_at IS NULL").fetchone()[0]


def test_login_returns_access_and_refresh_tokens(anonymous, make_user):
    make_user()
    response = anonymous.post(TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD})
    assert response.headers["cache-control"] == "no-store"
    pair = response.json()
    assert set(pair) == {"access_token", "token_type", "expires_in", "refresh_token", "refresh_expires_in"}
    assert pair["token_type"] == "bearer"
    assert pair["expires_in"] == ACCESS_TOKEN_TTL_SECONDS == 1800
    assert REFRESH_TOKEN_TTL_SECONDS == 30 * 24 * 3600
    # Remaining lifetime of the new session, measured a moment after it was issued.
    assert REFRESH_TOKEN_TTL_SECONDS - 60 <= pair["refresh_expires_in"] <= REFRESH_TOKEN_TTL_SECONDS
    assert len(pair["refresh_token"]) >= 40
    assert me_status(anonymous, pair["access_token"]) == 200


def test_access_token_expires_after_thirty_minutes(anonymous, make_user):
    import jwt as pyjwt

    make_user()
    claims = pyjwt.decode(login(anonymous)["access_token"], options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == ACCESS_TOKEN_TTL_SECONDS


def test_refresh_tokens_are_stored_only_as_hashes(anonymous, make_user, settings):
    make_user()
    pair = login(anonymous)
    with connection_to(settings.db_path) as connection:
        rows = connection.execute("SELECT * FROM refresh_tokens").fetchall()
    assert len(rows) == 1
    assert pair["refresh_token"] not in [str(value) for value in tuple(rows[0])]
    assert rows[0]["token_hash"] == hash_secret_token(pair["refresh_token"])
    expires = datetime.fromisoformat(rows[0]["expires_at"])
    assert abs((expires - datetime.now(UTC)) - timedelta(seconds=REFRESH_TOKEN_TTL_SECONDS)) < timedelta(minutes=1)


def test_refresh_rotates_and_the_old_token_stops_working(anonymous, make_user):
    make_user()
    first = login(anonymous)
    response = refresh(anonymous, first["refresh_token"])
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    second = response.json()
    assert second["refresh_token"] != first["refresh_token"]
    assert me_status(anonymous, second["access_token"]) == 200
    third = refresh(anonymous, second["refresh_token"])
    assert third.status_code == 200


def test_reusing_a_rotated_token_revokes_every_session_of_the_account(anonymous, make_user, settings):
    make_user()
    make_user("other.user")
    phone = login(anonymous)
    laptop = login(anonymous)
    other_account = login(anonymous, "other.user")
    rotated = refresh(anonymous, phone["refresh_token"]).json()

    reused = refresh(anonymous, phone["refresh_token"])
    assert reused.status_code == 401
    assert reused.headers["www-authenticate"] == "Bearer"
    assert "already used" in reused.json()["error"]["message"]
    # The legitimate rotated token and the other device are revoked too...
    assert refresh(anonymous, rotated["refresh_token"]).status_code == 401
    assert refresh(anonymous, laptop["refresh_token"]).status_code == 401
    # ...but other accounts are untouched.
    assert refresh(anonymous, other_account["refresh_token"]).status_code == 200
    with connection_to(settings.db_path) as connection:
        reasons = {row[0] for row in connection.execute(
            "SELECT revoked_reason FROM refresh_tokens t JOIN users u ON u.id = t.user_id WHERE u.username = 'demo.user'"
        )}
    assert reasons == {"rotated", "reuse_detected"}


@pytest.mark.parametrize("token", ["x" * 20, "not-a-real-refresh-token-value-at-all"])
def test_unknown_refresh_token_is_rejected(anonymous, token):
    response = refresh(anonymous, token)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


@pytest.mark.parametrize("payload", [{}, {"refresh_token": "short"}, {"refresh_token": "x" * 300}, {"refresh_token": "x" * 40, "extra": 1}])
def test_malformed_refresh_request_is_a_validation_error(anonymous, payload):
    response = anonymous.post(REFRESH, json=payload)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"


def test_expired_refresh_token_is_rejected_without_revoking_others(anonymous, make_user, settings):
    make_user()
    old = login(anonymous)
    fresh = login(anonymous)
    past = (datetime.now(UTC) - timedelta(seconds=1)).isoformat(timespec="microseconds")
    with connection_to(settings.db_path) as connection:
        connection.execute(
            "UPDATE refresh_tokens SET expires_at = ? WHERE token_hash = ?", (past, hash_secret_token(old["refresh_token"]))
        )
    assert refresh(anonymous, old["refresh_token"]).status_code == 401
    assert refresh(anonymous, fresh["refresh_token"]).status_code == 200


def test_expired_tokens_are_pruned_when_new_ones_are_issued(anonymous, make_user, settings):
    make_user()
    login(anonymous)
    with connection_to(settings.db_path) as connection:
        connection.execute("UPDATE refresh_tokens SET expires_at = '2000-01-01T00:00:00.000000+00:00'")
    login(anonymous)
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM refresh_tokens").fetchone()[0] == 1


def test_logout_revokes_the_refresh_token(anonymous, make_user, settings):
    make_user()
    pair = login(anonymous)
    other_device = login(anonymous)
    response = anonymous.post(LOGOUT, json={"refresh_token": pair["refresh_token"]})
    assert response.status_code == 204
    assert response.content == b""
    after_logout = refresh(anonymous, pair["refresh_token"])
    assert after_logout.status_code == 401
    assert after_logout.json()["error"]["message"] == "Invalid or expired refresh token."
    # A logged-out token was never used again, so it is not reuse evidence: other devices stay signed in.
    assert refresh(anonymous, other_device["refresh_token"]).status_code == 200


def test_logout_does_not_reveal_whether_a_token_exists(anonymous, make_user):
    make_user()
    pair = login(anonymous)
    assert anonymous.post(LOGOUT, json={"refresh_token": "unknown-token-value-1234"}).status_code == 204
    assert anonymous.post(LOGOUT, json={"refresh_token": pair["refresh_token"]}).status_code == 204
    assert anonymous.post(LOGOUT, json={"refresh_token": pair["refresh_token"]}).status_code == 204


@pytest.mark.parametrize("change", ["disabled", "removed"])
def test_refresh_fails_when_account_is_no_longer_active(anonymous, make_user, settings, change):
    user = make_user()
    pair = login(anonymous)
    with connection_to(settings.db_path) as connection:
        if change == "disabled":
            connection.execute("UPDATE users SET is_active = 0 WHERE id = ?", (str(user.id),))
        else:
            connection.execute("DELETE FROM users WHERE id = ?", (str(user.id),))
    assert refresh(anonymous, pair["refresh_token"]).status_code == 401
    if change == "removed":
        # Deleting an account cascades to its refresh tokens.
        assert active_tokens(settings) == 0


def test_concurrent_refreshes_of_one_token_rotate_it_at_most_once(anonymous, make_user, settings):
    make_user()
    pair = login(anonymous)
    repository = RefreshTokenRepository(settings.db_path)
    results, barrier = [], threading.Barrier(4)

    def use():
        barrier.wait()
        results.append(repository.rotate(pair["refresh_token"]))

    threads = [threading.Thread(target=use) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    outcomes = sorted(result.outcome.value for result in results)
    assert outcomes.count(Rotation.ROTATED.value) == 1
    assert outcomes.count(Rotation.REUSED.value) == 3
    # The losers' reuse signal revokes the winner's new token as well (single-flight is the
    # client's job), so the account ends with no active refresh token.
    assert active_tokens(settings) == 0


# --- regressions from the phase 1 review --------------------------------------------------


def test_tokens_revoked_as_a_side_effect_do_not_cascade(anonymous, make_user):
    make_user()
    phone, laptop = login(anonymous), login(anonymous)
    stolen = phone["refresh_token"]
    refresh(anonymous, stolen)  # legitimate rotation
    assert refresh(anonymous, stolen).status_code == 401  # replay: every session revoked

    phone_again = login(anonymous)
    # The laptop's token was only revoked as a side effect; presenting it must not kill the new session.
    stale = refresh(anonymous, laptop["refresh_token"])
    assert stale.status_code == 401
    assert stale.json()["error"]["message"] == "Invalid or expired refresh token."
    assert refresh(anonymous, phone_again["refresh_token"]).status_code == 200


def test_stale_token_after_block_and_reactivation_does_not_sign_out_new_sessions(anonymous, admin_headers, make_user):
    user = make_user()
    tablet = login(anonymous)
    path = f"/api/admin/users/{user.id}/status"
    anonymous.patch(path, json={"status": "blocked", "reason": "Pemeriksaan akun"}, headers=admin_headers)
    anonymous.patch(path, json={"status": "active", "reason": "Pemeriksaan selesai"}, headers=admin_headers)
    phone = login(anonymous)
    assert refresh(anonymous, tablet["refresh_token"]).status_code == 401
    assert refresh(anonymous, phone["refresh_token"]).status_code == 200


def test_rotation_keeps_the_session_expiry(anonymous, make_user, settings):
    make_user()
    first = login(anonymous)
    second = refresh(anonymous, first["refresh_token"]).json()
    with connection_to(settings.db_path) as connection:
        expiries = {row[0] for row in connection.execute("SELECT expires_at FROM refresh_tokens")}
    assert len(expiries) == 1
    assert second["refresh_expires_in"] <= first["refresh_expires_in"]


def test_replaying_an_old_ancestor_revokes_the_whole_rotated_chain(anonymous, make_user, settings):
    # Pruning cannot remove the ancestor while its chain lives because every token of a
    # session shares one expiry (test_rotation_keeps_the_session_expiry).
    make_user()
    make_user("other.user")
    victim = login(anonymous)
    attacker_chain = refresh(anonymous, victim["refresh_token"]).json()
    attacker_chain = refresh(anonymous, attacker_chain["refresh_token"]).json()
    login(anonymous, "other.user")  # a login runs the pruning step
    # The victim's original token is still recognised as rotated, so the replay is caught...
    assert refresh(anonymous, victim["refresh_token"]).status_code == 401
    # ...and the attacker's chain is revoked.
    assert refresh(anonymous, attacker_chain["refresh_token"]).status_code == 401
    with connection_to(settings.db_path) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM refresh_tokens WHERE revoked_reason = 'reuse_detected'"
        ).fetchone()[0] == 1


def test_login_racing_a_block_gets_no_refresh_token(anonymous, make_user, settings):
    from src.modules.identity.repository import UserRepository

    user = make_user()
    admin = make_user("race.admin", Role.ADMIN)
    security = anonymous.app.state.identity_security
    original = security.check_password

    def block_during_password_check(password, password_hash):
        ok = original(password, password_hash)
        UserRepository(settings.db_path).set_active(user.id, False, actor_id=admin.id, reason="Blokir saat login")
        return ok

    security.check_password = block_during_password_check
    try:
        response = anonymous.post(TOKEN, data={"username": "demo.user", "password": DEMO_PASSWORD})
    finally:
        security.check_password = original
    assert response.status_code == 401
    assert active_tokens(settings) == 0
