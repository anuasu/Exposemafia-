import logging
import html
import sqlite3

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
)

import config
import database
import keyboards
import channel_handlers


logger = logging.getLogger(__name__)


# ==========================================
# ADMIN AUTHENTICATION
# ==========================================

def is_super_admin(user_id):
    return user_id in config.SUPER_ADMIN_IDS


def is_admin(user_id):
    return (
        is_super_admin(user_id)
        or database.is_moderator(user_id)
    )


# ==========================================
# DATABASE HELPERS
# ==========================================

def get_report(report_id):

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


# ==========================================
# ADMIN ACTIVITY LOG
# ==========================================

def save_admin_activity(
    admin,
    action,
    report_id,
    details
):

    database.log_admin_activity(
        admin_id=admin.id,
        admin_username=admin.username,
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

    text = (
        "📋 <b>EXPOSE MAFIA - REPORT REVIEW</b>\n\n"
        f"Report ID: <code>{html.escape(str(report['report_id']))}</code>\n"
        f"Scammer Username: @{html.escape(report.get('scammer_username') or 'Not Provided')}\n"
        f"Scammer Chat ID: <code>{html.escape(str(report['scammer_chat_id']))}</code>\n\n"
        f"Decision: <b>{status}</b>\n"
        f"Admin: @{html.escape(admin.username or 'No Username')}\n"
        f"Admin ID: <code>{admin.id}</code>\n"
        f"Note: {html.escape(note)}"
    )

    try:

        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=text,
            parse_mode=ParseMode.HTML
        )

    except Exception:

        logger.exception("Admin log channel message failed.")


# ==========================================
# REPORT MANAGEMENT
# ==========================================

