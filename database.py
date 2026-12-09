# =====================================================
# EXPOSE MAFIA - DATABASE
# =====================================================

import os
import sqlite3
import logging

from datetime import datetime
from zoneinfo import ZoneInfo

import config


logger = logging.getLogger(__name__)

TIMEZONE = ZoneInfo(
    getattr(config, "TIMEZONE", "Asia/Kolkata")
)

DATABASE_FILE = getattr(
    config,
    "DATABASE_FILE",
    "data/expose_mafia.db"
)


# =====================================================
# CONNECTION & HELPERS
# =====================================================

def get_connection():

    folder = os.path.dirname(DATABASE_FILE)

    if folder:
        os.makedirs(folder, exist_ok=True)

    conn = sqlite3.connect(
        DATABASE_FILE,
        timeout=30
    )

    conn.row_factory = sqlite3.Row

    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 30000")

    return conn


def current_time():

    return datetime.now(TIMEZONE).strftime(
        "%Y-%m-%d %H:%M:%S"
    )


def row_to_dict(row):

    return dict(row) if row else None


def ensure_column(conn, table, column, definition):

    columns = {
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    }

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} "
            f"ADD COLUMN {column} {definition}"
        )


# =====================================================
# DATABASE INITIALIZATION
# =====================================================

def init_db():

    conn = get_connection()

    try:

        conn.executescript("""

        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            joined_at TEXT,
            is_verified INTEGER DEFAULT 0
        );


        CREATE TABLE IF NOT EXISTS scammers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER UNIQUE,
            username TEXT,
            display_name TEXT,
            total_approved_reports INTEGER DEFAULT 0,
            yd_score INTEGER DEFAULT 0,
            is_cleared INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        );


        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id TEXT UNIQUE,
            reporter_id INTEGER,
            scammer_id INTEGER,
            scammer_username TEXT,
            scammer_chat_id INTEGER,
            scammer_name TEXT,
            amount REAL,
            currency TEXT,
            description TEXT,
            proof_link TEXT,
            status TEXT DEFAULT 'Pending Approval',
            exposure_message_id INTEGER,
            admin_notified INTEGER DEFAULT 0,
            notification_error TEXT,
            created_at TEXT,
            updated_at TEXT,

            FOREIGN KEY(reporter_id)
                REFERENCES users(user_id),

            FOREIGN KEY(scammer_id)
                REFERENCES scammers(id)
        );


        CREATE TABLE IF NOT EXISTS appeals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appeal_id TEXT UNIQUE,
            report_id TEXT,
            user_id INTEGER,
            description TEXT,
            exposure_link TEXT,
            status TEXT DEFAULT 'Pending',
            review_note TEXT,
            reviewed_by INTEGER,
            admin_notified INTEGER DEFAULT 0,
            notification_error TEXT,
            created_at TEXT,
            updated_at TEXT,

            FOREIGN KEY(report_id)
                REFERENCES reports(report_id),

            FOREIGN KEY(user_id)
                REFERENCES users(user_id)
        );


        CREATE TABLE IF NOT EXISTS moderators (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            added_by INTEGER,
            added_at TEXT
        );


        CREATE TABLE IF NOT EXISTS admin_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            admin_username TEXT,
            action TEXT,
            target_id TEXT,
            details TEXT,
            created_at TEXT
        );


        CREATE TABLE IF NOT EXISTS groups_data (
            group_id INTEGER PRIMARY KEY,
            group_name TEXT,
            group_link TEXT,
            added_at TEXT,
            is_active INTEGER DEFAULT 1
        );


        CREATE TABLE IF NOT EXISTS broadcasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER,
            message TEXT,
            target_type TEXT,
            status TEXT DEFAULT 'Pending',
            total_recipients INTEGER DEFAULT 0,
            successful INTEGER DEFAULT 0,
            failed INTEGER DEFAULT 0,
            remaining INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        );


        CREATE TABLE IF NOT EXISTS backup_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT,
            backup_type TEXT,
            created_at TEXT,
            created_by INTEGER
        );


        CREATE TABLE IF NOT EXISTS bot_settings (
            setting_key TEXT PRIMARY KEY,
            setting_value TEXT,
            updated_at TEXT
        );


        CREATE INDEX IF NOT EXISTS idx_reports_status
        ON reports(status);

        CREATE INDEX IF NOT EXISTS idx_reports_reporter
        ON reports(reporter_id);

        CREATE INDEX IF NOT EXISTS idx_reports_scammer
        ON reports(scammer_id);

        CREATE INDEX IF NOT EXISTS idx_appeals_status
        ON appeals(status);

        CREATE INDEX IF NOT EXISTS idx_appeals_user
        ON appeals(user_id);

        """)

        # Additive migrations for existing databases.

        ensure_column(
            conn, "reports",
            "exposure_message_id", "INTEGER"
        )

        ensure_column(
            conn, "reports",
            "admin_notified", "INTEGER DEFAULT 0"
        )

        ensure_column(
            conn, "reports",
            "notification_error", "TEXT"
        )

        ensure_column(
            conn, "appeals",
            "review_note", "TEXT"
        )

        ensure_column(
            conn, "appeals",
            "reviewed_by", "INTEGER"
        )

        ensure_column(
            conn, "appeals",
            "admin_notified", "INTEGER DEFAULT 0"
        )

        ensure_column(
            conn, "appeals",
            "notification_error", "TEXT"
        )

        conn.commit()

        logger.info("Database initialized successfully.")

    finally:
        conn.close()


