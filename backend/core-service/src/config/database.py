import logging
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

logger = logging.getLogger("ruas")


@contextmanager
def connection_to(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path, timeout=5)) as connection:
        connection.row_factory = sqlite3.Row
        # SQLite ignores this pragma inside an open transaction, so set it before any statement.
        connection.execute("PRAGMA foreign_keys = ON")
        with connection:
            yield connection


def initialize_database(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with connection_to(path) as connection:
        # Serialize schema inspection and migration across service and CLI starts.
        connection.execute("BEGIN IMMEDIATE")
        # Referenced tables are created before the columns that point at them.
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY NOT NULL,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL CHECK (role IN ('USER', 'ADMIN')),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS road_reports (
                id TEXT PRIMARY KEY NOT NULL,
                latitude REAL NOT NULL,
                longitude REAL NOT NULL,
                description TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            CREATE INDEX IF NOT EXISTS road_reports_recent
            ON road_reports (created_at DESC, id DESC)
            """
        )
        columns = {row["name"] for row in connection.execute("PRAGMA table_info(road_reports)")}
        if "verification_status" not in columns:
            connection.execute(
                """
                ALTER TABLE road_reports
                ADD COLUMN verification_status TEXT NOT NULL DEFAULT 'pending'
                CHECK (verification_status IN ('pending', 'verified', 'rejected'))
                """
            )
        additions = {
            "incident_type": "TEXT CHECK (incident_type IN ('flood', 'traffic', 'obstacle'))",
            "severity": "TEXT CHECK (severity IN ('low', 'medium', 'high'))",
            "location_label": "TEXT",
            "owner_id": "TEXT REFERENCES users(id) ON DELETE SET NULL",
        }
        for name, definition in additions.items():
            if name not in columns:
                connection.execute(f"ALTER TABLE road_reports ADD COLUMN {name} {definition}")
        connection.execute(
            "CREATE INDEX IF NOT EXISTS road_reports_owner_recent "
            "ON road_reports (owner_id, created_at DESC, id DESC)"
        )
        _migrate_identity(connection)
        _migrate_moderation(connection)
        _migrate_road_conditions(connection)
        _migrate_credibility(connection)
        _migrate_environment(connection)
        _migrate_routes(connection)
        _migrate_billing(connection)
        # Rows written while foreign keys were off may point at deleted accounts. They are
        # reported, never rewritten, so no stored data changes during startup.
        dangling = connection.execute(
            "SELECT COUNT(*) FROM pragma_foreign_key_check('road_reports')"
        ).fetchone()[0]
        if dangling:
            logger.warning(
                "%d road report(s) reference accounts that no longer exist; left unchanged",
                dangling,
            )


def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
    return {row["name"] for row in connection.execute(f"PRAGMA table_info({table})")}


def _migrate_identity(connection: sqlite3.Connection) -> None:
    # v1.0.0: email login. Existing accounts keep a NULL email and log in by username.
    user_columns = _columns(connection, "users")
    if "email" not in user_columns:
        connection.execute("ALTER TABLE users ADD COLUMN email TEXT")
    # Accounts created before display names keep NULL until their owner sets one.
    if "display_name" not in user_columns:
        connection.execute("ALTER TABLE users ADD COLUMN display_name TEXT")
    connection.execute("CREATE UNIQUE INDEX IF NOT EXISTS users_email ON users (email)")
    existing = _table_sql(connection, "refresh_tokens")
    if existing is not None and "'password_changed'" not in existing:
        _rebuild_refresh_tokens_with_password_reasons(connection)
    connection.execute(REFRESH_TOKENS_TABLE.format(name="refresh_tokens"))
    connection.execute(
        "CREATE INDEX IF NOT EXISTS refresh_tokens_user_active ON refresh_tokens (user_id, revoked_at)"
    )
    connection.execute("CREATE INDEX IF NOT EXISTS refresh_tokens_expiry ON refresh_tokens (expires_at)")
    if "'partner'" in (_table_sql(connection, "api_clients") or ""):
        _rebuild_api_clients_with_indonesian_kinds(connection)
    connection.execute(API_CLIENTS_TABLE.format(name="api_clients"))


REFRESH_TOKENS_TABLE = """
    CREATE TABLE IF NOT EXISTS {name} (
        id TEXT PRIMARY KEY NOT NULL,
        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        token_hash TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        revoked_at TEXT,
        revoked_reason TEXT CHECK (
            revoked_reason IN ('rotated', 'logout', 'reuse_detected', 'account_blocked', 'password_changed', 'password_reset')
        ),
        replaced_by TEXT
    )
"""


def _rebuild_refresh_tokens_with_password_reasons(connection: sqlite3.Connection) -> None:
    """Earlier v1.0.0 builds had no revocation reasons for password changes. SQLite cannot alter
    a CHECK constraint in place, so the table is copied into the current definition with every
    row kept unchanged."""
    connection.execute(REFRESH_TOKENS_TABLE.format(name="refresh_tokens_v2"))
    connection.execute(
        "INSERT INTO refresh_tokens_v2 SELECT id, user_id, token_hash, created_at, expires_at, revoked_at, "
        "revoked_reason, replaced_by FROM refresh_tokens"
    )
    connection.execute("DROP TABLE refresh_tokens")
    connection.execute("ALTER TABLE refresh_tokens_v2 RENAME TO refresh_tokens")


API_CLIENTS_TABLE = """
    CREATE TABLE IF NOT EXISTS {name} (
        id TEXT PRIMARY KEY NOT NULL,
        name TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('mitra', 'bisnis', 'integrasi')),
        key_prefix TEXT NOT NULL,
        key_hash TEXT NOT NULL UNIQUE,
        scopes TEXT NOT NULL,
        daily_quota INTEGER NOT NULL CHECK (daily_quota > 0),
        usage_day TEXT,
        requests_today INTEGER NOT NULL DEFAULT 0 CHECK (requests_today >= 0),
        total_requests INTEGER NOT NULL DEFAULT 0 CHECK (total_requests >= 0),
        last_used_at TEXT,
        created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL,
        revoked_at TEXT,
        revoked_by TEXT REFERENCES users(id) ON DELETE SET NULL
    )
"""


def _table_sql(connection: sqlite3.Connection, table: str) -> str | None:
    row = connection.execute("SELECT sql FROM sqlite_master WHERE type = 'table' AND name = ?", (table,)).fetchone()
    return row["sql"] if row else None


def _rebuild_api_clients_with_indonesian_kinds(connection: sqlite3.Connection) -> None:
    """Early v1.0.0 builds stored API client kinds in English. SQLite cannot alter a CHECK
    constraint in place, so the table is copied into the current definition with every row kept
    and its kind mapped to the domain term (partner->mitra, business->bisnis, integration->integrasi)."""
    connection.execute(API_CLIENTS_TABLE.format(name="api_clients_v1"))
    connection.execute(
        """
        INSERT INTO api_clients_v1
        SELECT id, name,
               CASE kind WHEN 'partner' THEN 'mitra' WHEN 'business' THEN 'bisnis' WHEN 'integration' THEN 'integrasi' ELSE kind END,
               key_prefix, key_hash, scopes, daily_quota, usage_day, requests_today, total_requests, last_used_at,
               created_by, created_at, revoked_at, revoked_by
        FROM api_clients
        """
    )
    connection.execute("DROP TABLE api_clients")
    connection.execute("ALTER TABLE api_clients_v1 RENAME TO api_clients")


def _migrate_road_conditions(connection: sqlite3.Connection) -> None:
    # v1.0.0: reports join incidents; confirmations and spam moderation. verification_status
    # stays in place for old data but is no longer read or written.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS incidents (
            id TEXT PRIMARY KEY NOT NULL,
            incident_type TEXT NOT NULL CHECK (incident_type IN ('flood', 'traffic', 'obstacle')),
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            location_label TEXT,
            created_at TEXT NOT NULL,
            last_activity_at TEXT NOT NULL,
            admin_decision TEXT CHECK (admin_decision IN ('confirmed', 'resolved')),
            admin_decided_at TEXT,
            admin_decided_by TEXT REFERENCES users(id) ON DELETE SET NULL,
            supported_at TEXT,
            crowd_resolved_at TEXT
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS incidents_type_activity ON incidents (incident_type, last_activity_at)"
    )
    connection.execute("CREATE INDEX IF NOT EXISTS incidents_position ON incidents (latitude, longitude)")
    connection.execute("CREATE INDEX IF NOT EXISTS incidents_activity ON incidents (last_activity_at)")
    columns = _columns(connection, "road_reports")
    if "incident_id" not in columns:
        connection.execute(
            "ALTER TABLE road_reports ADD COLUMN incident_id TEXT REFERENCES incidents(id) ON DELETE SET NULL"
        )
    # P2: foto laporan disimpan di volume terpisah; database hanya mencatat ukuran dan waktunya.
    if "photo_bytes" not in columns:
        connection.execute("ALTER TABLE road_reports ADD COLUMN photo_bytes INTEGER CHECK (photo_bytes > 0)")
    if "photo_uploaded_at" not in columns:
        connection.execute("ALTER TABLE road_reports ADD COLUMN photo_uploaded_at TEXT")
    if "moderation_status" not in columns:
        connection.execute(
            "ALTER TABLE road_reports ADD COLUMN moderation_status TEXT NOT NULL DEFAULT 'visible' "
            "CHECK (moderation_status IN ('visible', 'spam'))"
        )
    connection.execute("CREATE INDEX IF NOT EXISTS road_reports_incident ON road_reports (incident_id)")
    connection.execute("CREATE INDEX IF NOT EXISTS road_reports_position ON road_reports (latitude, longitude)")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS confirmations (
            incident_id TEXT NOT NULL REFERENCES incidents(id) ON DELETE CASCADE,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            state TEXT NOT NULL CHECK (state IN ('ongoing', 'cleared')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            ongoing_at TEXT,
            PRIMARY KEY (incident_id, user_id)
        )
        """
    )
    if "ongoing_at" not in _columns(connection, "confirmations"):
        connection.execute("ALTER TABLE confirmations ADD COLUMN ongoing_at TEXT")
    connection.execute("CREATE INDEX IF NOT EXISTS confirmations_user ON confirmations (user_id)")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS account_actions (
            id TEXT PRIMARY KEY NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            action TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS account_actions_recent ON account_actions (user_id, action, created_at)"
    )
    connection.execute("CREATE INDEX IF NOT EXISTS account_actions_age ON account_actions (created_at)")


