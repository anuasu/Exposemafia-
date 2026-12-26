# =====================================================
# EXPOSE MAFIA - APPEAL HANDLERS
# =====================================================

import logging
import re

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Update
)

from telegram.constants import ChatType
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

def is_super_admin(user_id):

    try:
        user_id = int(user_id)

        return user_id in [
            int(admin_id)
            for admin_id in config.SUPER_ADMIN_IDS
        ]

    except (TypeError, ValueError):
        return False


def is_admin(user_id):

    try:
        return (
            is_super_admin(user_id)
            or database.is_moderator(int(user_id))
        )

    except Exception:
        logger.exception("Admin permission check failed.")
        return False


async def admin_only(update: Update):

    user = update.effective_user
    chat = update.effective_chat
    query = update.callback_query

    if (
        not user
        or not chat
        or chat.type != ChatType.PRIVATE
        or not is_admin(user.id)
    ):

        if query:
            await query.answer(
                "You are not authorized to use this option.",
                show_alert=True
            )

        return False

    return True


def extract_appeal_id(callback_data, prefix):

    if not callback_data:
        return None

    if not callback_data.startswith(prefix):
        return None

    appeal_id = callback_data[len(prefix):].strip()

    if not re.fullmatch(r"[A-Za-z0-9-]+", appeal_id):
        return None

    return appeal_id


def get_appeal_id(appeal):

    if not appeal:
        return None

    return appeal.get("appeal_id") or appeal.get("id")


def appeal_status(appeal):

    if not appeal:
        return "unknown"

    return (
        appeal.get("status") or "pending"
    ).strip().lower()


def already_reviewed_message(status):

    if status == "approved":
        return "This appeal has already been approved."

    if status == "rejected":
        return "This appeal has already been rejected."

    return "This appeal is no longer pending."


async def edit_review_message(
    query,
    text,
    reply_markup=None
):

    try:

        await query.edit_message_text(
            text=text,
            reply_markup=reply_markup
        )

    except Exception:

        logger.exception(
            "Could not edit appeal review message."
        )


async def log_appeal_activity(
    user,
    action,
    appeal_id,
    details=""
):

    try:

        database.add_admin_activity(
            user.id,
            action,
            details or f"Appeal {appeal_id}"
        )

        logger.info(
            "Appeal activity logged: admin=%s action=%s appeal=%s",
            user.id,
            action,
            appeal_id
        )

        return True

    except Exception:

        logger.exception(
            "Appeal activity logging failed: %s",
            appeal_id
        )

        return False


# =====================================================
# KEYBOARDS
# =====================================================

def appeal_list_keyboard(appeals):

    keyboard = []

    for appeal in appeals:

        appeal_id = get_appeal_id(appeal)

        if appeal_id:

            keyboard.append([
                InlineKeyboardButton(
                    f"📋 Appeal {appeal_id}",
                    callback_data=f"view_appeal_{appeal_id}"
                )
            ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 Admin Panel",
            callback_data="admin_panel"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


def appeal_detail_keyboard(appeal_id):

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Approve Appeal",
                callback_data=f"approve_appeal_{appeal_id}"
            ),
            InlineKeyboardButton(
                "❌ Reject Appeal",
                callback_data=f"reject_appeal_{appeal_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "📄 View Report",
                callback_data=f"view_appeal_report_{appeal_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "🔙 Pending Appeals",
                callback_data="pending_appeals"
            )
        ]
    ])


async def show_appeal_admin_message(query, text, markup=None):
    """Display appeal-admin screens for text or photo-based panels."""
    try:
        await query.edit_message_text(
            text=text,
            reply_markup=markup,
            parse_mode="HTML",
            disable_web_page_preview=True
        )
        return
    except Exception:
        logger.debug("Appeal panel text edit unavailable; trying caption.", exc_info=True)

    try:
        await query.edit_message_caption(
            caption=text,
            reply_markup=markup,
            parse_mode="HTML"
        )
        return
    except Exception:
        logger.debug("Appeal panel caption edit unavailable; sending a new message.", exc_info=True)

    try:
        await query.message.reply_text(
            text=text,
            reply_markup=markup,
            parse_mode="HTML",
            disable_web_page_preview=True
        )
    except Exception:
        logger.exception("Unable to display appeal admin panel.")


# =====================================================
# APPEAL MANAGEMENT PANEL
# =====================================================

