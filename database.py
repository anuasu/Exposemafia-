import sqlite3
import os
from datetime import datetime

from config import DATABASE_FILE, TIMEZONE

try:
    from zoneinfo import ZoneInfo
    IST = ZoneInfo(TIMEZONE)
except Exception:
    IST = None


# ==========================================
# DATABASE CONNECTION
# ==========================================

def get_connection():

    folder = os.path.dirname(DATABASE_FILE)

    if folder:
        os.makedirs(folder, exist_ok=True)

    conn = sqlite3.connect(DATABASE_FILE)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 10000")

    return conn


def current_time():

    if IST:
        return datetime.now(IST).strftime("%Y-%m-%d %H:%M:%S")

    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def ensure_column(conn, table, column, definition):

    columns = [
        row["name"]
        for row in conn.execute(
            f"PRAGMA table_info({table})"
        ).fetchall()
    ]

    if column not in columns:
        conn.execute(
            f"ALTER TABLE {table} ADD COLUMN {column} {definition}"
        )


# ==========================================
# DATABASE INITIALIZATION
# ==========================================

def init_db():

    conn = get_connection()

    try:

        cursor = conn.cursor()

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            joined_at TEXT,
            is_verified INTEGER DEFAULT 0
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS scammers (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            chat_id INTEGER UNIQUE NOT NULL,
            username TEXT,
            display_name TEXT,
            total_approved_reports INTEGER DEFAULT 0,
            yd_score INTEGER DEFAULT 0,
            is_cleared INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS reports (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            report_id TEXT UNIQUE NOT NULL,
            reporter_id INTEGER NOT NULL,
            scammer_id INTEGER NOT NULL,
            scammer_username TEXT,
            scammer_chat_id INTEGER NOT NULL,
            scammer_name TEXT,
            amount REAL,
            currency TEXT,
            description TEXT,
            proof_link TEXT,
            status TEXT DEFAULT 'Pending Approval',
            exposure_message_id INTEGER,
            created_at TEXT,
            updated_at TEXT,

            FOREIGN KEY (reporter_id)
                REFERENCES users(user_id),

            FOREIGN KEY (scammer_id)
                REFERENCES scammers(id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS appeals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            appeal_id TEXT UNIQUE NOT NULL,
            report_id TEXT NOT NULL,
            user_id INTEGER NOT NULL,
            description TEXT,
            exposure_link TEXT,
            status TEXT DEFAULT 'Pending',
            review_note TEXT,
            reviewed_by INTEGER,
            created_at TEXT,
            updated_at TEXT,

            FOREIGN KEY (report_id)
                REFERENCES reports(report_id),

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS moderators (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            added_by INTEGER,
            added_at TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS admin_activity (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            admin_username TEXT,
            action TEXT NOT NULL,
            target_id TEXT,
            details TEXT,
            created_at TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS groups_data (
            group_id INTEGER PRIMARY KEY,
            group_name TEXT,
            group_link TEXT,
            added_at TEXT,
            is_active INTEGER DEFAULT 1
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS broadcasts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            admin_id INTEGER NOT NULL,
            message TEXT,
            target_type TEXT,
            status TEXT DEFAULT 'Pending',
            total_recipients INTEGER DEFAULT 0,
            successful INTEGER DEFAULT 0,
            failed INTEGER DEFAULT 0,
            remaining INTEGER DEFAULT 0,
            created_at TEXT,
            updated_at TEXT
        )
        """)

        cursor.execute("""
        CREATE TABLE IF NOT EXISTS backup_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            file_name TEXT,
            backup_type TEXT,
            created_at TEXT,
            created_by INTEGER
        )
        """)

        # Existing database compatibility.
        ensure_column(
            conn, "reports", "exposure_message_id", "INTEGER"
        )

        ensure_column(
            conn, "appeals", "review_note", "TEXT"
        )

        ensure_column(
            conn, "appeals", "reviewed_by", "INTEGER"
        )

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_reports_scammer
        ON reports(scammer_id)
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_reports_reporter
        ON reports(reporter_id)
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_appeals_user
        ON appeals(user_id)
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_reports_status
        ON reports(status)
        """)

        cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_appeals_status
        ON appeals(status)
        """)

        conn.commit()

    finally:
        conn.close()

    print("EXPOSE MAFIA DATABASE INITIALIZED!")


# ==========================================
# USER MANAGEMENT
# ==========================================

def add_user(user_id, username=None, first_name=None):

    conn = get_connection()

    try:

        conn.execute("""
        INSERT INTO users (
            user_id, username, first_name, joined_at
        )
        VALUES (?, ?, ?, ?)

        ON CONFLICT(user_id) DO UPDATE SET
            username = excluded.username,
            first_name = excluded.first_name
        """, (
            user_id,
            username,
            first_name,
            current_time()
        ))

        conn.commit()

    finally:
        conn.close()


def get_user(user_id):

    conn = get_connection()

    try:

        user = conn.execute("""
        SELECT * FROM users WHERE user_id = ?
        """, (user_id,)).fetchone()

        return dict(user) if user else None

    finally:
        conn.close()


def get_all_users():

    conn = get_connection()

    try:

        users = conn.execute("""
        SELECT * FROM users ORDER BY joined_at DESC
        """).fetchall()

        return [dict(user) for user in users]

    finally:
        conn.close()


def set_user_verified(user_id, verified=True):

    conn = get_connection()

    try:

        conn.execute("""
        UPDATE users
        SET is_verified = ?
        WHERE user_id = ?
        """, (int(verified), user_id))

        conn.commit()

    finally:
        conn.close()


# ==========================================
# SCAMMER MANAGEMENT
# ==========================================

def get_or_create_scammer(
    chat_id,
    username=None,
    display_name=None
):

    conn = get_connection()

    try:

        conn.execute("""
        INSERT OR IGNORE INTO scammers (
            chat_id, username, display_name,
            created_at, updated_at
        )
        VALUES (?, ?, ?, ?, ?)
        """, (
            chat_id,
            username,
            display_name,
            current_time(),
            current_time()
        ))

        conn.execute("""
        UPDATE scammers
        SET
            username = COALESCE(?, username),
            display_name = COALESCE(?, display_name),
            updated_at = ?
        WHERE chat_id = ?
        """, (
            username,
            display_name,
            current_time(),
            chat_id
        ))

        scammer = conn.execute("""
        SELECT * FROM scammers WHERE chat_id = ?
        """, (chat_id,)).fetchone()

        conn.commit()

        return dict(scammer) if scammer else None

    finally:
        conn.close()


def get_scammer(chat_id):

    conn = get_connection()

    try:

        scammer = conn.execute("""
        SELECT * FROM scammers WHERE chat_id = ?
        """, (chat_id,)).fetchone()

        return dict(scammer) if scammer else None

    finally:
        conn.close()


def get_scammer_by_chat_id(chat_id):
    return get_scammer(chat_id)


def update_yd_score(scammer_id):

    conn = get_connection()

    try:

        approved_count = conn.execute("""
        SELECT COUNT(*)
        FROM reports
        WHERE scammer_id = ?
        AND status = 'Approved'
        """, (scammer_id,)).fetchone()[0]

        conn.execute("""
        UPDATE scammers
        SET
            total_approved_reports = ?,
            yd_score = ?,
            updated_at = ?
        WHERE id = ?
        """, (
            approved_count,
            approved_count,
            current_time(),
            scammer_id
        ))

        conn.commit()

        return approved_count

    finally:
        conn.close()


# ==========================================
# REPORT MANAGEMENT
# ==========================================

def generate_report_id():

    conn = get_connection()

    try:

        last = conn.execute("""
        SELECT id FROM reports
        ORDER BY id DESC LIMIT 1
        """).fetchone()

        number = last["id"] + 1 if last else 1

        return f"EM-{number:05d}"

    finally:
        conn.close()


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

    scammer = get_or_create_scammer(
        scammer_chat_id,
        scammer_username,
        scammer_name
    )

    if not scammer:
        raise ValueError("Could not create scammer profile.")

    conn = get_connection()

    try:

        report_id = generate_report_id()

        conn.execute("""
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
            created_at,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
                'Pending Approval', ?, ?)
        """, (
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
        ))

        conn.commit()

        return report_id

    finally:
        conn.close()


def get_report(report_id):

    conn = get_connection()

    try:

        report = conn.execute("""
        SELECT
            reports.*,
            scammers.yd_score,
            scammers.total_approved_reports,
            scammers.is_cleared
        FROM reports
        JOIN scammers
        ON reports.scammer_id = scammers.id
        WHERE reports.report_id = ?
        """, (report_id,)).fetchone()

        return dict(report) if report else None

    finally:
        conn.close()


def get_user_reports(user_id):

    conn = get_connection()

    try:

        reports = conn.execute("""
        SELECT * FROM reports
        WHERE reporter_id = ?
        ORDER BY created_at DESC
        """, (user_id,)).fetchall()

        return [dict(report) for report in reports]

    finally:
        conn.close()


def get_scammer_reports(chat_id):

    conn = get_connection()

    try:

        reports = conn.execute("""
        SELECT * FROM reports
        WHERE scammer_chat_id = ?
        ORDER BY created_at DESC
        """, (chat_id,)).fetchall()

        return [dict(report) for report in reports]

    finally:
        conn.close()


def update_report_status(report_id, status):

    allowed = [
        "Pending Approval",
        "Approved",
        "Rejected",
        "Appeal Cleared"
    ]

    if status not in allowed:
        raise ValueError("Invalid report status")

    conn = get_connection()

    try:

        report = conn.execute("""
        SELECT scammer_id FROM reports
        WHERE report_id = ?
        """, (report_id,)).fetchone()

        if not report:
            return False

        conn.execute("""
        UPDATE reports
        SET status = ?, updated_at = ?
        WHERE report_id = ?
        """, (
            status,
            current_time(),
            report_id
        ))

        scammer_id = report["scammer_id"]

        if status == "Appeal Cleared":

            conn.execute("""
            UPDATE scammers
            SET is_cleared = 1,
                updated_at = ?
            WHERE id = ?
            """, (current_time(), scammer_id))

        elif status == "Approved":

            conn.execute("""
            UPDATE scammers
            SET is_cleared = 0,
                updated_at = ?
            WHERE id = ?
            """, (current_time(), scammer_id))

        conn.commit()

    finally:
        conn.close()

    update_yd_score(scammer_id)

    return True


def set_exposure_message_id(report_id, message_id):

    conn = get_connection()

    try:

        conn.execute("""
        UPDATE reports
        SET exposure_message_id = ?, updated_at = ?
        WHERE report_id = ?
        """, (
            message_id,
            current_time(),
            report_id
        ))

        conn.commit()

    finally:
        conn.close()


# ==========================================
# APPEAL MANAGEMENT
# ==========================================

def create_appeal(
    report_id,
    user_id,
    description,
    exposure_link=None
):

    conn = get_connection()

    try:

        report = conn.execute("""
        SELECT * FROM reports
        WHERE report_id = ? AND reporter_id = ?
        """, (report_id, user_id)).fetchone()

        if not report or report["status"] != "Approved":
            return None

        pending = conn.execute("""
        SELECT id FROM appeals
        WHERE report_id = ?
        AND user_id = ?
        AND status = 'Pending'
        """, (report_id, user_id)).fetchone()

        if pending:
            return None

        last = conn.execute("""
        SELECT id FROM appeals
        ORDER BY id DESC LIMIT 1
        """).fetchone()

        number = last["id"] + 1 if last else 1

        appeal_id = f"EA-{number:05d}"

        conn.execute("""
        INSERT INTO appeals (
            appeal_id,
            report_id,
            user_id,
            description,
            exposure_link,
            status,
            created_at,
            updated_at
        )
        VALUES (?, ?, ?, ?, ?, 'Pending', ?, ?)
        """, (
            appeal_id,
            report_id,
            user_id,
            description,
            exposure_link,
            current_time(),
            current_time()
        ))

        conn.commit()

        return appeal_id

    finally:
        conn.close()


def get_appeal(appeal_id):

    conn = get_connection()

    try:

        appeal = conn.execute("""
        SELECT * FROM appeals
        WHERE appeal_id = ?
        """, (appeal_id,)).fetchone()

        return dict(appeal) if appeal else None

    finally:
        conn.close()


def get_user_appeals(user_id):

    conn = get_connection()

    try:

        appeals = conn.execute("""
        SELECT * FROM appeals
        WHERE user_id = ?
        ORDER BY created_at DESC
        """, (user_id,)).fetchall()

        return [dict(appeal) for appeal in appeals]

    finally:
        conn.close()


def update_appeal_status(
    appeal_id,
    status,
    admin_id=None,
    review_note=None,
    reviewed_by=None
):

    if status not in ["Approved", "Rejected"]:
        raise ValueError("Invalid appeal status")

    if admin_id is None:
        admin_id = reviewed_by

    conn = get_connection()

    try:

        appeal = conn.execute("""
        SELECT * FROM appeals
        WHERE appeal_id = ?
        AND status = 'Pending'
        """, (appeal_id,)).fetchone()

        if not appeal:
            return False

        conn.execute("""
        UPDATE appeals
        SET
            status = ?,
            reviewed_by = ?,
            review_note = ?,
            updated_at = ?
        WHERE appeal_id = ?
        AND status = 'Pending'
        """, (
            status,
            admin_id,
            review_note,
            current_time(),
            appeal_id
        ))

        if status == "Approved":

            conn.execute("""
            UPDATE reports
            SET status = 'Appeal Cleared',
                updated_at = ?
            WHERE report_id = ?
            """, (
                current_time(),
                appeal["report_id"]
            ))

            conn.execute("""
            UPDATE scammers
            SET is_cleared = 1,
                updated_at = ?
            WHERE id = (
                SELECT scammer_id
                FROM reports
                WHERE report_id = ?
            )
            """, (
                current_time(),
                appeal["report_id"]
            ))

        conn.commit()

    finally:
        conn.close()

    report = get_report(appeal["report_id"])

    if report:
        update_yd_score(report["scammer_id"])

    return True


# ==========================================
# MODERATOR MANAGEMENT
# ==========================================

def add_moderator(
    user_id,
    username=None,
    first_name=None,
    added_by=None
):

    conn = get_connection()

    try:

        conn.execute("""
        INSERT OR REPLACE INTO moderators (
            user_id,
            username,
            first_name,
            added_by,
            added_at
        )
        VALUES (?, ?, ?, ?, ?)
        """, (
            user_id,
            username,
            first_name,
            added_by,
            current_time()
        ))

        conn.commit()

    finally:
        conn.close()


def remove_moderator(user_id):

    conn = get_connection()

    try:

        cursor = conn.execute("""
        DELETE FROM moderators
        WHERE user_id = ?
        """, (user_id,))

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


def is_moderator(user_id):

    conn = get_connection()

    try:

        result = conn.execute("""
        SELECT user_id FROM moderators
        WHERE user_id = ?
        """, (user_id,)).fetchone()

        return result is not None

    finally:
        conn.close()


def get_moderators():

    conn = get_connection()

    try:

        moderators = conn.execute("""
        SELECT * FROM moderators
        ORDER BY added_at DESC
        """).fetchall()

        return [dict(mod) for mod in moderators]

    finally:
        conn.close()


# ==========================================
# ADMIN ACTIVITY
# ==========================================

def add_admin_activity(
    admin_id,
    admin_username,
    action,
    target_id=None,
    details=None
):

    conn = get_connection()

    try:

        conn.execute("""
        INSERT INTO admin_activity (
            admin_id,
            admin_username,
            action,
            target_id,
            details,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
        """, (
            admin_id,
            admin_username,
            action,
            target_id,
            details,
            current_time()
        ))

        conn.commit()

    finally:
        conn.close()


# Compatibility alias used by admin_handlers.py
def log_admin_activity(
    admin_id,
    admin_username=None,
    action=None,
    target_id=None,
    details=None
):

    return add_admin_activity(
        admin_id=admin_id,
        admin_username=admin_username,
        action=action,
        target_id=target_id,
        details=details
    )


def get_admin_activity(admin_id=None):

    conn = get_connection()

    try:

        if admin_id:

            records = conn.execute("""
            SELECT * FROM admin_activity
            WHERE admin_id = ?
            ORDER BY id DESC
            """, (admin_id,)).fetchall()

        else:

            records = conn.execute("""
            SELECT * FROM admin_activity
            ORDER BY id DESC
            """).fetchall()

        return [dict(record) for record in records]

    finally:
        conn.close()


# ==========================================
# GROUP MANAGEMENT
# ==========================================

def add_group(group_id, group_name=None, group_link=None):

    conn = get_connection()

    try:

        conn.execute("""
        INSERT OR REPLACE INTO groups_data (
            group_id,
            group_name,
            group_link,
            added_at,
            is_active
        )
        VALUES (?, ?, ?, ?, 1)
        """, (
            group_id,
            group_name,
            group_link,
            current_time()
        ))

        conn.commit()

    finally:
        conn.close()


def get_all_groups():

    conn = get_connection()

    try:

        groups = conn.execute("""
        SELECT * FROM groups_data
        WHERE is_active = 1
        """).fetchall()

        return [dict(group) for group in groups]

    finally:
        conn.close()


# ==========================================
# DASHBOARD STATISTICS
# ==========================================

def get_dashboard_stats():

    conn = get_connection()

    try:

        stats = {}

        stats["total_users"] = conn.execute("""
        SELECT COUNT(*) FROM users
        """).fetchone()[0]

        stats["total_reports"] = conn.execute("""
        SELECT COUNT(*) FROM reports
        """).fetchone()[0]

        stats["approved_reports"] = conn.execute("""
        SELECT COUNT(*) FROM reports
        WHERE status = 'Approved'
        """).fetchone()[0]

        stats["pending_reports"] = conn.execute("""
        SELECT COUNT(*) FROM reports
        WHERE status = 'Pending Approval'
        """).fetchone()[0]

        stats["rejected_reports"] = conn.execute("""
        SELECT COUNT(*) FROM reports
        WHERE status = 'Rejected'
        """).fetchone()[0]

        stats["total_appeals"] = conn.execute("""
        SELECT COUNT(*) FROM appeals
        """).fetchone()[0]

        stats["removed_scammers"] = conn.execute("""
        SELECT COUNT(*) FROM scammers
        WHERE is_cleared = 1
        """).fetchone()[0]

        stats["total_groups"] = conn.execute("""
        SELECT COUNT(*) FROM groups_data
        WHERE is_active = 1
        """).fetchone()[0]

        return stats

    finally:
        conn.close()


# ==========================================
# DATABASE TEST
# ==========================================

if __name__ == "__main__":

    init_db()

    print("Database test completed successfully!")