async def report_management(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(query.from_user.id):
        return

    await query.message.reply_text(
        "📋 <b>REPORT MANAGEMENT</b>\n\n"
        "Select the report category:",
        parse_mode=ParseMode.HTML,
        reply_markup=keyboards.report_management_keyboard()
    )


# ==========================================
# PENDING REPORTS
# ==========================================

async def pending_reports(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(query.from_user.id):
        return

    reports = get_pending_reports()

    if not reports:

        await query.message.reply_text(
            "✅ No pending reports found."
        )

        return

    await query.message.reply_text(
        f"⏳ <b>PENDING REPORTS: {len(reports)}</b>",
        parse_mode=ParseMode.HTML
    )

    for report in reports:

        report_id = report["report_id"]

        text = (
            "📋 <b>REPORT REVIEW</b>\n\n"
            f"Report ID: <code>{html.escape(str(report_id))}</code>\n"
            f"Username: @{html.escape(report.get('scammer_username') or 'Not Provided')}\n"
            f"Display Name: {html.escape(report.get('scammer_name') or 'Unknown')}\n"
            f"Chat ID: <code>{html.escape(str(report['scammer_chat_id']))}</code>\n"
            f"Amount: {html.escape(str(report['amount']))} "
            f"{html.escape(str(report['currency']))}\n\n"
            f"Description:\n{html.escape(report['description'])}\n\n"
            f"Proof:\n{html.escape(report['proof_link'])}\n\n"
            "Status: ⏳ Pending Approval"
        )

        await query.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.report_review_keyboard(
                report_id
            )
        )


# ==========================================
# APPROVED REPORTS
# ==========================================

async def approved_reports(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_admin(query.from_user.id):
        return

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute(
            """
            SELECT report_id, scammer_username,
                   scammer_chat_id, created_at
            FROM reports
            WHERE status = 'Approved'
            ORDER BY id DESC
            LIMIT 30
            """
        ).fetchall()

        reports = [dict(row) for row in rows]

    finally:
        conn.close()

    if not reports:

        await query.message.reply_text(
            "No approved reports found."
        )

        return

    for report in reports:

        await query.message.reply_text(
            "✅ <b>APPROVED REPORT</b>\n\n"
            f"Report ID: <code>{html.escape(str(report['report_id']))}</code>\n"
            f"Username: @{html.escape(report.get('scammer_username') or 'Not Provided')}\n"
            f"Chat ID: <code>{html.escape(str(report['scammer_chat_id']))}</code>\n"
            f"Date: {html.escape(str(report['created_at']))}",
            parse_mode=ParseMode.HTML
        )


# ==========================================
# REJECTED REPORTS
# ==========================================

async def rejected_reports(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if not is_admin(query.from_user.id):
        return

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:

        rows = conn.execute(
            """
            SELECT report_id, scammer_username,
                   scammer_chat_id, created_at
            FROM reports
            WHERE status = 'Rejected'
            ORDER BY id DESC
            LIMIT 30
            """
        ).fetchall()

        reports = [dict(row) for row in rows]

    finally:
        conn.close()

    if not reports:

        await query.message.reply_text(
            "No rejected reports found."
        )

        return

    for report in reports:

        await query.message.reply_text(
            "❌ <b>REJECTED REPORT</b>\n\n"
            f"Report ID: <code>{html.escape(str(report['report_id']))}</code>\n"
            f"Username: @{html.escape(report.get('scammer_username') or 'Not Provided')}\n"
            f"Chat ID: <code>{html.escape(str(report['scammer_chat_id']))}</code>\n"
            f"Date: {html.escape(str(report['created_at']))}",
            parse_mode=ParseMode.HTML
        )


# ==========================================
# APPROVE REPORT
# ==========================================

async def approve_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    admin = query.from_user

    if not is_admin(admin.id):
        return

    report_id = query.data.replace(
        "approve_report_", "", 1
    )

    report = get_report(report_id)

    if not report or report["status"] != "Pending Approval":

        await query.message.reply_text(
            "⚠️ Report not found or already reviewed."
        )

        return

    try:

        # Change status before calculating the score.
        conn = database.get_connection()

        try:

            conn.execute(
                """
                UPDATE reports
                SET status = 'Approved',
                    updated_at = CURRENT_TIMESTAMP
                WHERE report_id = ?
                  AND status = 'Pending Approval'
                """,
                (report_id,)
            )

            conn.commit()

            updated = conn.execute(
                """
                SELECT status
                FROM reports
                WHERE report_id = ?
                """,
                (report_id,)
            ).fetchone()

            if not updated or updated[0] != "Approved":
                raise ValueError("Report approval was not saved.")

        finally:
            conn.close()

        # Recalculate score after approval.
        database.update_yd_score(
            report["scammer_id"]
        )

        # Fetch updated report.
        report = get_report(report_id)

        # Publish approved report.
        await channel_handlers.publish_exposure(
            context,
            report
        )

        save_admin_activity(
            admin,
            "Report Approved",
            report_id,
            "Report approved and sent for publication."
        )

        await send_admin_log(
            context,
            report,
            admin,
            "Approved"
        )

        # Notify report submitter.
        try:

            await context.bot.send_message(
                chat_id=report["reporter_id"],
                text=(
                    "✅ Your report has been approved.\n\n"
                    f"Report ID: {report_id}"
                )
            )

        except Exception:

            logger.warning(
                "Could not notify report submitter."
            )

        await query.message.reply_text(
            f"✅ Report {report_id} approved."
        )

    except Exception:

        logger.exception("Report approval failed.")

        await query.message.reply_text(
            "⚠️ Approval could not be completed. "
            "Check bot logs and channel permissions."
        )


# ==========================================
# REJECT REPORT
# ==========================================

async def reject_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    admin = query.from_user

    if not is_admin(admin.id):
        return

    report_id = query.data.replace(
        "reject_report_", "", 1
    )

    report = get_report(report_id)

    if not report or report["status"] != "Pending Approval":

        await query.message.reply_text(
            "⚠️ Report not found or already reviewed."
        )

        return

    try:

        conn = database.get_connection()

        try:

            conn.execute(
                """
                UPDATE reports
                SET status = 'Rejected',
                    updated_at = CURRENT_TIMESTAMP
                WHERE report_id = ?
                  AND status = 'Pending Approval'
                """,
                (report_id,)
            )

            conn.commit()

        finally:
            conn.close()

        save_admin_activity(
            admin,
            "Report Rejected",
            report_id,
            "Report rejected. No Note."
        )

        await send_admin_log(
            context,
            report,
            admin,
            "Rejected",
            "No Note"
        )

        try:

            await context.bot.send_message(
                chat_id=report["reporter_id"],
                text=(
                    "❌ Your report has been rejected.\n\n"
                    f"Report ID: {report_id}\n"
                    "You may contact the administration for clarification."
                )
            )

        except Exception:

            logger.warning(
                "Could not notify report submitter."
            )

        await query.message.reply_text(
            f"❌ Report {report_id} rejected."
        )

    except Exception:

        logger.exception("Report rejection failed.")

        await query.message.reply_text(
            "⚠️ Could not reject this report."
        )


# ==========================================
# REGISTER MODERATION HANDLERS
# ==========================================

def register_moderation_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            report_management,
            pattern="^report_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            pending_reports,
            pattern="^pending_reports$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approved_reports,
            pattern="^approved_reports$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            rejected_reports,
            pattern="^rejected_reports$"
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

    logger.info("Moderation handlers registered.")