# =====================================================
# USERS
# =====================================================

def add_user(user_id, username=None, first_name=None):

    conn = get_connection()

    try:

        conn.execute(
            """
            INSERT INTO users (
                user_id, username, first_name, joined_at
            )
            VALUES (?, ?, ?, ?)

            ON CONFLICT(user_id)
            DO UPDATE SET
                username = excluded.username,
                first_name = excluded.first_name
            """,
            (
                user_id,
                username,
                first_name,
                current_time()
            )
        )

        conn.commit()

    finally:
        conn.close()


def get_user(user_id):

    conn = get_connection()

    try:

        row = conn.execute(
            "SELECT * FROM users WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        return row_to_dict(row)

    finally:
        conn.close()


def get_all_users():

    conn = get_connection()

    try:

        rows = conn.execute(
            "SELECT user_id FROM users ORDER BY user_id"
        ).fetchall()

        return [row["user_id"] for row in rows]

    finally:
        conn.close()


def set_user_verified(user_id, verified=True):

    conn = get_connection()

    try:

        conn.execute(
            """
            UPDATE users
            SET is_verified = ?
            WHERE user_id = ?
            """,
            (1 if verified else 0, user_id)
        )

        conn.commit()

    finally:
        conn.close()


# =====================================================
# SCAMMERS
# =====================================================

def get_or_create_scammer(
    chat_id,
    username=None,
    display_name=None
):

    conn = get_connection()

    try:

        if chat_id is not None:

            conn.execute(
                """
                INSERT INTO scammers (
                    chat_id, username, display_name,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?)

                ON CONFLICT(chat_id)
                DO UPDATE SET
                    username = COALESCE(
                        excluded.username, scammers.username
                    ),
                    display_name = COALESCE(
                        excluded.display_name, scammers.display_name
                    ),
                    updated_at = excluded.updated_at
                """,
                (
                    chat_id,
                    username,
                    display_name,
                    current_time(),
                    current_time()
                )
            )

            row = conn.execute(
                "SELECT * FROM scammers WHERE chat_id = ?",
                (chat_id,)
            ).fetchone()

        else:

            row = None

            if username:
                row = conn.execute(
                    """
                    SELECT *
                    FROM scammers
                    WHERE LOWER(username) = LOWER(?)
                    LIMIT 1
                    """,
                    (username,)
                ).fetchone()

            if row:
                conn.execute(
                    """
                    UPDATE scammers
                    SET display_name = COALESCE(?, display_name),
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        display_name,
                        current_time(),
                        row["id"]
                    )
                )

                row = conn.execute(
                    "SELECT * FROM scammers WHERE id = ?",
                    (row["id"],)
                ).fetchone()

            else:

                cursor = conn.execute(
                    """
                    INSERT INTO scammers (
                        chat_id, username, display_name,
                        created_at, updated_at
                    )
                    VALUES (NULL, ?, ?, ?, ?)
                    """,
                    (
                        username,
                        display_name,
                        current_time(),
                        current_time()
                    )
                )

                row = conn.execute(
                    "SELECT * FROM scammers WHERE id = ?",
                    (cursor.lastrowid,)
                ).fetchone()

        conn.commit()

        return row_to_dict(row)

    finally:
        conn.close()


def get_scammer(chat_id):

    conn = get_connection()

    try:

        row = conn.execute(
            "SELECT * FROM scammers WHERE chat_id = ?",
            (chat_id,)
        ).fetchone()

        return row_to_dict(row)

    finally:
        conn.close()


def get_scammer_by_chat_id(chat_id):

    return get_scammer(chat_id)


def get_scammer_by_username(username):

    conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT *
            FROM scammers
            WHERE LOWER(username) = LOWER(?)
            LIMIT 1
            """,
            (username.lstrip("@"),)
        ).fetchone()

        return row_to_dict(row)

    finally:
        conn.close()


def update_yd_score(scammer_id):

    conn = get_connection()

    try:

        count = conn.execute(
            """
            SELECT COUNT(*) AS total
            FROM reports
            WHERE scammer_id = ?
              AND status = 'Approved'
            """,
            (scammer_id,)
        ).fetchone()["total"]

        conn.execute(
            """
            UPDATE scammers
            SET total_approved_reports = ?,
                yd_score = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                count,
                count,
                current_time(),
                scammer_id
            )
        )

        conn.commit()

        return count

    finally:
        conn.close()


# =====================================================
# REPORT ID
# =====================================================

def generate_report_id(conn=None):

    own_connection = conn is None

    if own_connection:
        conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT COALESCE(MAX(id), 0) + 1 AS next_id
            FROM reports
            """
        ).fetchone()

        return (
            f"{getattr(config, 'REPORT_PREFIX', 'EM')}-"
            f"{row['next_id']:05d}"
        )

    finally:

        if own_connection:
            conn.close()


# =====================================================
# CREATE REPORT
# =====================================================

def create_report(
    reporter_id,
    scammer_chat_id,
    scammer_username,
    scammer_name,
    amount,
    currency,
    description,
    proof_link
):

    conn = get_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        # User must exist before report creation.
        user = conn.execute(
            "SELECT user_id FROM users WHERE user_id = ?",
            (reporter_id,)
        ).fetchone()

        if not user:
            raise ValueError("Reporter is not registered.")

        # Find or create the correct scammer record.
        if scammer_chat_id is not None:

            conn.execute(
                """
                INSERT INTO scammers (
                    chat_id, username, display_name,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?)

                ON CONFLICT(chat_id)
                DO UPDATE SET
                    username = COALESCE(
                        excluded.username, scammers.username
                    ),
                    display_name = COALESCE(
                        excluded.display_name, scammers.display_name
                    ),
                    updated_at = excluded.updated_at
                """,
                (
                    scammer_chat_id,
                    scammer_username,
                    scammer_name,
                    current_time(),
                    current_time()
                )
            )

            scammer = conn.execute(
                "SELECT id FROM scammers WHERE chat_id = ?",
                (scammer_chat_id,)
            ).fetchone()

        else:

            scammer = None

            if scammer_username:

                scammer = conn.execute(
                    """
                    SELECT id
                    FROM scammers
                    WHERE LOWER(username) = LOWER(?)
                    LIMIT 1
                    """,
                    (scammer_username,)
                ).fetchone()

            if scammer:

                conn.execute(
                    """
                    UPDATE scammers
                    SET display_name = COALESCE(?, display_name),
                        updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        scammer_name,
                        current_time(),
                        scammer["id"]
                    )
                )

            else:

                cursor = conn.execute(
                    """
                    INSERT INTO scammers (
                        chat_id, username, display_name,
                        created_at, updated_at
                    )
                    VALUES (NULL, ?, ?, ?, ?)
                    """,
                    (
                        scammer_username,
                        scammer_name,
                        current_time(),
                        current_time()
                    )
                )

                scammer = {"id": cursor.lastrowid}

        report_id = generate_report_id(conn)

        conn.execute(
            """
            INSERT INTO reports (
                report_id,
                reporter_id,
                scammer_id,
                scammer_username,
                scammer_chat_id,
                scammer_name,
                amount,
                currency,
                description,
                proof_link,
                status,
                admin_notified,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                    'Pending Approval', 0, ?, ?)
            """,
            (
                report_id,
                reporter_id,
                scammer["id"],
                scammer_username,
                scammer_chat_id,
                scammer_name,
                amount,
                currency,
                description,
                proof_link,
                current_time(),
                current_time()
            )
        )

        conn.commit()

        return report_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# =====================================================
# REPORT FETCH
# =====================================================

def get_report(report_id):

    conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT
                reports.*,
                scammers.yd_score,
                scammers.total_approved_reports,
                scammers.is_cleared
            FROM reports
            LEFT JOIN scammers
                ON reports.scammer_id = scammers.id
            WHERE reports.report_id = ?
            """,
            (report_id,)
        ).fetchone()

        return row_to_dict(row)

    finally:
        conn.close()


def get_user_reports(user_id):

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE reporter_id = ?
            ORDER BY id DESC
            """,
            (user_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def get_scammer_reports(scammer_id):

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE scammer_id = ?
            ORDER BY id DESC
            """,
            (scammer_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def get_reports_by_status(status):

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE status = ?
            ORDER BY id DESC
            """,
            (status,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# =====================================================
# REPORT NOTIFICATION STATUS
# =====================================================

def set_report_notification_status(
    report_id,
    notified,
    error=None
):

    conn = get_connection()

    try:

        conn.execute(
            """
            UPDATE reports
            SET admin_notified = ?,
                notification_error = ?,
                updated_at = ?
            WHERE report_id = ?
            """,
            (
                1 if notified else 0,
                error,
                current_time(),
                report_id
            )
        )

        conn.commit()

    finally:
        conn.close()


def get_unnotified_reports():

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE admin_notified = 0
            ORDER BY id ASC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# =====================================================
# REPORT STATUS
# =====================================================

def update_report_status(report_id, status):

    allowed_statuses = {
        "Pending Approval",
        "Approved",
        "Rejected",
        "Appeal Cleared"
    }

    if status not in allowed_statuses:
        raise ValueError("Invalid report status.")

    conn = get_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        report = conn.execute(
            """
            SELECT scammer_id, status
            FROM reports
            WHERE report_id = ?
            """,
            (report_id,)
        ).fetchone()

        if not report:
            conn.rollback()
            return False

        if report["status"] != "Pending Approval":
            conn.rollback()
            return False

        conn.execute(
            """
            UPDATE reports
            SET status = ?,
                updated_at = ?
            WHERE report_id = ?
              AND status = 'Pending Approval'
            """,
            (
                status,
                current_time(),
                report_id
            )
        )

        if status == "Appeal Cleared":

            conn.execute(
                """
                UPDATE scammers
                SET is_cleared = 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    current_time(),
                    report["scammer_id"]
                )
            )

        conn.commit()

        if report["scammer_id"]:
            update_yd_score(report["scammer_id"])

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# =====================================================
# EXPOSURE MESSAGE
# =====================================================

