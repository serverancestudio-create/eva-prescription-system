"""
SQLAlchemy models, engine, and session helpers.

Design goals for multi-year clinic use:
- WAL mode + sensible PRAGMAs so concurrent readers and long uptime
  do not bloat the journal.
- Short-lived sessions preferred; long-lived page sessions must commit
  after every read so the WAL can be checkpointed.
- Online backup API used for safe backups while the app is running.
"""

from __future__ import annotations

import shutil
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    Integer,
    String,
    Text,
    create_engine,
    event,
    text as sa_text,
)
from sqlalchemy.orm import Session, declarative_base, sessionmaker

from eva.core.config import DB_PATH

Base = declarative_base()


class Drug(Base):
    __tablename__ = "drugs"
    id = Column(Integer, primary_key=True)
    name = Column(String, unique=True, nullable=False)
    drug_type = Column(String)
    dosage = Column(String)
    times_per_day = Column(Integer, default=1)  # legacy alias of times_left
    times_left = Column(Integer, default=1)
    times_right = Column(Integer, default=3)
    time_of_day = Column(String, default="Morning")
    before_after_meal = Column(String)
    duration_days = Column(Integer, default=7)
    N = Column(Integer, default=1)
    details = Column(Text)


class DiseasePreset(Base):
    __tablename__ = "disease_presets"
    id = Column(Integer, primary_key=True)
    disease_name = Column(String, unique=True, nullable=False)
    drugs_json = Column(Text)  # JSON list of drug dicts


class PrescriptionRecord(Base):
    __tablename__ = "prescriptions"
    id = Column(Integer, primary_key=True)
    patient_name = Column(String)
    age = Column(Integer)
    gender = Column(String)
    date = Column(String)
    diagnosis = Column(String)
    vital_bp = Column(String)
    vital_hr = Column(String)
    vital_temp = Column(String)
    vital_spo2 = Column(String)
    drugs_json = Column(Text)
    created_at = Column(String)
    file_path = Column(String)


engine = create_engine(
    f"sqlite:///{DB_PATH}",
    echo=False,
    connect_args={"check_same_thread": False, "timeout": 30},
    pool_pre_ping=True,
)


@event.listens_for(engine, "connect")
def _set_sqlite_pragmas(dbapi_conn, connection_record):
    """WAL + durability for multi-year reliability and concurrent readers."""
    cur = dbapi_conn.cursor()
    try:
        cur.execute("PRAGMA journal_mode=WAL")
        cur.execute("PRAGMA foreign_keys=ON")
        cur.execute("PRAGMA synchronous=NORMAL")
        cur.execute("PRAGMA busy_timeout=30000")
        cur.execute("PRAGMA temp_store=MEMORY")
        cur.execute("PRAGMA cache_size=-64000")  # ~64 MB page cache
    finally:
        cur.close()


Base.metadata.create_all(engine)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope() -> Generator[Session, None, None]:
    """Preferred way to touch the DB — always closes cleanly."""
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def get_session() -> Session:
    """Return a new session. Caller must close (prefer session_scope)."""
    return SessionLocal()


def safe_backup_db(dest_path: Path) -> None:
    """SQLite online backup API — safe while the app is running."""
    try:
        import sqlite3

        src = sqlite3.connect(str(DB_PATH), timeout=30)
        dst = sqlite3.connect(str(dest_path))
        with dst:
            src.backup(dst)
        dst.close()
        src.close()
    except Exception:
        shutil.copy2(DB_PATH, dest_path)


def ensure_drug_columns() -> None:
    """Add columns introduced after the original schema if missing."""
    try:
        with engine.connect() as conn:
            rows = conn.execute(sa_text("PRAGMA table_info(drugs)")).fetchall()
            existing = {r[1] for r in rows}
            alters = []
            if "times_left" not in existing:
                alters.append("ALTER TABLE drugs ADD COLUMN times_left INTEGER DEFAULT 1")
            if "times_right" not in existing:
                alters.append("ALTER TABLE drugs ADD COLUMN times_right INTEGER DEFAULT 3")
            if "time_of_day" not in existing:
                alters.append(
                    "ALTER TABLE drugs ADD COLUMN time_of_day VARCHAR DEFAULT 'Morning'"
                )
            for sql in alters:
                conn.execute(sa_text(sql))
            if alters:
                conn.commit()
            if "times_left" in existing or alters:
                conn.execute(
                    sa_text(
                        "UPDATE drugs SET times_left = COALESCE(times_left, times_per_day, 1), "
                        "times_right = COALESCE(times_right, 3), "
                        "time_of_day = COALESCE(time_of_day, 'Morning')"
                    )
                )
                conn.commit()
    except Exception:
        # Logged by caller if needed; never crash startup on migration.
        pass


ensure_drug_columns()
