"""Logging standar.

JANGAN pernah log secret/token/password. Helper ``log_event`` menyimpan
kejadian penting (register, task create/complete/fail, login gagal) ke tabel
``logs``; pesannya tidak boleh mengandung kredensial apa pun.
"""

import logging

logger = logging.getLogger("orchestrator")


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def log_event(db, level: str, source: str, message: str,
              task_id=None, worker_id=None) -> None:
    """Simpan satu baris log ke tabel logs. Jangan panggil dengan pesan yang
    mengandung secret/token/password."""
    from app.models import Log

    try:
        db.add(Log(level=level, source=source, message=message,
                   task_id=task_id, worker_id=worker_id))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("gagal menulis log ke DB")
    getattr(logger, level.lower(), logger.info)("[%s] %s", source, message)