def set_exposure_message_id(report_id, message_id):

    conn = get_connection()

    try:

        conn.execute(
            """
            UPDATE reports
            SET exposure_message_id = ?,
                updated_at = ?
            WHERE report_id = ?
            """,
            (
                message_id,
                current_time(),
                report_id
            )
        )

        conn.commit()

    finally:
        conn.close()


def get_exposure_message_id(report_id):

    conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT exposure_message_id
            FROM reports
            WHERE report_id = ?
            """,
            (report_id,)
        ).fetchone()

        return row["exposure_message_id"] if row else None

    finally:
        conn.close()


# =====================================================
# APPEAL ID
# =====================================================

def generate_appeal_id(conn=None):

    own_connection = conn is None

    if own_connection:
        conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT COALESCE(MAX(id), 0) + 1 AS next_id
            FROM appeals
            """
        ).fetchone()

        return f"EA-{row['next_id']:05d}"

    finally:

        if own_connection:
            conn.close()


# =====================================================
# CREATE APPEAL
# =====================================================

def create_appeal(
    report_id,
    user_id,
    description,
    exposure_link
):

    conn = get_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        report = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE report_id = ?
              AND reporter_id = ?
              AND status = 'Approved'
            """,
            (report_id, user_id)
        ).fetchone()

        if not report:
            raise ValueError(
                "Report not found or appeal is not allowed."
            )

        pending = conn.execute(
            """
            SELECT id
            FROM appeals
            WHERE report_id = ?
              AND status = 'Pending'
            """,
            (report_id,)
        ).fetchone()

        if pending:
            raise ValueError(
                "A pending appeal already exists."
            )

        appeal_id = generate_appeal_id(conn)

        conn.execute(
            """
            INSERT INTO appeals (
                appeal_id,
                report_id,
                user_id,
                description,
                exposure_link,
                status,
                admin_notified,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, 'Pending', 0, ?, ?)
            """,
            (
                appeal_id,
                report_id,
                user_id,
                description,
                exposure_link,
                current_time(),
                current_time()
            )
        )

        conn.commit()

        return appeal_id

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# =====================================================
# APPEAL FETCH
# =====================================================

def get_appeal(appeal_id):

    conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT *
            FROM appeals
            WHERE appeal_id = ?
            """,
            (appeal_id,)
        ).fetchone()

        return row_to_dict(row)

    finally:
        conn.close()


