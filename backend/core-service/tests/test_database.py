import logging
import sqlite3
from datetime import UTC, datetime
from uuid import uuid4

import pytest

from src.config.database import connection_to, initialize_database
from src.modules.identity.models import Role
from src.events import EventBus
from src.modules.credibility.standing import DefaultStanding
from src.modules.environment.flood_evidence import NoFloodEvidence
from src.modules.road_conditions.models import ReportCreate
from src.modules.road_conditions.service import Outcome, RoadConditionService

SAMPLE = ReportCreate(latitude=-6.9, longitude=107.6, description="Laporan uji FK", incident_type="obstacle", severity="low",
                      position={"latitude": -6.9, "longitude": 107.6, "accuracy_meters": 10})


def service(settings):
    return RoadConditionService(settings.db_path, DefaultStanding(), NoFloodEvidence(), EventBus())


def test_every_connection_enforces_foreign_keys(settings):
    initialize_database(settings.db_path)
    for _ in range(2):
        with connection_to(settings.db_path) as connection:
            assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1


def test_report_owner_must_exist(settings):
    initialize_database(settings.db_path)
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        service(settings).create_report(uuid4(), SAMPLE)
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM road_reports").fetchone()[0] == 0


def test_deleting_an_account_keeps_its_reports_without_owner(settings, make_user):
    initialize_database(settings.db_path)
    user = make_user()
    report = service(settings).create_report(user.id, SAMPLE).value
    with connection_to(settings.db_path) as connection:
        connection.execute("DELETE FROM users WHERE id = ?", (str(user.id),))
        row = connection.execute(
            "SELECT owner_id, description FROM road_reports WHERE id = ?", (str(report.id),)
        ).fetchone()
    assert row["owner_id"] is None
    assert row["description"] == SAMPLE.description


def test_rows_dangling_from_before_foreign_keys_are_kept_and_reported(settings, make_user, caplog):
    initialize_database(settings.db_path)
    admin = make_user("fk.admin", Role.ADMIN)
    legacy_id, ghost_owner = str(uuid4()), str(uuid4())
    # Simulate data written by v0.3.0, which ran with foreign keys off.
    with sqlite3.connect(settings.db_path) as raw:
        raw.execute(
            "INSERT INTO road_reports (id, latitude, longitude, description, created_at, owner_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (legacy_id, -6.9, 107.6, "Laporan lama", datetime.now(UTC).isoformat(), ghost_owner),
        )
    with caplog.at_level(logging.WARNING, logger="ruas"):
        initialize_database(settings.db_path)
    assert "1 road report(s) reference accounts that no longer exist" in caplog.text

    # The row is untouched and stays readable and updatable on its other columns.
    roads = service(settings)
    assert roads.get_report(legacy_id) is not None
    assert roads.moderate_report(legacy_id, moderator_id=admin.id, reason="Uji baris lama").outcome is Outcome.OK
    with connection_to(settings.db_path) as connection:
        assert connection.execute(
            "SELECT owner_id FROM road_reports WHERE id = ?", (legacy_id,)
        ).fetchone()[0] == ghost_owner


def test_initialization_is_idempotent_with_foreign_keys_on(settings, make_user):
    initialize_database(settings.db_path)
    user = make_user()
    service(settings).create_report(user.id, SAMPLE)
    for _ in range(3):
        initialize_database(settings.db_path)
    with connection_to(settings.db_path) as connection:
        assert connection.execute("SELECT COUNT(*) FROM road_reports").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 1
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
        assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