def _migrate_credibility(connection: sqlite3.Connection) -> None:
    # Only what the rules need: score, pass status, session ID and guide version (plus the
    # account and the time, for the 24-hour retry rule). Misconception details are not kept.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS certifications (
            session_id TEXT PRIMARY KEY NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            guide_version TEXT NOT NULL,
            score REAL NOT NULL CHECK (score >= 0 AND score <= 100),
            passed INTEGER NOT NULL CHECK (passed IN (0, 1)),
            completed_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS certifications_user ON certifications (user_id, guide_version, completed_at)"
    )


def _migrate_environment(connection: sqlite3.Connection) -> None:
    # Caches of external sources, each with the time it was fetched.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS weather_cache (
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            payload TEXT NOT NULL,
            fetched_at TEXT NOT NULL,
            PRIMARY KEY (latitude, longitude)
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS petabencana_reports (
            pkey TEXT PRIMARY KEY NOT NULL,
            latitude REAL NOT NULL,
            longitude REAL NOT NULL,
            created_at TEXT NOT NULL,
            flood_depth REAL,
            fetched_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS petabencana_position ON petabencana_reports (latitude, longitude, created_at)"
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS source_fetches (
            source TEXT PRIMARY KEY NOT NULL,
            last_attempt_at TEXT NOT NULL,
            last_success_at TEXT,
            last_error TEXT
        )
        """
    )


def _migrate_routes(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS ors_cache (
            key TEXT PRIMARY KEY NOT NULL,
            payload TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        )
        """
    )
    connection.execute("CREATE INDEX IF NOT EXISTS ors_cache_age ON ors_cache (fetched_at)")
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS saved_routes (
            id TEXT PRIMARY KEY NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            name TEXT NOT NULL,
            origin_latitude REAL NOT NULL,
            origin_longitude REAL NOT NULL,
            origin_label TEXT,
            destination_latitude REAL NOT NULL,
            destination_longitude REAL NOT NULL,
            destination_label TEXT,
            mode TEXT NOT NULL CHECK (mode IN ('driving', 'foot')),
            preference TEXT NOT NULL CHECK (preference IN ('fastest', 'safest', 'balanced')),
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute("CREATE INDEX IF NOT EXISTS saved_routes_user ON saved_routes (user_id, created_at)")


def _migrate_billing(connection: sqlite3.Connection) -> None:
    # One row per QRIS charge; status is settled only by the signed payment webhook.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS payment_transactions (
            id TEXT PRIMARY KEY NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            plan TEXT NOT NULL CHECK (plan IN ('plus')),
            amount INTEGER NOT NULL CHECK (amount >= 0),
            currency TEXT NOT NULL,
            provider TEXT NOT NULL,
            qr_payload TEXT NOT NULL,
            status TEXT NOT NULL CHECK (status IN ('pending', 'paid', 'failed', 'expired')),
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            paid_at TEXT
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS payment_transactions_user ON payment_transactions (user_id, created_at)"
    )
    # One Plus period per successful payment; the plan is read from the latest period end.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS subscriptions (
            id TEXT PRIMARY KEY NOT NULL,
            user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
            transaction_id TEXT NOT NULL UNIQUE REFERENCES payment_transactions(id) ON DELETE CASCADE,
            plan TEXT NOT NULL CHECK (plan IN ('plus')),
            starts_at TEXT NOT NULL,
            ends_at TEXT NOT NULL,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute("CREATE INDEX IF NOT EXISTS subscriptions_user ON subscriptions (user_id, ends_at)")


def _migrate_moderation(connection: sqlite3.Connection) -> None:
    # Append-only audit of ADMIN actions; each row carries the mandatory reason.
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS moderation_logs (
            id TEXT PRIMARY KEY NOT NULL,
            actor_id TEXT REFERENCES users(id) ON DELETE SET NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            reason TEXT NOT NULL,
            details TEXT,
            created_at TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS moderation_logs_target ON moderation_logs (target_type, target_id, created_at)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS moderation_logs_recent ON moderation_logs (created_at DESC)"
    )