def get_user_appeals(user_id):

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM appeals
            WHERE user_id = ?
            ORDER BY id DESC
            """,
            (user_id,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def get_pending_appeals():

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM appeals
            WHERE status = 'Pending'
            ORDER BY id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def set_appeal_notification_status(
    appeal_id,
    notified,
    error=None
):

    conn = get_connection()

    try:

        conn.execute(
            """
            UPDATE appeals
            SET admin_notified = ?,
                notification_error = ?,
                updated_at = ?
            WHERE appeal_id = ?
            """,
            (
                1 if notified else 0,
                error,
                current_time(),
                appeal_id
            )
        )

        conn.commit()

    finally:
        conn.close()


# =====================================================
# UPDATE APPEAL STATUS
# =====================================================

def update_appeal_status(
    appeal_id,
    status,
    admin_id=None,
    review_note=None,
    reviewed_by=None
):

    if status not in {"Approved", "Rejected"}:
        raise ValueError("Invalid appeal status.")

    if admin_id is None:
        admin_id = reviewed_by

    conn = get_connection()

    try:

        conn.execute("BEGIN IMMEDIATE")

        appeal = conn.execute(
            """
            SELECT *
            FROM appeals
            WHERE appeal_id = ?
              AND status = 'Pending'
            """,
            (appeal_id,)
        ).fetchone()

        if not appeal:
            conn.rollback()
            return False

        report = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE report_id = ?
            """,
            (appeal["report_id"],)
        ).fetchone()

        if not report:
            conn.rollback()
            return False

        if status == "Approved":

            if report["status"] != "Approved":
                conn.rollback()
                return False

            conn.execute(
                """
                UPDATE reports
                SET status = 'Appeal Cleared',
                    updated_at = ?
                WHERE report_id = ?
                  AND status = 'Approved'
                """,
                (
                    current_time(),
                    appeal["report_id"]
                )
            )

            conn.execute(
                """
                UPDATE scammers
                SET is_cleared = 1,
                    updated_at = ?
                WHERE id = ?
                """,
                (
                    current_time(),
                    report["scammer_id"]
                )
            )

        conn.execute(
            """
            UPDATE appeals
            SET status = ?,
                reviewed_by = ?,
                review_note = ?,
                updated_at = ?
            WHERE appeal_id = ?
              AND status = 'Pending'
            """,
            (
                status,
                admin_id,
                review_note,
                current_time(),
                appeal_id
            )
        )

        conn.commit()

        if status == "Approved" and report["scammer_id"]:
            update_yd_score(report["scammer_id"])

        return True

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


