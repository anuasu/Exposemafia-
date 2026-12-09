import logging
import html

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import ContextTypes, CallbackQueryHandler

import config
import database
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
    return user_id in getattr(config, "SUPER_ADMIN_IDS", [])


def is_moderator(user_id):
    try:
        return database.is_moderator(user_id)
    except Exception:
        logger.exception("Moderator permission check failed")
        return False


def is_admin(user_id):
    return is_super_admin(user_id) or is_moderator(user_id)


async def edit_message(query, text, markup=None):
    try:
        await query.edit_message_text(
            text=text,
            reply_markup=markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError:
        logger.exception("Unable to edit moderation message")

        try:
            await query.message.reply_text(
                text=text,
                reply_markup=markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
        except TelegramError:
            logger.exception("Unable to send moderation message")


async def check_admin(query):
    if not is_admin(query.from_user.id):
        await query.answer(
            "You are not authorized.",
            show_alert=True
        )
        return False

    return True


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


async def log_action(user_id, action, details=""):
    try:
        database.log_admin_activity(
            admin_id=user_id,
            action=action,
            details=details
        )
    except Exception:
        logger.exception("Admin activity logging failed")


async def notify_reporter(context, report, message):
    if not report:
        return False

    reporter_id = report.get("reporter_id")

    if not reporter_id:
        return False

    try:
        await context.bot.send_message(
            chat_id=reporter_id,
            text=message,
            parse_mode=ParseMode.HTML
        )
        return True

    except TelegramError:
        logger.exception(
            "Could not notify reporter for %s",
            report.get("report_id")
        )
        return False


# =====================================================
# REPORT MANAGEMENT MENU
# =====================================================

async def report_management(update, context):
    query = update.callback_query
    await query.answer()

    if not await check_admin(query):
        return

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
        "Select a report category:",
        markup
    )


# =====================================================
# REPORT LIST
# =====================================================

async def show_reports(update, context, status):
    query = update.callback_query
    await query.answer()

    if not await check_admin(query):
        return

    try:
        reports = database.get_reports_by_status(status) or []

    except Exception:
        logger.exception("Unable to fetch reports")

        await edit_message(
            query,
            "Unable to load reports. Please try again.",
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
        (
            f"<b>{esc(status)} Reports</b>\n\n"
            f"Total shown: <b>{len(rows) - 1}</b>"
        ),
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
    await query.answer()

    if not await check_admin(query):
        return

    report_id = query.data.replace(
        "view_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)
    except Exception:
        logger.exception("Unable to retrieve report")

        await edit_message(
            query,
            "Unable to load report details.",
            back_keyboard()
        )
        return

    if not report:
        await edit_message(
            query,
            "Report not found.",
            back_keyboard()
        )
        return

    username = report.get("scammer_username")

    if username:
        username_text = f"@{esc(username)}"
    else:
        username_text = "N/A"

    text = (
        "<b>📄 Report Details</b>\n\n"
        f"<b>Report ID:</b> "
        f"<code>{esc(report.get('report_id'))}</code>\n"
        f"<b>Status:</b> {esc(report.get('status'))}\n\n"

        f"<b>Reporter ID:</b> "
        f"<code>{esc(report.get('reporter_id'))}</code>\n"

        f"<b>Reported Username:</b> {username_text}\n"

        f"<b>Reported Chat ID:</b> "
        f"<code>{esc(report.get('scammer_chat_id'))}</code>\n"

        f"<b>Display Name:</b> "
        f"{esc(report.get('scammer_name'))}\n\n"

        f"<b>Amount:</b> "
        f"{esc(report.get('amount'))} "
        f"{esc(report.get('currency'))}\n\n"

        f"<b>Description:</b>\n"
        f"{esc(report.get('description'))}\n\n"

        f"<b>Proof:</b> "
        f"{esc(report.get('proof_link'))}\n"

        f"<b>Created:</b> "
        f"{esc(report.get('created_at'))}\n\n"

        "<i>Review the submitted information before making a decision.</i>"
    )

    rows = []

    proof_link = report.get("proof_link")

    if proof_link and str(proof_link).startswith(
        ("https://", "http://")
    ):
        rows.append([
            InlineKeyboardButton(
                "🔎 View Proof",
                url=proof_link
            )
        ])

    if report.get("status") == "Pending Approval":
        rows.append([
            InlineKeyboardButton(
                "✅ Approve",
                callback_data=f"approve_report_{report_id}"
            ),
            InlineKeyboardButton(
                "❌ Reject",
                callback_data=f"reject_report_{report_id}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "👤 View Reporter",
            callback_data=f"view_reporter_{report_id}"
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
        text,
        InlineKeyboardMarkup(rows)
    )


# =====================================================
# VIEW REPORTER
# =====================================================

async def view_reporter(update, context):
    query = update.callback_query
    await query.answer()

    if not await check_admin(query):
        return

    report_id = query.data.replace(
        "view_reporter_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

        if not report:
            await edit_message(
                query,
                "Report not found.",
                back_keyboard()
            )
            return

        reporter_id = report.get("reporter_id")
        user = database.get_user(reporter_id)

    except Exception:
        logger.exception("Unable to retrieve reporter details")

        await edit_message(
            query,
            "Unable to load reporter details.",
            back_keyboard()
        )
        return

    if user:
        username = user.get("username") or "N/A"
        first_name = user.get("first_name") or "N/A"
    else:
        username = "N/A"
        first_name = "N/A"

    text = (
        "<b>👤 Reporter Details</b>\n\n"
        f"<b>User ID:</b> "
        f"<code>{esc(reporter_id)}</code>\n"

        f"<b>Username:</b> @{esc(username)}\n"

        f"<b>First Name:</b> "
        f"{esc(first_name)}\n"

        f"<b>Report ID:</b> "
        f"<code>{esc(report_id)}</code>"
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
    await query.answer()

    if not await check_admin(query):
        return

    report_id = query.data.replace(
        "approve_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

        if not report:
            await query.answer(
                "Report not found.",
                show_alert=True
            )
            return

        if report.get("status") != "Pending Approval":
            await query.answer(
                "This report has already been reviewed.",
                show_alert=True
            )
            return

        updated = database.update_report_status(
            report_id,
            "Approved"
        )

        if not updated:
            await query.answer(
                "Unable to update report status.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user.id,
            "APPROVE_REPORT",
            report_id
        )

        report = database.get_report(report_id)

        # Publish approved report
        published = False

        try:
            result = await channel_handlers.publish_exposure(
                context,
                report
            )

            published = bool(result)

        except Exception:
            logger.exception(
                "Publication failed for report %s",
                report_id
            )

        # Notify reporter
        await notify_reporter(
            context,
            report,
            (
                "✅ <b>Your report has been approved.</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "The report has passed the admin review process.\n\n"
                "<i>Approval indicates a moderation decision and "
                "does not independently establish wrongdoing.</i>"
            )
        )

        if published:
            message = (
                "✅ <b>Report Approved</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "Status: Approved\n"
                "Publication: Successful"
            )
        else:
            message = (
                "⚠️ <b>Report Approved</b>\n\n"
                f"Report ID: <code>{esc(report_id)}</code>\n"
                "Status: Approved\n"
                "Publication: Failed\n\n"
                "Please check the bot's channel permissions "
                "and configuration."
            )

        await edit_message(
            query,
            message,
            back_keyboard()
        )

    except Exception:
        logger.exception("Report approval failed")

        await query.answer(
            "Unable to approve report.",
            show_alert=True
        )


# =====================================================
# REJECT REPORT
# =====================================================

async def reject_report(update, context):
    query = update.callback_query
    await query.answer()

    if not await check_admin(query):
        return

    report_id = query.data.replace(
        "reject_report_",
        "",
        1
    )

    try:
        report = database.get_report(report_id)

        if not report:
            await query.answer(
                "Report not found.",
                show_alert=True
            )
            return

        if report.get("status") != "Pending Approval":
            await query.answer(
                "This report has already been reviewed.",
                show_alert=True
            )
            return

        updated = database.update_report_status(
            report_id,
            "Rejected"
        )

        if not updated:
            await query.answer(
                "Unable to update report status.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user.id,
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
                "Status: Rejected"
            ),
            back_keyboard()
        )

    except Exception:
        logger.exception("Report rejection failed")

        await query.answer(
            "Unable to reject report.",
            show_alert=True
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
