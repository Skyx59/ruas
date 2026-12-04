from typing import Annotated

from pydantic import StringConstraints

from .constants import REASON_MAX_LENGTH, REASON_MIN_LENGTH

Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH),
]
"""Alasan wajib untuk setiap aksi ADMIN; disimpan apa adanya di moderation_logs."""
