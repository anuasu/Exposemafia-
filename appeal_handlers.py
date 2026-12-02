import logging
import html
import sqlite3

from telegram import Update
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
# ADMIN CHECK
# ==========================================

def is_admin(user_id):

    return (
        user_id in config.SUPER_ADMIN_IDS
        or database.is_moderator(user_id)
    )


# ==========================================
# DATABASE HELPERS
# ==========================================

def get_appeal(appeal_id):

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

    try:

        row = conn.execute(
            """
            SELECT *
            FROM appeals
            WHERE appeal_id = ?
            """,
            (appeal_id,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()


def get_pending_appeals():

    conn = database.get_connection()
    conn.row_factory = sqlite3.Row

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


# ==========================================
# ADMIN ACTIVITY LOG
# ==========================================

def log_appeal_activity(
    admin,
    action,
    appeal_id,
    details
):

    database.log_admin_activity(
        admin_id=admin.id,
        admin_username=admin.username,
        action=action,
        target_id=appeal_id,
        details=details
    )


# ==========================================
# APPEAL MANAGEMENT
# ==========================================

async def appeal_management(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    await query.answer()

    if query.message.chat.type != "private":
        return

    if not is_admin(query.from_user.id):
        return

    appeals = get_pending_appeals()

    if not appeals:

        await query.message.reply_text(
            "✅ No pending appeals."
        )

        return

    await query.message.reply_text(
        f"📨 <b>PENDING APPEALS: {len(appeals)}</b>",
        parse_mode=ParseMode.HTML
    )

    for appeal in appeals:

        appeal_id = appeal["appeal_id"]

        report = get_report(
            appeal["report_id"]
        )

        if not report:
            continue

        text = (
            "📨 <b>APPEAL REVIEW</b>\n\n"
            f"Appeal ID: <code>{html.escape(str(appeal_id))}</code>\n"
            f"Report ID: <code>{html.escape(str(appeal['report_id']))}</code>\n"
            f"User ID: <code>{html.escape(str(appeal['user_id']))}</code>\n\n"
            f"Reason:\n{html.escape(str(appeal.get('reason') or 'Not provided'))}\n\n"
            f"Scammer Chat ID: "
            f"<code>{html.escape(str(report['scammer_chat_id']))}</code>\n"
            "Status: ⏳ Pending"
        )

        await query.message.reply_text(
            text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboards.appeal_review_keyboard(
                appeal_id
            )
        )


# ==========================================
# UPDATE APPEAL STATUS
# ==========================================

def update_appeal_status(
    appeal_id,
    status,
    reviewed_by,
    review_note
):

    conn = database.get_connection()

    try:

        cursor = conn.execute(
            """
            UPDATE appeals
            SET status = ?,
                reviewed_by = ?,
                review_note = ?,
                updated_at = CURRENT_TIMESTAMP
            WHERE appeal_id = ?
              AND status = 'Pending'
            """,
            (
                status,
                reviewed_by,
                review_note,
                appeal_id
            )
        )

        conn.commit()

        return cursor.rowcount > 0

    finally:
        conn.close()


# ==========================================
# ADMIN LOG CHANNEL
# ==========================================

async def send_appeal_admin_log(
    context,
    appeal,
    admin,
    status
):

    if not config.ADMIN_LOG_CHANNEL_ID:
        return

    text = (
        "📨 <b>EXPOSE MAFIA - APPEAL REVIEW</b>\n\n"
        f"Appeal ID: <code>{html.escape(str(appeal['appeal_id']))}</code>\n"
        f"Report ID: <code>{html.escape(str(appeal['report_id']))}</code>\n"
        f"User ID: <code>{html.escape(str(appeal['user_id']))}</code>\n\n"
        f"Decision: <b>{status}</b>\n"
        f"Admin ID: <code>{admin.id}</code>\n"
        f"Admin: @{html.escape(admin.username or 'No Username')}"
    )

    try:

        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=text,
            parse_mode=ParseMode.HTML
        )

    except Exception:

        logger.exception(
            "Appeal admin log failed."
        )


# ==========================================
# APPROVE APPEAL
# ==========================================

async def approve_appeal(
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

    appeal_id = query.data.replace(
        "approve_appeal_", "", 1
    )

    appeal = get_appeal(appeal_id)

    if not appeal or appeal["status"] != "Pending":

        await query.message.reply_text(
            "⚠️ Appeal not found or already reviewed."
        )

        return

    report = get_report(
        appeal["report_id"]
    )

    if not report:

        await query.message.reply_text(
            "⚠️ Original report not found."
        )

        return

    try:

        # First update appeal status.
        updated = update_appeal_status(
            appeal_id=appeal_id,
            status="Approved",
            reviewed_by=admin.id,
            review_note="Appeal approved."
        )

        if not updated:

            await query.message.reply_text(
                "⚠️ This appeal has already been reviewed."
            )

            return

        # Mark original report as cleared.
        conn = database.get_connection()

        try:

            conn.execute(
                """
                UPDATE reports
                SET status = 'Appeal Cleared',
                    updated_at = CURRENT_TIMESTAMP
                WHERE report_id = ?
                """,
                (appeal["report_id"],)
            )

            conn.execute(
                """
                UPDATE scammers
                SET is_cleared = 1,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (report["scammer_id"],)
            )

            conn.commit()

        finally:
            conn.close()

        # Recalculate score after clearing.
        database.update_yd_score(
            report["scammer_id"]
        )

        # Fetch updated report.
        report = get_report(
            appeal["report_id"]
        )

        # Update original public exposure post.
        await channel_handlers.publish_appeal_cleared(
            context,
            report
        )

        log_appeal_activity(
            admin,
            "Appeal Approved",
            appeal_id,
            "Appeal approved and original exposure post updated."
        )

        await send_appeal_admin_log(
            context,
            appeal,
            admin,
            "Approved"
        )

        try:

            await context.bot.send_message(
                chat_id=appeal["user_id"],
                text=(
                    "✅ <b>Your appeal has been approved.</b>\n\n"
                    f"Appeal ID: <code>{html.escape(str(appeal_id))}</code>\n"
                    "The original exposure post has been updated."
                ),
                parse_mode=ParseMode.HTML
            )

        except Exception:

            logger.warning(
                "Could not notify appeal user."
            )

        await query.message.reply_text(
            f"✅ Appeal {appeal_id} approved."
        )

    except Exception:

        logger.exception(
            "Appeal approval failed."
        )

        await query.message.reply_text(
            "⚠️ Appeal approval could not be completed. "
            "Check bot logs and channel permissions."
        )


# ==========================================
# REJECT APPEAL
# ==========================================

async def reject_appeal(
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

    appeal_id = query.data.replace(
        "reject_appeal_", "", 1
    )

    appeal = get_appeal(appeal_id)

    if not appeal or appeal["status"] != "Pending":

        await query.message.reply_text(
            "⚠️ Appeal not found or already reviewed."
        )

        return

    try:

        updated = update_appeal_status(
            appeal_id=appeal_id,
            status="Rejected",
            reviewed_by=admin.id,
            review_note="Appeal rejected."
        )

        if not updated:

            await query.message.reply_text(
                "⚠️ This appeal has already been reviewed."
            )

            return

        log_appeal_activity(
            admin,
            "Appeal Rejected",
            appeal_id,
            "Appeal rejected."
        )

        await send_appeal_admin_log(
            context,
            appeal,
            admin,
            "Rejected"
        )

        try:

            await context.bot.send_message(
                chat_id=appeal["user_id"],
                text=(
                    "❌ <b>Your appeal has been rejected.</b>\n\n"
                    f"Appeal ID: <code>{html.escape(str(appeal_id))}</code>\n"
                    "The original report remains unchanged."
                ),
                parse_mode=ParseMode.HTML
            )

        except Exception:

            logger.warning(
                "Could not notify appeal user."
            )

        await query.message.reply_text(
            f"❌ Appeal {appeal_id} rejected."
        )

    except Exception:

        logger.exception(
            "Appeal rejection failed."
        )

        await query.message.reply_text(
            "⚠️ Could not reject this appeal."
        )


# ==========================================
# REGISTER APPEAL HANDLERS
# ==========================================

def register_appeal_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            appeal_management,
            pattern="^appeal_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_appeal,
            pattern="^approve_appeal_"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_appeal,
            pattern="^reject_appeal_"
        )
    )

    logger.info("Appeal handlers registered.")
