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
    return html.escape(str(value if value is not None else "N/A"))


def is_admin(user_id):
    try:
        return (
            user_id in config.SUPER_ADMIN_IDS
            or database.is_moderator(user_id)
        )
    except Exception:
        logger.exception("Admin permission check failed")
        return False


async def admin_only(update):
    user = update.effective_user

    if not user or not is_admin(user.id):
        if update.callback_query:
            await update.callback_query.answer(
                "You are not authorized.",
                show_alert=True
            )
        return False

    return True


async def log_action(user, action, appeal_id):
    try:
        database.add_admin_activity(
            admin_id=user.id,
            admin_username=user.username or "",
            action=action,
            target_id=appeal_id,
            details=f"{action} appeal {appeal_id}"
        )
    except Exception:
        logger.exception("Appeal activity logging failed")


async def notify_user(context, user_id, message):
    if not user_id:
        return

    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=message,
            parse_mode=ParseMode.HTML
        )
    except TelegramError:
        logger.warning("Could not notify appeal user %s", user_id)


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


def appeal_detail_keyboard(appeal_id, status="Pending"):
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
            "⚠️ Unable to load pending appeals.",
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

    if not appeals:
        await query.edit_message_text(
            "✅ <b>No Pending Appeals</b>\n\n"
            "There are currently no appeals waiting for review.",
            parse_mode=ParseMode.HTML,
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
            "<b>⚖️ Pending Appeals</b>\n\n"
            f"Total pending: <b>{len(appeals)}</b>\n\n"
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

    appeal_id = query.data.replace("view_appeal_", "", 1)

    try:
        appeal = database.get_appeal(appeal_id)
    except Exception:
        logger.exception("Unable to fetch appeal %s", appeal_id)
        appeal = None

    if not appeal:
        await query.edit_message_text(
            "⚠️ Appeal not found."
        )
        return

    report = database.get_report(appeal.get("report_id"))

    text = (
        "<b>⚖️ Appeal Details</b>\n\n"
        f"<b>Appeal ID:</b> <code>{esc(appeal_id)}</code>\n"
        f"<b>Report ID:</b> <code>{esc(appeal.get('report_id'))}</code>\n"
        f"<b>User ID:</b> <code>{esc(appeal.get('user_id'))}</code>\n"
        f"<b>Status:</b> {esc(appeal.get('status'))}\n\n"
        f"<b>Appeal Reason:</b>\n{esc(appeal.get('description'))}\n\n"
        f"<b>Exposure Link:</b>\n{esc(appeal.get('exposure_link'))}\n\n"
        f"<b>Submitted:</b> {esc(appeal.get('created_at'))}"
    )

    if report:
        text += (
            "\n\n<b>Related Report</b>\n"
            f"<b>Username:</b> @{esc(report.get('scammer_username'))}\n"
            f"<b>Report Status:</b> {esc(report.get('status'))}"
        )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=appeal_detail_keyboard(
            appeal_id,
            appeal.get("status", "Pending")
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
        "view_appeal_report_", "", 1
    )

    appeal = database.get_appeal(appeal_id)

    if not appeal:
        await query.answer(
            "Appeal not found.",
            show_alert=True
        )
        return

    report = database.get_report(appeal.get("report_id"))

    if not report:
        await query.answer(
            "Related report not found.",
            show_alert=True
        )
        return

    text = (
        "<b>📄 Related Report</b>\n\n"
        f"<b>Report ID:</b> <code>{esc(report.get('report_id'))}</code>\n"
        f"<b>Username:</b> @{esc(report.get('scammer_username'))}\n"
        f"<b>Display Name:</b> {esc(report.get('scammer_name'))}\n"
        f"<b>Amount:</b> {esc(report.get('amount'))} "
        f"{esc(report.get('currency'))}\n"
        f"<b>Status:</b> {esc(report.get('status'))}\n\n"
        f"<b>Description:</b>\n{esc(report.get('description'))}\n\n"
        f"<b>Proof:</b>\n{esc(report.get('proof_link'))}\n\n"
        "<i>Review the submitted evidence before deciding.</i>"
    )

    await query.edit_message_text(
        text,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⬅️ Back to Appeal",
                    callback_data=f"view_appeal_{appeal_id}"
                )
            ]
        ])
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
        "approve_appeal_", "", 1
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
                "Unable to approve this appeal. Check the related report status.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user,
            "APPROVE_APPEAL",
            appeal_id
        )

        report = database.get_report(
            appeal.get("report_id")
        )

        channel_updated = False

        if report:
            try:
                channel_updated = await channel_handlers.publish_appeal_cleared(
                    context,
                    report
                )
            except Exception:
                logger.exception(
                    "Exposure update failed for appeal %s",
                    appeal_id
                )

        await notify_user(
            context,
            appeal.get("user_id"),
            (
                "✅ <b>Your appeal has been approved.</b>\n\n"
                f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
                "The related report has been marked as Appeal Cleared."
            )
        )

        result = (
            "✅ <b>Appeal Approved</b>\n\n"
            f"Appeal ID: <code>{esc(appeal_id)}</code>\n"
            "The related report status is now Appeal Cleared."
        )

        if not channel_updated:
            result += (
                "\n\n⚠️ The exposure channel post could not be "
                "updated automatically. Please check the bot's "
                "channel permissions and message details."
            )

        await query.edit_message_text(
            result,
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

        await query.edit_message_text(
            "⚠️ Unable to approve this appeal. Please check the logs."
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
        "reject_appeal_", "", 1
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
                "Unable to reject this appeal.",
                show_alert=True
            )
            return

        await log_action(
            query.from_user,
            "REJECT_APPEAL",
            appeal_id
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
                "The original report status remains unchanged."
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

        await query.edit_message_text(
            "⚠️ Unable to reject this appeal. Please check the logs."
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
            pattern=r"^view_appeal_report_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_appeal,
            pattern=r"^approve_appeal_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_appeal,
            pattern=r"^reject_appeal_.+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal,
            pattern=r"^view_appeal_.+$"
        )
    )
