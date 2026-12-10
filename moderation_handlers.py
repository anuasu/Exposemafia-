import logging
import html

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
)

import config
import database
import keyboards
import channel_handlers


logger = logging.getLogger(__name__)


# =====================================================
# HELPERS
# =====================================================

def esc(value):
    return html.escape(
        str(value if value is not None else "N/A")
    )


def is_super_admin(user_id):
    try:
        return int(user_id) in {
            int(admin_id)
            for admin_id in config.SUPER_ADMIN_IDS
        }
    except (TypeError, ValueError):
        return False


def is_moderator(user_id):
    try:
        return database.is_moderator(int(user_id))
    except Exception:
        logger.exception("Moderator permission check failed")
        return False


def is_admin(user_id):
    return (
        is_super_admin(user_id)
        or is_moderator(user_id)
    )


async def authorize_callback(query):
    """
    Checks private chat and admin permissions.

    Authorized callbacks are NOT answered here.
    The individual handler answers them exactly once.
    """

    if not query.message:
        await query.answer(
            "Invalid request.",
            show_alert=True
        )
        return False

    if query.message.chat.type != "private":
        await query.answer(
            "Please use the bot in private chat.",
            show_alert=True
        )
        return False

    if not is_admin(query.from_user.id):
        await query.answer(
            "You are not authorized.",
            show_alert=True
        )
        return False

    return True


async def edit_message(query, text, markup=None):
    """
    Supports normal text messages and photo-caption panels.
    """

    try:
        await query.edit_message_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )
        return

    except TelegramError:
        pass

    try:
        await query.edit_message_caption(
            caption=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML
        )
        return

    except TelegramError:
        pass

    try:
        await query.message.reply_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError:
        logger.exception(
            "Unable to display moderation message"
        )


def back_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⬅️ Report Management",
                callback_data="report_management"
            )
        ],
        [
            InlineKeyboardButton(
                "🏠 Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])


async def log_action(user, action, report_id, details=""):
    """
    Compatible with the existing database logging interface.

    Reviewer name, username, ID and target Report ID are included
    in details so the activity remains identifiable.
    """

    try:
        admin_id = int(user.id)

        reviewer_name = (
            getattr(user, "full_name", None)
            or getattr(user, "first_name", None)
            or "Unknown"
        )

        username = (
            f"@{user.username}"
            if getattr(user, "username", None)
            else "No username"
        )

        log_details = (
            f"Report ID: {report_id}\n"
            f"Reviewer: {reviewer_name}\n"
            f"Username: {username}\n"
            f"Reviewer ID: {admin_id}\n"
            f"Details: {details or 'N/A'}"
        )

        database.log_admin_activity(
            admin_id=admin_id,
            action=action,
            details=log_details
        )

    except Exception:
        logger.exception(
            "Admin activity logging failed"
        )


async def notify_reporter(context, report, message):

    if not report:
        return

    reporter_id = report.get("reporter_id")

    if not reporter_id:
        return

    try:
        await context.bot.send_message(
            chat_id=int(reporter_id),
            text=message,
            parse_mode=ParseMode.HTML
        )

    except TelegramError:
        logger.exception(
            "Could not notify reporter for %s",
            report.get("report_id")
        )


async def show_duplicate_decision(query, report_id, status):
    """
    Displays the exact duplicate-decision alert.
    """

    if status == "Approved":
        message = "This report has already been approved."

    elif status == "Rejected":
        message = "This report has already been rejected."

    else:
        message = "This report has already been reviewed."

    await query.answer(
        message,
        show_alert=True
    )


# =====================================================
# REPORT MANAGEMENT MENU
# =====================================================

async def report_management(update, context):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    await query.answer()

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⏳ Pending Reports",
                callback_data="pending_reports"
            )
        ],
        [
            InlineKeyboardButton(
                "✅ Approved Reports",
                callback_data="approved_reports"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Rejected Reports",
                callback_data="rejected_reports"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Admin Panel",
                callback_data="admin_panel"
            )
        ]
    ])

    await edit_message(
        query,
        "<b>📋 Report Management</b>\n\n"
        "Select report category:",
        markup
    )


# =====================================================
# REPORT LIST
# =====================================================

async def show_reports(update, context, status):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    await query.answer()

    try:
        reports = database.get_reports_by_status(status) or []

    except Exception:
        logger.exception(
            "Unable to fetch reports"
        )

        await edit_message(
            query,
            "❌ Unable to load reports.",
            back_keyboard()
        )
        return

    if not reports:
        await edit_message(
            query,
            f"No <b>{esc(status)}</b> reports found.",
            back_keyboard()
        )
        return

    rows = []

    for report in reports[:30]:

        report_id = report.get("report_id")

        if not report_id:
            continue

        rows.append([
            InlineKeyboardButton(
                f"📄 {report_id}",
                callback_data=f"view_report_{report_id}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "⬅️ Report Management",
            callback_data="report_management"
        )
    ])

    await edit_message(
        query,
        f"<b>{esc(status)} Reports</b>\n\n"
        f"Total shown: <b>{len(rows) - 1}</b>",
        InlineKeyboardMarkup(rows)
    )


