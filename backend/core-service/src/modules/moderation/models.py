from typing import Annotated

from pydantic import StringConstraints

from .constants import REASON_MAX_LENGTH, REASON_MIN_LENGTH

Reason = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=REASON_MIN_LENGTH, max_length=REASON_MAX_LENGTH),
]
"""Alasan wajib (keputusan kejadian, API key); disimpan apa adanya di moderation_logs."""

Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=REASON_MAX_LENGTH)]
"""Catatan opsional untuk hapus spam dan blokir/aktifkan akun. Aksinya tetap dicatat di moderation_logs
(pelaku, waktu, aksi, sasaran); catatan kosong disimpan sebagai string kosong."""
