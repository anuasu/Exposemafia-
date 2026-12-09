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
    CallbackQueryHandler
)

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


def is_admin(user_id):
    return (
        user_id in getattr(config, "SUPER_ADMIN_IDS", [])
        or database.is_moderator(user_id)
    )


async def admin_only(update):
    query = update.callback_query
    user = update.effective_user

    if not user or not is_admin(user.id):
        if query:
            await query.answer(
                "You are not authorized.",
                show_alert=True
            )
        return False

    return True


async def log_action(admin_id, action, details):
    try:
        database.log_admin_activity(
            admin_id=admin_id,
            action=action,
            details=details
        )
    except Exception:
        logger.exception("Appeal activity logging failed")


async def notify_user(context, user_id, message):
    if not user_id:
        return False

    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=message,
            parse_mode=ParseMode.HTML
        )
        return True

    except TelegramError:
        logger.exception(
            "Could not notify appeal user %s",
            user_id
        )
        return False


# =====================================================
# KEYBOARDS
# =====================================================

def appeal_list_keyboard(appeals):
    keyboard = []

    for appeal in appeals:
        appeal_id = appeal.get("appeal_id")

        if appeal_id:
            keyboard.append([
                InlineKeyboardButton(
                    f"📄 {appeal_id}",
                    callback_data=f"view_appeal_{appeal_id}"
                )
            ])

    keyboard.append([
        InlineKeyboardButton(
            "⬅️ Admin Panel",
            callback_data="admin_panel"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


def appeal_detail_keyboard(appeal_id, status):
    keyboard = []

    if status == "Pending":
        keyboard.append([
            InlineKeyboardButton(
                "✅ Approve Appeal",
                callback_data=f"approve_appeal_{appeal_id}"
            ),
            InlineKeyboardButton(
                "❌ Reject Appeal",
                callback_data=f"reject_appeal_{appeal_id}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "📄 View Related Report",
            callback_data=f"view_appeal_report_{appeal_id}"
        )
    ])

    keyboard.append([
        InlineKeyboardButton(
            "⬅️ Pending Appeals",
            callback_data="pending_appeals"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


# =====================================================
# PENDING APPEALS
# =====================================================

async def pending_appeals(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    try:
        appeals = database.get_pending_appeals() or []

    except Exception:
        logger.exception("Unable to fetch pending appeals")

        await query.edit_message_text(
            "Unable to load pending appeals. Please try again."
        )
        return

    if not appeals:
        await query.edit_message_text(
            "✅ No pending appeals found.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Admin Panel",
                        callback_data="admin_panel"
                    )
                ]
            ])
        )
        return

    await query.edit_message_text(
        (
            "<b>📋 Pending Appeals</b>\n\n"
            "Select an appeal to review:"
        ),
        parse_mode=ParseMode.HTML,
        reply_markup=appeal_list_keyboard(appeals)
    )


# =====================================================
# VIEW APPEAL
# =====================================================

async def view_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    appeal_id = query.data.replace(
        "view_appeal_",
        "",
        1
    )

    try:
        appeal = database.get_appeal(appeal_id)

    except Exception:
        logger.exception("Unable to retrieve appeal")

        await query.edit_message_text(
            "Unable to load appeal details."
        )
        return

    if not appeal:
        await query.edit_message_text(
            "❌ Appeal not found."
        )
        return

    report = database.get_report(
        appeal.get("report_id")
    )

    reason = (
        appeal.get("description")
        or appeal.get("reason")
        or "Not provided"
    )

    exposure_link = (
        appeal.get("exposure_link")
        or "Not provided"
    )

    text = (
        "<b>📋 Appeal Details</b>\n\n"

        f"<b>Appeal ID:</b> "
        f"<code>{esc(appeal_id)}</code>\n"

        f"<b>Report ID:</b> "
        f"<code>{esc(appeal.get('report_id'))}</code>\n"

        f"<b>User ID:</b> "
        f"<code>{esc(appeal.get('user_id'))}</code>\n"

        f"<b>Status:</b> {esc(appeal.get('status'))}\n\n"

        "<b>Appeal Reason:</b>\n"
        f"{esc(reason)}\n\n"

        "<b>Exposure Post:</b>\n"
        f"{esc(exposure_link)}"
    )

    if report:
        text += (
            "\n\n<b>Related Report</b>\n"
            f"Username: @{esc(report.get('scammer_username') or 'Unknown')}\n"
            f"Report ID: <code>{esc(report.get('report_id'))}</code>\n"
            f"Report Status: {esc(report.get('status'))}"
        )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=appeal_detail_keyboard(
            appeal_id,
            appeal.get("status")
        )
    )


# =====================================================
# VIEW RELATED REPORT
# =====================================================

async def view_appeal_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    appeal_id = query.data.replace(
        "view_appeal_report_",
        "",
        1
    )

    try:
        appeal = database.get_appeal(appeal_id)

        if not appeal:
            await query.answer(
                "Appeal not found.",
                show_alert=True
            )
            return

        report = database.get_report(
            appeal.get("report_id")
        )

    except Exception:
        logger.exception("Unable to load related report")

        await query.edit_message_text(
            "Unable to load related report."
        )
        return

    if not report:
        await query.answer(
            "Related report not found.",
            show_alert=True
        )
        return

    text = (
        "<b>📄 Related Report</b>\n\n"

        f"<b>Report ID:</b> "
        f"<code>{esc(report.get('report_id'))}</code>\n"

        f"<b>Username:</b> "
        f"@{esc(report.get('scammer_username') or 'Unknown')}\n"

        f"<b>Name:</b> "
        f"{esc(report.get('scammer_name'))}\n"

        f"<b>Amount:</b> "
        f"{esc(report.get('amount'))} "
        f"{esc(report.get('currency'))}\n"

        f"<b>Status:</b> "
        f"{esc(report.get('status'))}\n\n"

        "<b>Description:</b>\n"
        f"{esc(report.get('description'))}\n\n"

        "<b>Proof:</b>\n"
        f"{esc(report.get('proof_link'))}"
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

    rows.append([
        InlineKeyboardButton(
            "⬅️ Back to Appeal",
            callback_data=f"view_appeal_{appeal_id}"
        )
    ])

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup(rows)
    )


# =====================================================
# APPROVE APPEAL
# =====================================================

async def approve_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    appeal_id = query.data.replace(
        "approve_appeal_",
        "",
        1
    )

    try:
        appeal = database.get_appeal(appeal_id)

        if not appeal:
            await query.answer(
                "Appeal not found.",
                show_alert=True
            )
            return

        if appeal.get("status") != "Pending":
            await query.answer(
                "This appeal has already been reviewed.",
                show_alert=True
            )
            return

        success = database.update_appeal_status(
            appeal_id,
            "Approved",
            admin_id=query.from_user.id
        )

        if not success:
            await query.answer(
                "Could not approve this appeal.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user.id,
            "APPROVE_APPEAL",
            f"Approved appeal {appeal_id}"
        )

        report = database.get_report(
            appeal.get("report_id")
        )

        publication_success = False

        if report:
            try:
                result = await channel_handlers.publish_appeal_cleared(
                    context,
                    report
                )

                publication_success = bool(result)

            except Exception:
                logger.exception(
                    "Exposure update failed for appeal %s",
                    appeal_id
                )

        user_id = appeal.get("user_id")

        await notify_user(
            context,
            user_id,
            (
                "✅ <b>Your appeal has been approved.</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "The related report has been marked as appeal cleared."
            )
        )

        if publication_success:
            result_text = (
                "✅ <b>Appeal Approved</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "Exposure post: Updated successfully."
            )
        else:
            result_text = (
                "⚠️ <b>Appeal Approved</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "Exposure post: Update failed or unavailable.\n\n"
                "Please check channel permissions and configuration."
            )

        await query.edit_message_text(
            result_text,
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Pending Appeals",
                        callback_data="pending_appeals"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🏠 Admin Panel",
                        callback_data="admin_panel"
                    )
                ]
            ])
        )

    except Exception:
        logger.exception("Appeal approval failed")

        await query.answer(
            "Unable to approve appeal.",
            show_alert=True
        )