async def pending_reports(update, context):
    await show_reports(
        update,
        context,
        "Pending Approval"
    )


async def approved_reports(update, context):
    await show_reports(
        update,
        context,
        "Approved"
    )


async def rejected_reports(update, context):
    await show_reports(
        update,
        context,
        "Rejected"
    )


# =====================================================
# VIEW REPORT DETAILS
# =====================================================

async def view_report(update, context):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    await query.answer()

    report_id = query.data.replace(
        "view_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

    except Exception:
        logger.exception(
            "Unable to fetch report %s",
            report_id
        )

        await edit_message(
            query,
            "❌ Unable to load report details.",
            back_keyboard()
        )
        return

    if not report:
        await edit_message(
            query,
            "❌ Report not found.",
            back_keyboard()
        )
        return

    scammer_chat_id = report.get("scammer_chat_id")
    username = report.get("scammer_username")

    username_text = (
        f"@{esc(str(username).lstrip('@'))}"
        if username
        else "Not provided"
    )

    chat_id_text = (
        f'<code>{esc(scammer_chat_id)}</code>'
        if scammer_chat_id
        else "Not provided"
    )

    text = (
        "<b>📄 Report Details</b>\n\n"
        f"<b>Report ID:</b> "
        f"<code>{esc(report.get('report_id'))}</code>\n"
        f"<b>Status:</b> {esc(report.get('status'))}\n\n"

        f"<b>Reporter ID:</b> "
        f"<code>{esc(report.get('reporter_id'))}</code>\n"

        f"<b>Reported Username:</b> {username_text}\n"
        f"<b>Reported Chat ID:</b> {chat_id_text}\n"
        f"<b>Display Name:</b> {esc(report.get('scammer_name'))}\n\n"

        f"<b>Amount:</b> {esc(report.get('amount'))} "
        f"{esc(report.get('currency'))}\n"

        f"<b>Description:</b>\n"
        f"{esc(report.get('description'))}\n\n"

        f"<b>Proof:</b> {esc(report.get('proof_link'))}\n"
        f"<b>Created:</b> {esc(report.get('created_at'))}"
    )

    rows = []

    if report.get("proof_link"):
        rows.append([
            keyboards.button(
                "📎 VIEW PROOF",
                url=report["proof_link"],
                style="primary"
            )
        ])

    if scammer_chat_id:
        rows.append([
            keyboards.button(
                "🔎 VIEW SCAMMER ACCOUNT",
                url=f"tg://openmessage?user_id={scammer_chat_id}",
                style="primary"
            )
        ])

    if report.get("status") == "Pending Approval":

        rows.append([
            keyboards.button(
                "✅ APPROVE REPORT",
                callback=f"approve_report_{report_id}",
                style="success"
            ),
            keyboards.button(
                "❌ REJECT REPORT",
                callback=f"reject_report_{report_id}",
                style="danger"
            )
        ])

    rows.append([
        keyboards.button(
            "👤 VIEW REPORTER",
            callback=f"view_reporter_{report_id}",
            style="success"
        )
    ])

    rows.append([
        keyboards.button(
            "⬅️ REPORT MANAGEMENT",
            callback="report_management",
            style="primary"
        )
    ])

    await edit_message(
        query,
        text,
        InlineKeyboardMarkup(rows)
    )


# =====================================================
# VIEW REPORTER
# =====================================================

async def view_reporter(update, context):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    await query.answer()

    report_id = query.data.replace(
        "view_reporter_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

    except Exception:
        logger.exception(
            "Unable to fetch reporter report"
        )

        await edit_message(
            query,
            "❌ Unable to load reporter details.",
            back_keyboard()
        )
        return

    if not report:
        await edit_message(
            query,
            "❌ Report not found.",
            back_keyboard()
        )
        return

    reporter_id = report.get("reporter_id")

    try:
        user = database.get_user(reporter_id)

    except Exception:
        logger.exception(
            "Unable to fetch user %s",
            reporter_id
        )
        user = None

    if user:
        username = user.get("username") or "N/A"
        first_name = user.get("first_name") or "N/A"
    else:
        username = "N/A"
        first_name = "N/A"

    username_text = (
        f"@{esc(str(username).lstrip('@'))}"
        if username != "N/A"
        else "N/A"
    )

    text = (
        "<b>👤 Reporter Details</b>\n\n"
        f"<b>User ID:</b> <code>{esc(reporter_id)}</code>\n"
        f"<b>Username:</b> {username_text}\n"
        f"<b>First Name:</b> {esc(first_name)}\n"
        f"<b>Report ID:</b> <code>{esc(report_id)}</code>"
    )

    await edit_message(
        query,
        text,
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⬅️ Back to Report",
                    callback_data=f"view_report_{report_id}"
                )
            ]
        ])
    )


# =====================================================
# APPROVE REPORT
# =====================================================

