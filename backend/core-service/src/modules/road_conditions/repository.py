from pathlib import Path

from src.config.database import connection_to


class ReportRepository:
    """Storage readiness for the health check. Report and incident logic lives in service.py."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path

    def check_readable(self) -> None:
        with connection_to(self.db_path) as connection:
            connection.execute("SELECT 1 FROM road_reports LIMIT 1").fetchone()