# =====================================================
# MODERATOR MANAGEMENT
# =====================================================

def add_moderator(user_id, added_by):

    conn = get_connection()

    try:

        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO moderators (
                user_id, added_by, added_at
            )
            VALUES (?, ?, ?)
            """,
            (
                user_id,
                added_by,
                current_time()
            )
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def remove_moderator(user_id):

    conn = get_connection()

    try:

        cursor = conn.execute(
            "DELETE FROM moderators WHERE user_id = ?",
            (user_id,)
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def is_moderator(user_id):

    conn = get_connection()

    try:

        row = conn.execute(
            "SELECT user_id FROM moderators WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        return row is not None

    finally:
        conn.close()


def get_all_moderators():

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM moderators
            ORDER BY added_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# Compatibility alias.
get_moderators = get_all_moderators


# =====================================================
# ADMIN ACTIVITY
# =====================================================

def add_admin_activity(
    admin_id,
    admin_username=None,
    action="Action",
    target_id=None,
    details=None
):

    conn = get_connection()

    try:

        conn.execute(
            """
            INSERT INTO admin_activity (
                admin_id,
                admin_username,
                action,
                target_id,
                details,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                admin_id,
                admin_username,
                action,
                str(target_id) if target_id is not None else None,
                details,
                current_time()
            )
        )

        conn.commit()

    finally:
        conn.close()