async def approve_report(update, context):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    report_id = query.data.replace(
        "approve_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

    except Exception:
        logger.exception(
            "Unable to fetch report before approval"
        )

        await query.answer(
            "Unable to load report.",
            show_alert=True
        )

        await edit_message(
            query,
            "❌ Unable to load report.",
            back_keyboard()
        )
        return

    if not report:
        await query.answer(
            "Report not found.",
            show_alert=True
        )
        return

    current_status = report.get("status")

    if current_status != "Pending Approval":

        await show_duplicate_decision(
            query,
            report_id,
            current_status
        )
        return

    # Atomic database update:
    # Only one reviewer can change Pending Approval status.
    try:
        updated = database.update_report_status(
            report_id,
            "Approved"
        )

        if not updated:

            latest_report = database.get_report(report_id) or {}
            latest_status = latest_report.get("status")

            await show_duplicate_decision(
                query,
                report_id,
                latest_status
            )
            return

        await query.answer("Report approved successfully.")

        await log_action(
            query.from_user,
            "APPROVE_REPORT",
            report_id
        )

        report = database.get_report(report_id)

        if not report:
            await edit_message(
                query,
                (
                    "✅ Report approved, but report details "
                    "could not be reloaded."
                ),
                back_keyboard()
            )
            return

        # Publish approved report.
        try:
            published = await channel_handlers.publish_exposure(
                context,
                report
            )

            if not published:
                logger.error(
                    "Exposure publication returned False: %s",
                    report_id
                )

                await context.bot.send_message(
                    chat_id=query.from_user.id,
                    text=(
                        f"⚠️ Report <code>{esc(report_id)}</code> "
                        "was approved, but channel publication failed.\n\n"
                        "Please check bot permissions and channel configuration."
                    ),
                    parse_mode=ParseMode.HTML
                )

        except Exception:
            logger.exception(
                "Report approved but publication failed: %s",
                report_id
            )

            try:
                await context.bot.send_message(
                    chat_id=query.from_user.id,
                    text=(
                        f"⚠️ Report <code>{esc(report_id)}</code> "
                        "was approved, but channel publication failed.\n\n"
                        "Please check bot permissions and channel configuration."
                    ),
                    parse_mode=ParseMode.HTML
                )

            except TelegramError:
                logger.exception(
                    "Unable to notify admin about publication failure"
                )

        await notify_reporter(
            context,
            report,
            (
                "✅ <b>Your report has been approved.</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "The report has passed admin review. "
                "Approval does not independently establish wrongdoing."
            )
        )

        await edit_message(
            query,
            (
                "✅ <b>Report Approved</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "Status: <b>Approved</b>"
            ),
            back_keyboard()
        )

    except Exception:
        logger.exception(
            "Report approval failed: %s",
            report_id
        )

        await edit_message(
            query,
            (
                "❌ <b>Unable to complete report approval.</b>\n\n"
                "Please check the database logs."
            ),
            back_keyboard()
        )


# =====================================================
# REJECT REPORT
# =====================================================

async def reject_report(update, context):

    query = update.callback_query

    if not await authorize_callback(query):
        return

    report_id = query.data.replace(
        "reject_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

    except Exception:
        logger.exception(
            "Unable to fetch report before rejection"
        )

        await query.answer(
            "Unable to load report.",
            show_alert=True
        )

        await edit_message(
            query,
            "❌ Unable to load report.",
            back_keyboard()
        )
        return

    if not report:
        await query.answer(
            "Report not found.",
            show_alert=True
        )
        return

    current_status = report.get("status")

    if current_status != "Pending Approval":

        await show_duplicate_decision(
            query,
            report_id,
            current_status
        )
        return

    try:
        updated = database.update_report_status(
            report_id,
            "Rejected"
        )

        if not updated:

            latest_report = database.get_report(report_id) or {}
            latest_status = latest_report.get("status")

            await show_duplicate_decision(
                query,
                report_id,
                latest_status
            )
            return

        await query.answer("Report rejected successfully.")

        await log_action(
            query.from_user,
            "REJECT_REPORT",
            report_id
        )

        report = database.get_report(report_id)

        await notify_reporter(
            context,
            report,
            (
                "❌ <b>Your report was rejected.</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "The report did not pass the current review process."
            )
        )

        await edit_message(
            query,
            (
                "❌ <b>Report Rejected</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "Status: <b>Rejected</b>"
            ),
            back_keyboard()
        )

    except Exception:
        logger.exception(
            "Report rejection failed: %s",
            report_id
        )

        await edit_message(
            query,
            (
                "❌ <b>Unable to complete report rejection.</b>\n\n"
                "Please check the database logs."
            ),
            back_keyboard()
        )


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_moderation_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            report_management,
            pattern=r"^report_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            pending_reports,
            pattern=r"^pending_reports$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approved_reports,
            pattern=r"^approved_reports$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            rejected_reports,
            pattern=r"^rejected_reports$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_report,
            pattern=r"^approve_report_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_report,
            pattern=r"^reject_report_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_reporter,
            pattern=r"^view_reporter_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_report,
            pattern=r"^view_report_.+$"
        )
    )

    logger.info(
        "Moderation handlers registered successfully."
    )
