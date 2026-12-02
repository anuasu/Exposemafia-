import logging
import sqlite3

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
    MessageHandler,
    CommandHandler,
    filters,
)

import config
import database
import keyboards
import channel_handlers


logger = logging.getLogger(__name__)


# ==========================================
# DATABASE HELPERS
# ==========================================

def fetch_report(report_id):

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:
        row = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE report_id = ?
            """,
            (report_id,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()


def get_pending_reports():

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:
        rows = conn.execute(
            """
            SELECT *
            FROM reports
            WHERE status = 'Pending Approval'
            ORDER BY id DESC
            """
        ).fetchall()

        return [dict(row) for row in rows]

    finally:
        conn.close()


def update_report_status(report_id, status, message_id=None):

    conn = database.get_connection()

    try:
        conn.execute(
            """
            UPDATE reports
            SET status = ?,
                exposure_message_id = COALESCE(?, exposure_message_id),
                updated_at = CURRENT_TIMESTAMP
            WHERE report_id = ?
            """,
            (status, message_id, report_id)
        )

        conn.commit()

    finally:
        conn.close()


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_admin(user_id):

    return (
        user_id in config.SUPER_ADMIN_IDS
        or database.is_moderator(user_id)
    )


# ==========================================
# ADMIN ACTIVITY LOG
# ==========================================

def save_admin_activity(
    admin_id,
    admin_username,
    action,
    report_id,
    details
):

    database.log_admin_activity(
        admin_id=admin_id,
        admin_username=admin_username,
        action=action,
        target_id=report_id,
        details=details
    )


# ==========================================
# ADMIN LOG CHANNEL
# ==========================================

async def send_admin_log(
    context,
    report,
    admin,
    status,
    note="No Note"
):

    if not config.ADMIN_LOG_CHANNEL_ID:
        return

    username = report.get("scammer_username")

    username_text = (
        f"@{username}" if username else "Not available"
    )

    text = (
        "📋 <b>EXPOSE MAFIA - ADMIN LOG</b>\n\n"
        f"🆔 <b>Report ID:</b> {report['report_id']}\n"
        f"👤 <b>Scammer:</b> {username_text}\n"
        f"🆔 <b>Scammer Chat ID:</b> "
        f"{report['scammer_chat_id']}\n\n"
        f"🛡 <b>Admin:</b> "
        f"@{admin.username or 'No Username'}\n"
        f"🆔 <b>Admin ID:</b> {admin.id}\n"
        f"📌 <b>Status:</b> {status}\n"
        f"📝 <b>Note:</b> {note}"
    )

    try:

        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=text,
            parse_mode="HTML"
        )

    except Exception:
        logger.exception("Admin log channel message failed")


# ==========================================
# PENDING REPORT LIST
# ==========================================

async def pending_reports(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        await query.message.reply_text("⛔ Access denied.")
        return

    reports = get_pending_reports()

    if not reports:
        await query.message.reply_text(
            "✅ No pending reports found."
        )
        return

    await query.message.reply_text(
        f"📋 Pending Reports: {len(reports)}"
    )

    for report in reports:

        text = (
            "🚨 <b>NEW REPORT</b>\n\n"
            f"📄 <b>Report ID:</b> {report['report_id']}\n"
            f"👤 <b>Username:</b> "
            f"@{report.get('scammer_username') or 'Not provided'}\n"
            f"🆔 <b>Chat ID:</b> {report['scammer_chat_id']}\n"
            f"📛 <b>Name:</b> {report['scammer_name']}\n"
            f"💰 <b>Amount:</b> "
            f"{report['amount']} {report['currency']}\n\n"
            f"📝 <b>Description:</b>\n"
            f"{report['description']}\n\n"
            f"📂 <b>Proof:</b> {report['proof_link']}\n\n"
            f"📌 <b>Status:</b> {report['status']}"
        )

        await query.message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboards.report_review_keyboard(
                report["report_id"]
            )
        )


# ==========================================
# APPROVE REPORT
# ==========================================

async def approve_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        return

    report_id = query.data.replace(
        "approve_report_", "", 1
    )

    report = fetch_report(report_id)

    if not report:
        await query.message.reply_text(
            "❌ Report not found."
        )
        return

    if report["status"] != "Pending Approval":
        await query.message.reply_text(
            "⚠️ This report has already been reviewed."
        )
        return

    try:

        # Update approved report count and YD score.
        database.update_yd_score(
            report["scammer_id"]
        )

        conn = database.get_connection()

        try:
            conn.execute(
                """
                UPDATE reports
                SET status = 'Approved',
                    updated_at = CURRENT_TIMESTAMP
                WHERE report_id = ?
                """,
                (report_id,)
            )
            conn.commit()

        finally:
            conn.close()

        # Get updated scammer information.
        conn = database.get_connection()
        conn.row_factory = sqlite3.Row

        try:
            scammer = conn.execute(
                """
                SELECT total_approved_reports, yd_score
                FROM scammers
                WHERE id = ?
                """,
                (report["scammer_id"],)
            ).fetchone()

        finally:
            conn.close()

        report["total_approved_reports"] = (
            scammer["total_approved_reports"] if scammer else 1
        )

        report["yd_score"] = (
            scammer["yd_score"] if scammer else 0
        )

        # Publish exposure post.
        message_id = await channel_handlers.publish_exposure(
            context,
            report
        )

        # Save public message ID.
        update_report_status(
            report_id,
            "Approved",
            message_id
        )

        # Save admin activity.
        save_admin_activity(
            admin.id,
            admin.username,
            "Report Approved",
            report_id,
            "Report approved and published."
        )

        # Admin log channel.
        await send_admin_log(
            context,
            report,
            admin,
            "Approved"
        )

        # Notify reporter.
        try:
            await context.bot.send_message(
                chat_id=report["reporter_id"],
                text=(
                    "✅ Your report has been approved.\n\n"
                    f"Report ID: {report_id}\n"
                    "The report has been published."
                )
            )
        except Exception:
            logger.warning("Could not notify report submitter.")

        await query.message.reply_text(
            f"✅ Report {report_id} approved and published."
        )

    except Exception:

        logger.exception("Report approval failed.")

        await query.message.reply_text(
            "⚠️ Approval failed. Check bot logs and channel permissions."
        )


# ==========================================
# REJECT REPORT START
# ==========================================

async def reject_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        return

    report_id = query.data.replace(
        "reject_report_", "", 1
    )

    report = fetch_report(report_id)

    if not report or report["status"] != "Pending Approval":
        await query.message.reply_text(
            "⚠️ This report is unavailable or already reviewed."
        )
        return

    context.user_data["reject_report_id"] = report_id

    keyboard = [
        [
            InlineKeyboardButton(
                "⚡ Quick Reject",
                callback_data="quick_reject"
            )
        ],
        [
            InlineKeyboardButton(
                "📝 Add Review Note",
                callback_data="add_rejection_note"
            )
        ]
    ]

    await query.message.reply_text(
        f"❌ Reject Report: {report_id}\n\n"
        "Choose rejection method:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ==========================================
# QUICK REJECT
# ==========================================

async def quick_reject(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        return

    report_id = context.user_data.get("reject_report_id")

    if not report_id:
        return

    await finalize_rejection(
        update,
        context,
        report_id,
        "No Note"
    )


# ==========================================
# ADD REJECTION NOTE
# ==========================================

async def add_rejection_note(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        return

    context.user_data["awaiting_rejection_note"] = True

    await query.message.reply_text(
        "📝 Send the rejection reason."
    )


# ==========================================
# REJECTION NOTE INPUT
# ==========================================

async def rejection_note_input(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    if update.effective_chat.type != "private":
        return

    if not context.user_data.get("awaiting_rejection_note"):
        return

    admin = update.effective_user

    if not is_admin(admin.id):
        return

    note = update.message.text.strip()

    if len(note) < 3:
        await update.message.reply_text(
            "Please provide a more detailed note."
        )
        return

    report_id = context.user_data.get("reject_report_id")

    if not report_id:
        return

    context.user_data["rejection_note"] = note
    context.user_data["awaiting_rejection_note"] = False

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Confirm Rejection",
                callback_data="confirm_rejection"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_rejection"
            )
        ]
    ]

    await update.message.reply_text(
        f"Confirm rejection of {report_id}?\n\n"
        f"Reason: {note}",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


# ==========================================
# CONFIRM REJECTION
# ==========================================

async def confirm_rejection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query
    admin = query.from_user

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(admin.id):
        return

    report_id = context.user_data.get("reject_report_id")
    note = context.user_data.get(
        "rejection_note",
        "No Note"
    )

    if not report_id:
        return

    await finalize_rejection(
        update,
        context,
        report_id,
        note
    )


# ==========================================
# FINALIZE REJECTION
# ==========================================

async def finalize_rejection(
    update,
    context,
    report_id,
    note
):

    query = update.callback_query
    admin = query.from_user

    report = fetch_report(report_id)

    if not report or report["status"] != "Pending Approval":
        await query.message.reply_text(
            "⚠️ Report is no longer pending."
        )
        return

    try:

        update_report_status(
            report_id,
            "Rejected"
        )

        save_admin_activity(
            admin.id,
            admin.username,
            "Report Rejected",
            report_id,
            note
        )

        await send_admin_log(
            context,
            report,
            admin,
            "Rejected",
            note
        )

        try:
            await context.bot.send_message(
                chat_id=report["reporter_id"],
                text=(
                    "❌ Your report was rejected.\n\n"
                    f"Report ID: {report_id}\n"
                    f"Review Note: {note}"
                )
            )
        except Exception:
            logger.warning("Could not notify report submitter.")

        context.user_data.pop("reject_report_id", None)
        context.user_data.pop("rejection_note", None)
        context.user_data.pop("awaiting_rejection_note", None)

        await query.message.reply_text(
            f"❌ Report {report_id} rejected."
        )

    except Exception:

        logger.exception("Report rejection failed.")

        await query.message.reply_text(
            "⚠️ Could not reject this report."
        )


# ==========================================
# CANCEL REJECTION
# ==========================================

async def cancel_rejection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    context.user_data.pop("reject_report_id", None)
    context.user_data.pop("rejection_note", None)
    context.user_data.pop("awaiting_rejection_note", None)

    await query.message.reply_text(
        "Rejection cancelled."
    )


# ==========================================
# REGISTER MODERATION HANDLERS
# ==========================================

def register_moderation_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            pending_reports,
            pattern="^report_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_report,
            pattern="^approve_report_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_report,
            pattern="^reject_report_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            quick_reject,
            pattern="^quick_reject$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_rejection_note,
            pattern="^add_rejection_note$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            confirm_rejection,
            pattern="^confirm_rejection$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel_rejection,
            pattern="^cancel_rejection$"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            rejection_note_input
        ),
        group=2
    )