def log_admin_activity(
    admin_id,
    admin_username=None,
    action="Action",
    target_id=None,
    details=None
):

    add_admin_activity(
        admin_id=admin_id,
        admin_username=admin_username,
        action=action,
        target_id=target_id,
        details=details
    )


def get_admin_activity(limit=50):

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM admin_activity
            ORDER BY id DESC
            LIMIT ?
            """,
            (limit,)
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# =====================================================
# GROUP MANAGEMENT
# =====================================================

def add_group(group_id, group_name, group_link):

    conn = get_connection()

    try:

        conn.execute(
            """
            INSERT INTO groups_data (
                group_id,
                group_name,
                group_link,
                added_at,
                is_active
            )
            VALUES (?, ?, ?, ?, 1)

            ON CONFLICT(group_id)
            DO UPDATE SET
                group_name = excluded.group_name,
                group_link = excluded.group_link,
                is_active = 1
            """,
            (
                group_id,
                group_name,
                group_link,
                current_time()
            )
        )

        conn.commit()

    finally:
        conn.close()


def remove_group(group_id):

    conn = get_connection()

    try:

        cursor = conn.execute(
            """
            UPDATE groups_data
            SET is_active = 0
            WHERE group_id = ?
            """,
            (group_id,)
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def get_all_groups():

    conn = get_connection()

    try:

        rows = conn.execute(
            """
            SELECT *
            FROM groups_data
            WHERE is_active = 1
            ORDER BY added_at DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


# =====================================================
# BOT SETTINGS / BANNERS
# =====================================================

def set_setting(key, value):

    conn = get_connection()

    try:

        conn.execute(
            """
            INSERT INTO bot_settings (
                setting_key,
                setting_value,
                updated_at
            )
            VALUES (?, ?, ?)

            ON CONFLICT(setting_key)
            DO UPDATE SET
                setting_value = excluded.setting_value,
                updated_at = excluded.updated_at
            """,
            (
                key,
                str(value) if value is not None else None,
                current_time()
            )
        )

        conn.commit()

    finally:
        conn.close()


def get_setting(key, default=None):

    conn = get_connection()

    try:

        row = conn.execute(
            """
            SELECT setting_value
            FROM bot_settings
            WHERE setting_key = ?
            """,
            (key,)
        ).fetchone()

        if not row:
            return default

        return row["setting_value"]

    finally:
        conn.close()


