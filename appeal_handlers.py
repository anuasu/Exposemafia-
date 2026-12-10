import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    ContextTypes,
    CallbackQueryHandler,
)

import config
import database
import channel_handlers


logger = logging.getLogger(__name__)


# -------------------- PERMISSION --------------------

def is_admin(user_id):
    return (
        user_id in config.SUPER_ADMIN_IDS
        or database.is_moderator(user_id)
    )


async def admin_only(update: Update):
    user = update.effective_user

    if not user or not is_admin(user.id):
        if update.callback_query:
            await update.callback_query.answer(
                "You are not authorized.",
                show_alert=True
            )
        return False

    return True


# -------------------- KEYBOARDS --------------------

def appeal_list_keyboard(appeals):
    keyboard = []

    for appeal in appeals:
        appeal_id = appeal.get("id")

        if appeal_id is not None:
            keyboard.append([
                InlineKeyboardButton(
                    f"Appeal #{appeal_id}",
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


# -------------------- APPEAL MANAGEMENT --------------------

async def pending_appeals(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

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
        "📋 *PENDING APPEALS*\n\n"
        "Select an appeal to review:"
    )

    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        reply_markup=appeal_list_keyboard(appeals)
    )


async def view_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    try:
        appeal_id = int(query.data.replace("view_appeal_", "", 1))
    except ValueError:
        return

    appeal = database.get_appeal(appeal_id)

    if not appeal:
        await query.edit_message_text("❌ Appeal not found.")
        return

    report = database.get_report(appeal.get("report_id"))

    reason = appeal.get("description") or appeal.get("reason") or "Not provided"
    exposure_link = appeal.get("exposure_link") or "Not provided"

    text = (
        f"📋 *APPEAL #{appeal_id}*\n\n"
        f"🆔 Report ID: `{appeal.get('report_id')}`\n"
        f"👤 User ID: `{appeal.get('user_id')}`\n"
        f"📌 Status: {appeal.get('status', 'Pending')}\n\n"
        f"📝 *Appeal Reason:*\n{reason}\n\n"
        f"🔗 *Exposure Post:*\n{exposure_link}"
    )

    if report:
        text += (
            f"\n\n📄 *Related Report:*\n"
            f"Username: @{report.get('scammer_username') or 'Unknown'}\n"
            f"Report ID: `{report.get('id')}`"
        )

    await query.edit_message_text(
        text,
        parse_mode="Markdown",
        disable_web_page_preview=True,
        reply_markup=appeal_detail_keyboard(appeal_id)
    )


# -------------------- VIEW RELATED REPORT --------------------

async def view_appeal_report(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    try:
        appeal_id = int(
            query.data.replace("view_appeal_report_", "", 1)
        )
    except ValueError:
        return

    appeal = database.get_appeal(appeal_id)

    if not appeal:
        await query.edit_message_text("❌ Appeal not found.")
        return

    report = database.get_report(appeal.get("report_id"))

    if not report:
        await query.answer("Related report not found.", show_alert=True)
        return

    text = (
        f"📄 *RELATED REPORT*\n\n"
        f"🆔 Report ID: `{report.get('id')}`\n"
        f"👤 Username: @{report.get('scammer_username') or 'Unknown'}\n"
        f"Name: {report.get('scammer_name') or 'Unknown'}\n"
        f"💰 Amount: {report.get('amount', 'N/A')} "
        f"{report.get('currency', '')}\n"
        f"📌 Status: {report.get('status', 'Unknown')}\n\n"
        f"📝 Description:\n"
        f"{report.get('description') or 'Not provided'}\n\n"
        f"🔗 Proof:\n"
        f"{report.get('proof_link') or 'Not provided'}"
    )

    await query.edit_message_text(
        text,
        parse_mode="Markdown",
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


# -------------------- APPROVE APPEAL --------------------

async def approve_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    try:
        appeal_id = int(query.data.replace("approve_appeal_", "", 1))
    except ValueError:
        return

    appeal = database.get_appeal(appeal_id)
    if not appeal:
        await query.edit_message_text("❌ Appeal not found.")
        return

    status = (appeal.get("status") or "Pending").lower()
    if status not in {"pending", "approved"}:
        await query.edit_message_text(
            f"⚠️ Appeal #{appeal_id} has already been {status}."
        )
        return

    # Update DB once. If the channel edit failed on an earlier attempt,
    # an already-approved appeal can be retried from the same review button.
    if status == "pending":
        success = database.update_appeal_status(
            appeal_id, "Approved", admin_id=query.from_user.id
        )
        if not success:
            await query.edit_message_text(
                f"❌ Could not approve appeal #{appeal_id}. Please retry."
            )
            return

    report = database.get_report(appeal.get("report_id"))
    if not report:
        await query.edit_message_text(
            f"⚠️ Appeal #{appeal_id} is approved in the database, but its report was not found."
        )
        return

    try:
        channel_updated = await channel_handlers.publish_appeal_cleared(
            context, report
        )
    except Exception:
        logger.exception("Failed to update exposure post for appeal %s", appeal_id)
        channel_updated = False

    if not channel_updated:
        await query.edit_message_text(
            f"⚠️ Appeal #{appeal_id} is approved in the database, but the exposure post could not be updated.\n"
            "Check the live channel permissions/message ID, then press Approve again to retry the post update."
        )
        return

    user_id = appeal.get("user_id")
    if user_id and status == "pending":
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"✅ Your appeal #{appeal_id} has been approved.\n\n"
                    "The related exposure post has been updated."
                )
            )
        except Exception:
            logger.warning("Could not notify appeal user %s", user_id)

    if status == "pending":
        database.add_admin_activity(
            query.from_user.id, "approve_appeal", f"Approved appeal #{appeal_id}"
        )

    await query.edit_message_text(
        f"✅ Appeal #{appeal_id} approved and exposure post updated successfully."
    )


# -------------------- REJECT APPEAL --------------------

async def reject_appeal(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    query = update.callback_query
    await query.answer()

    if not await admin_only(update):
        return

    try:
        appeal_id = int(
            query.data.replace("reject_appeal_", "", 1)
        )
    except ValueError:
        return

    appeal = database.get_appeal(appeal_id)

    if not appeal:
        await query.edit_message_text("❌ Appeal not found.")
        return

    if appeal.get("status") != "Pending":
        await query.edit_message_text("⚠️ This appeal has already been reviewed.")
        return

    success = database.update_appeal_status(
        appeal_id,
        "Rejected",
        admin_id=query.from_user.id
    )

    if not success:
        await query.edit_message_text("❌ Could not reject this appeal.")
        return

    user_id = appeal.get("user_id")

    if user_id:
        try:
            await context.bot.send_message(
                chat_id=user_id,
                text=(
                    f"❌ Your appeal #{appeal_id} has been rejected.\n\n"
                    "The original report status remains unchanged."
                )
            )
        except Exception:
            logger.warning(
                "Could not notify appeal user %s",
                user_id
            )

    database.add_admin_activity(
        query.from_user.id,
        "reject_appeal",
        f"Rejected appeal #{appeal_id}"
    )

    await query.edit_message_text(
        f"❌ Appeal #{appeal_id} rejected."
    )


# -------------------- REGISTER HANDLERS --------------------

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
            pattern=r"^view_appeal_report_\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            approve_appeal,
            pattern=r"^approve_appeal_\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            reject_appeal,
            pattern=r"^reject_appeal_\d+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            view_appeal,
            pattern=r"^view_appeal_\d+$"
        )
    )
