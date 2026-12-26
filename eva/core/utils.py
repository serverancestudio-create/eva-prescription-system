"""
Shared helpers: logging, password hashing, filename sanitization,
prescription folder helpers, and database backup entry points.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import shutil
import traceback
from datetime import datetime
from pathlib import Path
from typing import Optional, Tuple

from PySide6.QtWidgets import QMessageBox

from eva.core.config import DB_PATH, DATA_DIR, LOG_PATH
from eva.core.database import PrescriptionRecord, SessionLocal, safe_backup_db


def log_error(context: str, exc: Optional[Exception] = None) -> None:
    try:
        if LOG_PATH.exists() and LOG_PATH.stat().st_size > 2_000_000:
            try:
                data = LOG_PATH.read_bytes()
                LOG_PATH.write_bytes(data[-1_000_000:])
            except Exception:
                pass
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().isoformat()}] {context}\n")
            if exc is not None:
                f.write(traceback.format_exc())
            else:
                f.write("(no exception object)\n")
            f.write("\n" + "-" * 60 + "\n")
    except Exception:
        pass


def global_exception_hook(exctype, value, tb) -> None:
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(f"\n[{datetime.now().isoformat()}] UNCAUGHT EXCEPTION\n")
            f.write("".join(traceback.format_exception(exctype, value, tb)))
            f.write("\n" + "-" * 60 + "\n")
    except Exception:
        pass
    try:
        QMessageBox.critical(
            None,
            "Unexpected Error",
            "An unexpected error occurred and has been logged.\n"
            f"Details: {value}\n\n"
            "You can continue using Eva, but please report this if it happens again.",
        )
    except Exception:
        pass
    import sys

    sys.__excepthook__(exctype, value, tb)


def hash_password(password: str) -> str:
    """Salted PBKDF2 hash stored as 'pbkdf2$<iterations>$<salt_hex>$<digest_hex>'."""
    salt = os.urandom(16)
    iterations = 200_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"pbkdf2${iterations}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """
    Accept both the new salted PBKDF2 format and the legacy unsalted SHA-256
    hex digest so existing clinic passwords keep working after upgrades.
    """
    if not stored_hash:
        return False
    if stored_hash.startswith("pbkdf2$"):
        try:
            _, iterations_s, salt_hex, digest_hex = stored_hash.split("$", 3)
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(digest_hex)
            iterations = int(iterations_s)
        except (ValueError, IndexError):
            return False
        actual = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt, iterations
        )
        return hmac.compare_digest(actual, expected)
    legacy = hashlib.sha256(password.encode("utf-8")).hexdigest()
    return hmac.compare_digest(legacy, stored_hash)


def get_prescriptions_folder(settings) -> Path:
    folder = settings.get("prescriptions_folder", "")
    if folder and Path(folder).exists():
        return Path(folder)
    default = DATA_DIR / "prescriptions"
    default.mkdir(parents=True, exist_ok=True)
    return default


def sanitize_filename_part(s: str) -> str:
    s = (s or "").strip()
    for ch in '\\/:*?"<>|-':
        s = s.replace(ch, "_")
    s = " ".join(s.split())
    s = s.replace(" ", "_")
    return s or "Unknown"


def generate_prescription_filename(
    folder: Path, patient_name: str, diagnosis: str, ext: str = "png"
) -> Path:
    name_part = sanitize_filename_part(patient_name)
    disease_part = sanitize_filename_part(diagnosis)
    base = f"{name_part}-{disease_part}"
    candidate = folder / f"{base}.{ext}"
    counter = 2
    while candidate.exists():
        candidate = folder / f"{base}_{counter}.{ext}"
        counter += 1
    return candidate


def _parse_legacy_name_disease(filepath: Path) -> Tuple[str, str]:
    """Best-effort reconstruction of (patient, diagnosis) from old filenames."""
    stem = filepath.stem
    if "-" in stem:
        name_part, disease_part = stem.split("-", 1)
    else:
        name_part, disease_part = stem, ""
    if "_" in disease_part:
        base, suffix = disease_part.rsplit("_", 1)
        if suffix.isdigit():
            disease_part = base
    return name_part.replace("_", " "), disease_part.replace("_", " ")


def sync_history_index_from_folder(settings) -> int:
    """
    Backfill PrescriptionRecord rows for any *.png in the prescriptions folder
    that is not already indexed. Returns the number of rows added.
    """
    folder = get_prescriptions_folder(settings)
    files = list(folder.glob("*.png"))
    if not files:
        return 0
    session = SessionLocal()
    added = 0
    try:
        known_paths = {
            p for (p,) in session.query(PrescriptionRecord.file_path).all() if p
        }
        for fp in files:
            fp_str = str(fp)
            if fp_str in known_paths:
                continue
            name_part, disease_part = _parse_legacy_name_disease(fp)
            try:
                mtime = datetime.fromtimestamp(fp.stat().st_mtime)
            except Exception:
                mtime = datetime.now()
            session.add(
                PrescriptionRecord(
                    patient_name=name_part,
                    diagnosis=disease_part,
                    date=mtime.strftime("%Y-%m-%d"),
                    drugs_json="[]",
                    created_at=mtime.isoformat(),
                    file_path=fp_str,
                )
            )
            added += 1
        if added:
            session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
    return added


def backup_database_to(dest_folder: str) -> str:
    if not DB_PATH.exists():
        raise FileNotFoundError("No database file found to back up.")
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest_path = Path(dest_folder) / f"eva_backup_{ts}.db"
    safe_backup_db(dest_path)
    return str(dest_path)


def auto_backup_to(dest_folder: str) -> str:
    if not DB_PATH.exists():
        raise FileNotFoundError("No database file found to back up.")
    dest_dir = Path(dest_folder)
    for old_file in dest_dir.glob("eva_auto_backup*.db"):
        try:
            old_file.unlink()
        except Exception:
            pass
    dest_path = dest_dir / "eva_auto_backup.db"
    safe_backup_db(dest_path)
    return str(dest_path)
