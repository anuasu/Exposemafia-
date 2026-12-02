import logging
import sqlite3

from telegram import Update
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

def is_admin(user_id):

    return (
        user_id in config.SUPER_ADMIN_IDS
        or database.is_moderator(user_id)
    )


# ==========================================
# FETCH APPEAL
# ==========================================

def fetch_appeal(appeal_id):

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


# ==========================================
# FETCH ORIGINAL REPORT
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


# ==========================================
# FETCH PENDING APPEALS
# ==========================================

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


# ==========================================
# ADMIN LOG
# ==========================================

async def send_appeal_admin_log(
    context,
    appeal,
    report,
    admin,
    status,
    note="No Note"
):

    if not config.ADMIN_LOG_CHANNEL_ID:
        return

    text = (
        "⚖️ <b>EXPOSE MAFIA - APPEAL LOG</b>\n\n"
        f"📄 <b>Appeal ID:</b> {appeal['appeal_id']}\n"
        f"📋 <b>Report ID:</b> {appeal['report_id']}\n"
        f"🆔 <b>Scammer Chat ID:</b> {report['scammer_chat_id']}\n\n"
        f"🛡 <b>Admin:</b> @{admin.username or 'No Username'}\n"
        f"🆔 <b>Admin ID:</b> {admin.id}\n"
        f"📌 <b>Decision:</b> {status}\n"
        f"📝 <b>Note:</b> {note}"
    )

    try:

        await context.bot.send_message(
            chat_id=config.ADMIN_LOG_CHANNEL_ID,
            text=text,
            parse_mode="HTML"
        )

    except Exception:

        logger.exception("Appeal admin log failed.")


# ==========================================
# APPEAL MANAGEMENT
# ==========================================

async def appeal_management(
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

    appeals = get_pending_appeals()

    if not appeals:

        await query.message.reply_text(
            "✅ No pending appeals found."
        )
        return

    await query.message.reply_text(
        f"⚖️ Pending Appeals: {len(appeals)}"
    )

    for appeal in appeals:

        report = fetch_report(appeal["report_id"])

        if not report:
            continue

        text = (
            "⚖️ <b>NEW APPEAL</b>\n\n"
            f"Appeal ID: {appeal['appeal_id']}\n"
            f"Report ID: {appeal['report_id']}\n"
            f"User ID: {appeal['user_id']}\n\n"
            f"Scammer: {report['scammer_name']}\n"
            f"Chat ID: {report['scammer_chat_id']}\n\n"
            f"<b>User Explanation:</b>\n"
            f"{appeal['description']}\n\n"
            f"<b>Exposure Link:</b>\n"
            f"{appeal['exposure_link']}\n\n"
            f"<b>Original Proof:</b>\n"
            f"{report['proof_link']}\n\n"
            f"Status: {appeal['status']}"
        )

        await query.message.reply_text(
            text,
            parse_mode="HTML",
            reply_markup=keyboards.appeal_review_keyboard(
                appeal["appeal_id"]
            )
        )


# ==========================================
# APPROVE APPEAL
# ==========================================

async def approve_appeal(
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

    appeal_id = query.data.replace(
        "approve_appeal_", "", 1
    )

    appeal = fetch_appeal(appeal_id)

    if not appeal or appeal["status"] != "Pending":

        await query.message.reply_text(
            "⚠️ Appeal not found or already reviewed."
        )
        return

    report = fetch_report(appeal["report_id"])

    if not report or report["status"] != "Approved":

        await query.message.reply_text(
            "⚠️ Original report is not available for appeal clearance."
        )
        return

    try:

        # Update appeal status and clear original report.
        database.update_appeal_status(
            appeal_id=appeal_id,
            status="Approved",
            review_note="Appeal approved.",
            reviewed_by=admin.id
        )

        # Refresh report after database update.
        report = fetch_report(appeal["report_id"])

        if not report:
            raise ValueError("Original report not found.")

        # Recalculate YD score after clearing report.
        database.update_yd_score(
            report["scammer_id"]
        )

        # Update existing public exposure post.
        await channel_handlers.publish_appeal_cleared(
            context,
            report
        )

        # Save admin activity.
        database.log_admin_activity(
            admin_id=admin.id,
            admin_username=admin.username,
            action="Appeal Approved",
            target_id=appeal_id,
            details=f"Report {appeal['report_id']} cleared."
        )

        # Admin log channel.
        await send_appeal_admin_log(
            context,
            appeal,
            report,
            admin,
            "Appeal Approved"
        )

        # Notify appellant.
        try:

            await context.bot.send_message(
                chat_id=appeal["user_id"],
                text=(
                    "✅ YOUR APPEAL HAS BEEN APPROVED!\n\n"
                    f"Appeal ID: {appeal_id}\n"
                    f"Report ID: {appeal['report_id']}\n\n"
                    "The existing public post has been updated."
                )
            )

        except Exception:

            logger.warning(
                "Could not notify appeal submitter."
            )

        await query.message.reply_text(
            f"✅ Appeal {appeal_id} approved.\n"
            "Existing exposure post updated."
        )

    except Exception:

        logger.exception("Appeal approval failed.")

        await query.message.reply_text(
            "⚠️ Appeal approval failed. Check bot logs and channel permissions."
        )


# ==========================================
# REJECT APPEAL
# ==========================================

async def reject_appeal(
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

    appeal_id = query.data.replace(
        "reject_appeal_", "", 1
    )

    appeal = fetch_appeal(appeal_id)

    if not appeal or appeal["status"] != "Pending":

        await query.message.reply_text(
            "⚠️ Appeal not found or already reviewed."
        )
        return

    try:

        database.update_appeal_status(
            appeal_id=appeal_id,
            status="Rejected",
            review_note="Appeal rejected.",
            reviewed_by=admin.id
        )

        database.log_admin_activity(
            admin_id=admin.id,
            admin_username=admin.username,
            action="Appeal Rejected",
            target_id=appeal_id,
            details=f"Report {appeal['report_id']} appeal rejected."
        )

        report = fetch_report(appeal["report_id"])

        if report:

            await send_appeal_admin_log(
                context,
                appeal,
                report,
                admin,
                "Appeal Rejected"
            )

        try:

            await context.bot.send_message(
                chat_id=appeal["user_id"],
                text=(
                    "❌ YOUR APPEAL HAS BEEN REJECTED.\n\n"
                    f"Appeal ID: {appeal_id}\n"
                    f"Report ID: {appeal['report_id']}\n\n"
                    "The original exposure post remains unchanged. "
                    "You may submit another appeal."
                )
            )

        except Exception:

            logger.warning(
                "Could not notify appeal submitter."
            )

        await query.message.reply_text(
            f"❌ Appeal {appeal_id} rejected."
        )

    except Exception:

        logger.exception("Appeal rejection failed.")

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