# =====================================================
# REJECT APPEAL
# =====================================================

async def reject_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    appeal_id = query.data.replace(
        "reject_appeal_",
        "",
        1
    )

    try:
        appeal = database.get_appeal(appeal_id)

        if not appeal:
            await query.answer(
                "Appeal not found.",
                show_alert=True
            )
            return

        if appeal.get("status") != "Pending":
            await query.answer(
                "This appeal has already been reviewed.",
                show_alert=True
            )
            return

        success = database.update_appeal_status(
            appeal_id,
            "Rejected",
            admin_id=query.from_user.id
        )

        if not success:
            await query.answer(
                "Could not reject this appeal.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user.id,
            "REJECT_APPEAL",
            f"Rejected appeal {appeal_id}"
        )

        await notify_user(
            context,
            appeal.get("user_id"),
            (
                "❌ <b>Your appeal has been rejected.</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "The original report status remains unchanged."
            )
        )

        await query.edit_message_text(
            (
                "❌ <b>Appeal Rejected</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "Status: Rejected"
            ),
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "⬅️ Pending Appeals",
                        callback_data="pending_appeals"
                    )
                ],
                [
                    InlineKeyboardButton(
                        "🏠 Admin Panel",
                        callback_data="admin_panel"
                    )
                ]
            ])
        )

    except Exception:
        logger.exception("Appeal rejection failed")

        await query.answer(
            "Unable to reject appeal.",
            show_alert=True
        )


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_appeal_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            pending_appeals,
            pattern=r"^pending_appeals$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal_report,
            pattern=r"^view_appeal_report_EA-\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_appeal,
            pattern=r"^approve_appeal_EA-\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_appeal,
            pattern=r"^reject_appeal_EA-\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal,
            pattern=r"^view_appeal_EA-\d+$"
        )
    )