def delete_setting(key):

    conn = get_connection()

    try:

        cursor = conn.execute(
            "DELETE FROM bot_settings WHERE setting_key = ?",
            (key,)
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def set_banner(banner_type, file_id):

    allowed = {
        "welcome",
        "exposure",
        "appeal"
    }

    if banner_type not in allowed:
        raise ValueError("Invalid banner type.")

    set_setting(
        f"{banner_type}_banner",
        file_id
    )


def get_banner(banner_type):

    allowed = {
        "welcome",
        "exposure",
        "appeal"
    }

    if banner_type not in allowed:
        raise ValueError("Invalid banner type.")

    return get_setting(
        f"{banner_type}_banner"
    )


def remove_banner(banner_type):

    allowed = {
        "welcome",
        "exposure",
        "appeal"
    }

    if banner_type not in allowed:
        raise ValueError("Invalid banner type.")

    return delete_setting(
        f"{banner_type}_banner"
    )


# =====================================================
# DASHBOARD STATISTICS
# =====================================================

def get_dashboard_stats():

    conn = get_connection()

    try:

        stats = {}

        stats["total_users"] = conn.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        stats["total_reports"] = conn.execute(
            "SELECT COUNT(*) FROM reports"
        ).fetchone()[0]

        stats["pending_reports"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM reports
            WHERE status = 'Pending Approval'
            """
        ).fetchone()[0]

        stats["approved_reports"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM reports
            WHERE status = 'Approved'
            """
        ).fetchone()[0]

        stats["rejected_reports"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM reports
            WHERE status = 'Rejected'
            """
        ).fetchone()[0]

        stats["appeal_cleared_reports"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM reports
            WHERE status = 'Appeal Cleared'
            """
        ).fetchone()[0]

        stats["total_appeals"] = conn.execute(
            "SELECT COUNT(*) FROM appeals"
        ).fetchone()[0]

        stats["pending_appeals"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM appeals
            WHERE status = 'Pending'
            """
        ).fetchone()[0]

        stats["removed_scammers"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM scammers
            WHERE is_cleared = 1
            """
        ).fetchone()[0]

        stats["total_groups"] = conn.execute(
            """
            SELECT COUNT(*)
            FROM groups_data
            WHERE is_active = 1
            """
        ).fetchone()[0]

        return stats

    finally:
        conn.close()


def get_public_stats():

    stats = get_dashboard_stats()

    return {
        "total_users": stats["total_users"],
        "total_reports": stats["total_reports"],
        "pending_reports": stats["pending_reports"],
        "approved_reports": stats["approved_reports"],
        "rejected_reports": stats["rejected_reports"],
        "appeal_cleared_reports": stats["appeal_cleared_reports"]
    }


# =====================================================
# BROADCAST RECORDS
# =====================================================

def create_broadcast(
    admin_id,
    message,
    target_type="all"
):

    conn = get_connection()

    try:

        cursor = conn.execute(
            """
            INSERT INTO broadcasts (
                admin_id,
                message,
                target_type,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, 'Pending', ?, ?)
            """,
            (
                admin_id,
                message,
                target_type,
                current_time(),
                current_time()
            )
        )

        conn.commit()

        return cursor.lastrowid

    finally:
        conn.close()


def update_broadcast(
    broadcast_id,
    status,
    total_recipients,
    successful,
    failed,
    remaining=0
):

    conn = get_connection()

    try:

        conn.execute(
            """
            UPDATE broadcasts
            SET status = ?,
                total_recipients = ?,
                successful = ?,
                failed = ?,
                remaining = ?,
                updated_at = ?
            WHERE id = ?
            """,
            (
                status,
                total_recipients,
                successful,
                failed,
                remaining,
                current_time(),
                broadcast_id
            )
        )

        conn.commit()

    finally:
        conn.close()


# =====================================================
# BACKUP HISTORY
# =====================================================

def add_backup_history(
    file_name,
    backup_type,
    created_by=None
):

    conn = get_connection()

    try:

        conn.execute(
            """
            INSERT INTO backup_history (
                file_name,
                backup_type,
                created_at,
                created_by
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                file_name,
                backup_type,
                current_time(),
                created_by
            )
        )

        conn.commit()

    finally:
        conn.close()


# =====================================================
# BACKUP DATABASE
# =====================================================

def create_database_backup(destination):

    if not destination:
        raise ValueError("Backup destination is required.")

    folder = os.path.dirname(destination)

    if folder:
        os.makedirs(folder, exist_ok=True)

    source = get_connection()

    try:

        target = sqlite3.connect(destination)

        try:
            source.backup(target)
        finally:
            target.close()

        return destination

    finally:
        source.close()


# =====================================================
# VALIDATE BACKUP
# =====================================================

def validate_backup_file(path):

    if not os.path.isfile(path):
        return False

    try:

        conn = sqlite3.connect(path)

        try:

            result = conn.execute(
                "PRAGMA integrity_check"
            ).fetchone()

            if not result or result[0] != "ok":
                return False

            tables = {
                row[0]
                for row in conn.execute(
                    """
                    SELECT name
                    FROM sqlite_master
                    WHERE type = 'table'
                    """
                ).fetchall()
            }

            required = {
                "users",
                "scammers",
                "reports",
                "appeals",
                "moderators"
            }

            return required.issubset(tables)

        finally:
            conn.close()

    except sqlite3.Error:
        return False


# =====================================================
# RESTORE DATABASE
# =====================================================

def restore_database_backup(path):

    if not validate_backup_file(path):
        raise ValueError("Invalid backup database.")

    safety_path = (
        DATABASE_FILE
        + ".before_restore_"
        + datetime.now(TIMEZONE).strftime("%Y%m%d_%H%M%S")
    )

    if os.path.exists(DATABASE_FILE):
        create_database_backup(safety_path)

    source = sqlite3.connect(path)

    try:

        target = get_connection()

        try:

            source.backup(target)
            target.commit()

        finally:
            target.close()

    finally:
        source.close()

    logger.warning(
        "Database restored from backup: %s",
        path
    )

    return (
        safety_path
        if os.path.exists(safety_path)
        else None
    )


# =====================================================
# DIRECT INITIALIZATION
# =====================================================

if __name__ == "__main__":

    logging.basicConfig(level=logging.INFO)

    init_db()

    print("Expose Mafia database initialized successfully.")