async def appeal_management(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if not await admin_only(update):
        return

    await query.answer()

    await show_appeal_admin_message(
        query,
        "⚖️ <b>APPEAL MANAGEMENT</b>\n\n"
        "Manage and review user appeals below:",
        InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "⏳ PENDING APPEALS",
                    callback_data="pending_appeals"
                )
            ],
            [
                InlineKeyboardButton(
                    "⬅️ ADMIN PANEL",
                    callback_data="admin_panel"
                )
            ]
        ])
    )


# =====================================================
# PENDING APPEALS
# =====================================================

async def pending_appeals(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if not await admin_only(update):
        return

    await query.answer()

    appeals = database.get_pending_appeals()

    if not appeals:

        await query.edit_message_text(
            "✅ No pending appeals found.",
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🔙 Admin Panel",
                        callback_data="admin_panel"
                    )
                ]
            ])
        )

        return

    text = (
        "📋 <b>PENDING APPEALS</b>\n\n"
        "Select an appeal to review:"
    )

    await query.edit_message_text(
        text,
        parse_mode="HTML",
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

    if not await admin_only(update):
        return

    appeal_id = extract_appeal_id(
        query.data,
        "view_appeal_"
    )

    if not appeal_id:

        await query.answer(
            "Invalid appeal ID.",
            show_alert=True
        )

        return

    await query.answer()

    appeal = database.get_appeal(appeal_id)

    if not appeal:

        await edit_review_message(
            query,
            "❌ Appeal not found."
        )

        return

    report_id = appeal.get("report_id")

    report = (
        database.get_report(report_id)
        if report_id else None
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

    status = appeal.get("status") or "Pending"

    text = (
        f"📋 <b>APPEAL {appeal_id}</b>\n\n"
        f"🆔 Report ID: <code>{report_id or 'N/A'}</code>\n"
        f"👤 User ID: <code>{appeal.get('user_id')}</code>\n"
        f"📌 Status: {status}\n\n"
        f"📝 <b>Appeal Reason:</b>\n{reason}\n\n"
        f"🔗 <b>Exposure Post:</b>\n{exposure_link}"
    )

    if report:

        text += (
            "\n\n📄 <b>RELATED REPORT</b>\n"
            f"Username: @{report.get('scammer_username') or 'Unknown'}\n"
            f"Report ID: <code>{report_id}</code>"
        )

    await query.edit_message_text(
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=appeal_detail_keyboard(appeal_id)
    )


# =====================================================
# VIEW RELATED REPORT
# =====================================================

async def view_appeal_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if not await admin_only(update):
        return

    appeal_id = extract_appeal_id(
        query.data,
        "view_appeal_report_"
    )

    if not appeal_id:

        await query.answer(
            "Invalid appeal ID.",
            show_alert=True
        )

        return

    await query.answer()

    appeal = database.get_appeal(appeal_id)

    if not appeal:

        await edit_review_message(
            query,
            "❌ Appeal not found."
        )

        return

    report_id = appeal.get("report_id")

    report = (
        database.get_report(report_id)
        if report_id else None
    )

    if not report:

        await edit_review_message(
            query,
            "❌ Related report not found."
        )

        return

    text = (
        "📄 <b>RELATED REPORT</b>\n\n"
        f"🆔 Report ID: <code>{report_id}</code>\n"
        f"👤 Username: @{report.get('scammer_username') or 'Unknown'}\n"
        f"Name: {report.get('scammer_name') or 'Unknown'}\n"
        f"💰 Amount: {report.get('amount', 'N/A')} "
        f"{report.get('currency', '')}\n"
        f"📌 Status: {report.get('status', 'Unknown')}\n\n"
        f"📝 <b>Description:</b>\n"
        f"{report.get('description') or 'Not provided'}\n\n"
        f"🔗 <b>Proof:</b>\n"
        f"{report.get('proof_link') or 'Not provided'}"
    )

    await query.edit_message_text(
        text,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🔙 Back to Appeal",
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

    if not await admin_only(update):
        return

    appeal_id = extract_appeal_id(
        query.data,
        "approve_appeal_"
    )

    if not appeal_id:

        await query.answer(
            "Invalid appeal ID.",
            show_alert=True
        )

        return

    appeal = database.get_appeal(appeal_id)

    if not appeal:

        await query.answer(
            "Appeal not found.",
            show_alert=True
        )

        return

    current_status = appeal_status(appeal)

    if current_status != "pending":

        await query.answer(
            already_reviewed_message(current_status),
            show_alert=True
        )

        return

    await query.answer()

    success = database.update_appeal_status(
        appeal_id,
        "Approved",
        admin_id=query.from_user.id,
        reviewed_by=(
            query.from_user.username
            or str(query.from_user.id)
        )
    )

    if not success:

        latest_appeal = database.get_appeal(appeal_id)

        latest_status = appeal_status(latest_appeal)

        await edit_review_message(
            query,
            already_reviewed_message(latest_status)
        )

        return

    await log_appeal_activity(
        query.from_user,
        "approve_appeal",
        appeal_id,
        f"Approved appeal {appeal_id}"
    )

    report_id = appeal.get("report_id")

    report = (
        database.get_report(report_id)
        if report_id else None
    )

    if not report:

        await edit_review_message(
            query,
            f"⚠️ Appeal {appeal_id} approved in database, "
            "but the related report could not be found."
        )

        return

    # Update existing exposure post.

    try:

        channel_updated = await channel_handlers.publish_appeal_cleared(
            context,
            report
        )

    except Exception:

        logger.exception(
            "Exposure post update failed for appeal %s",
            appeal_id
        )

        channel_updated = False

    if not channel_updated:

        await log_appeal_activity(
            query.from_user,
            "appeal_exposure_update_failed",
            appeal_id,
            f"Exposure post update failed for appeal {appeal_id}"
        )

        await edit_review_message(
            query,
            f"⚠️ Appeal {appeal_id} approved in database.\n\n"
            "However, the existing exposure post could not be updated. "
            "Please check channel permissions and message reference."
        )

        return

    # Notify appeal owner.

    user_id = appeal.get("user_id")

    if user_id:

        try:

            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"✅ Your appeal {appeal_id} has been approved.\n\n"
                    "The related exposure post has been updated."
                )
            )

        except Exception:

            logger.warning(
                "Could not notify appeal owner %s",
                user_id
            )

    await edit_review_message(
        query,
        f"✅ Appeal {appeal_id} approved.\n\n"
        "The exposure post has been updated successfully."
    )


# =====================================================
# REJECT APPEAL
# =====================================================

async def reject_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):

    query = update.callback_query

    if not await admin_only(update):
        return

    appeal_id = extract_appeal_id(
        query.data,
        "reject_appeal_"
    )

    if not appeal_id:

        await query.answer(
            "Invalid appeal ID.",
            show_alert=True
        )

        return

    appeal = database.get_appeal(appeal_id)

    if not appeal:

        await query.answer(
            "Appeal not found.",
            show_alert=True
        )

        return

    current_status = appeal_status(appeal)

    if current_status != "pending":

        await query.answer(
            already_reviewed_message(current_status),
            show_alert=True
        )

        return

    await query.answer()

    success = database.update_appeal_status(
        appeal_id,
        "Rejected",
        admin_id=query.from_user.id,
        reviewed_by=(
            query.from_user.username
            or str(query.from_user.id)
        )
    )

    if not success:

        latest_appeal = database.get_appeal(appeal_id)

        latest_status = appeal_status(latest_appeal)

        await edit_review_message(
            query,
            already_reviewed_message(latest_status)
        )

        return

    await log_appeal_activity(
        query.from_user,
        "reject_appeal",
        appeal_id,
        f"Rejected appeal {appeal_id}"
    )

    # Notify appeal owner.

    user_id = appeal.get("user_id")

    if user_id:

        try:

            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"❌ Your appeal {appeal_id} has been rejected.\n\n"
                    "The original report status remains unchanged."
                )
            )

        except Exception:

            logger.warning(
                "Could not notify appeal owner %s",
                user_id
            )

    await edit_review_message(
        query,
        f"❌ Appeal {appeal_id} rejected."
    )


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_appeal_handlers(application):

    application.add_handler(
        CallbackQueryHandler(
            appeal_management,
            pattern=r"^appeal_management$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            pending_appeals,
            pattern=r"^pending_appeals$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal_report,
            pattern=r"^view_appeal_report_[A-Za-z0-9-]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_appeal,
            pattern=r"^approve_appeal_[A-Za-z0-9-]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_appeal,
            pattern=r"^reject_appeal_[A-Za-z0-9-]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal,
            pattern=r"^view_appeal_[A-Za-z0-9-]+$"
        )
    )

    logger.info(
        "Appeal handlers registered successfully."
    )
