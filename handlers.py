
import logging
import html
import re
import sqlite3

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
)

import config
import database
import keyboards


logger = logging.getLogger(__name__)


# =====================================================
# HELPERS
# =====================================================

def escape(value):
    return html.escape(str(value if value is not None else "N/A"))


def get_state(context):
    return context.user_data.get("state")


def set_state(context, state):
    context.user_data["state"] = state


def clear_state(context):
    context.user_data.pop("state", None)


async def notify_admin_team(context, text, reply_markup, event_label):
    """Send an actionable notification to every configured super admin and moderator."""
    recipients = set()

    for admin_id in getattr(config, "SUPER_ADMIN_IDS", []) or []:
        try:
            recipients.add(int(admin_id))
        except (TypeError, ValueError):
            logger.warning("Ignoring invalid super admin ID: %r", admin_id)

    try:
        for moderator in database.get_all_moderators() or []:
            moderator_id = moderator.get("user_id")
            if moderator_id is not None:
                recipients.add(int(moderator_id))
    except Exception:
        logger.exception("Could not load moderators for %s notification", event_label)

    delivered = 0
    for recipient_id in recipients:
        try:
            await context.bot.send_message(
                chat_id=recipient_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
            delivered += 1
        except TelegramError:
            logger.exception(
                "Could not send %s notification to admin %s",
                event_label, recipient_id
            )

    logger.info("%s notification delivered to %s admin/moderator(s)", event_label, delivered)
    return delivered


def back_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⬅️ Back to Menu", callback_data="back_to_menu")]
    ])


def cancel_keyboard():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel", style="danger")]
    ])


def skip_keyboard():
    # Skip is intentionally available only for the optional Telegram username.
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏭ Skip", callback_data="skip_field", style="success")],
        [InlineKeyboardButton("❌ Cancel", callback_data="cancel", style="danger")]
    ])


def currency_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("INR", callback_data="currency_INR", style="primary"),
            InlineKeyboardButton("USD", callback_data="currency_USD", style="primary"),
        ],
        [
            InlineKeyboardButton("USDT", callback_data="currency_USDT", style="primary"),
            InlineKeyboardButton("EUR", callback_data="currency_EUR", style="primary"),
        ],
        [
            InlineKeyboardButton("GBP", callback_data="currency_GBP", style="success"),
        ],
        [
            InlineKeyboardButton("❌ Cancel", callback_data="cancel", style="danger")
        ]
    ])


def report_confirmation_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Submit Report",
                callback_data="submit_report",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel",
                style="danger"
            )
        ]
    ])


def appeal_confirmation_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "✅ Submit Appeal",
                callback_data="submit_appeal",
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel",
                style="danger"
            )
        ]
    ])


async def edit_message_panel(bot, chat_id, message_id, text, reply_markup=None):
    """Update the existing bot panel; never create a replacement message."""
    # The welcome panel is usually a photo with a caption. Try caption first,
    # then text for panels that are already plain text messages.
    try:
        return await bot.edit_message_caption(
            chat_id=chat_id,
            message_id=message_id,
            caption=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
        )
    except TelegramError:
        try:
            return await bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        except TelegramError:
            logger.exception(
                "Could not edit existing bot panel chat_id=%s message_id=%s",
                chat_id, message_id
            )
            return None


async def edit_or_reply(query, text, reply_markup=None):
    """Edit the callback's current message instead of sending a new one."""
    return await edit_message_panel(
        query.get_bot(),
        query.message.chat_id,
        query.message.message_id,
        text,
        reply_markup,
    )


async def edit_report_prompt(context, chat_id, text, reply_markup=None):
    """Keep every report step inside the original welcome/menu message."""
    message_id = context.user_data.get("report_prompt_message_id")
    if not message_id:
        logger.error("Report panel message ID is missing; refusing to send a new prompt")
        return None
    return await edit_message_panel(
        context.bot, chat_id, message_id, text, reply_markup
    )


async def edit_appeal_prompt(context, chat_id, text, reply_markup=None):
    """Keep every appeal step inside the original welcome/menu message."""
    message_id = context.user_data.get("appeal_prompt_message_id")
    if not message_id:
        logger.error("Appeal panel message ID is missing; refusing to send a new prompt")
        return None
    return await edit_message_panel(
        context.bot, chat_id, message_id, text, reply_markup
    )



async def private_only(update):
    """Keep bot features private and guide group users to the DM."""
    chat = update.effective_chat

    if chat and chat.type != "private":
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🚀 OPEN PRIVATE BOT",
                    url="https://t.me/Exposemafiabot",
                    style="success",
                )
            ]
        ])

        await update.effective_message.reply_text(
            "🔒 <b>PRIVATE CHAT REQUIRED</b>\n\n"
            "To access <b>Expose Mafia</b> features, please open our bot in private chat.\n\n"
            "Tap the button below to continue.",
            reply_markup=keyboard,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True,
        )
        return False

    return True


# =====================================================
# MEMBERSHIP CHECK
# =====================================================

async def check_membership(user_id, context):

    required_chats = [
        config.MAIN_CHANNEL_ID,
        config.EXPOSE_CHANNEL_ID,
        config.MAIN_GROUP_ID
    ]

    for chat_id in required_chats:
        try:
            member = await context.bot.get_chat_member(
                chat_id=chat_id,
                user_id=user_id
            )

            if member.status in ["left", "kicked"]:
                return False

        except TelegramError:
            logger.exception("Membership check failed: %s", chat_id)
            return False

    return True


# =====================================================
# MAIN MENU
# =====================================================

async def show_main_menu(update, context):
    """Show or update the welcome panel in the existing message whenever possible."""
    user = update.effective_user
    text = (
        "<b>EXPOSE MAFIA</b>\n"
        "Select an option below."
    )
    banner = database.get_banner("welcome") or getattr(config, "WELCOME_BANNER", "")
    keyboard = keyboards.main_menu_keyboard()

    if update.callback_query:
        query = update.callback_query
        message = query.message
        try:
            if banner:
                await message.edit_media(
                    media=InputMediaPhoto(
                        media=banner,
                        caption=text,
                        parse_mode=ParseMode.HTML,
                    ),
                    reply_markup=keyboard,
                )
            else:
                await message.edit_text(
                    text=text,
                    reply_markup=keyboard,
                    parse_mode=ParseMode.HTML,
                    disable_web_page_preview=True,
                )
            return
        except TelegramError:
            logger.exception("Could not update the existing welcome panel")
            # Fallback only when Telegram cannot edit the existing message.

    if banner:
        try:
            await context.bot.send_photo(
                chat_id=user.id,
                photo=banner,
                caption=text,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
            return
        except TelegramError:
            logger.exception("Welcome banner error")

    await context.bot.send_message(
        chat_id=user.id,
        text=text,
        reply_markup=keyboard,
        parse_mode=ParseMode.HTML,
    )


async def start(update, context):

    if not await private_only(update):
        return

    user = update.effective_user

    database.add_user(
        user_id=user.id,
        username=user.username,
        first_name=user.first_name
    )

    joined = await check_membership(user.id, context)

    if not joined:

        text = (
            "<b>Welcome to Expose Mafia!</b>\n\n"
            "Please join all required channels and groups "
            "to continue."
        )

        await update.message.reply_text(
            text,
            reply_markup=keyboards.force_join_keyboard(),
            parse_mode=ParseMode.HTML
        )

        return

    database.set_user_verified(user.id, True)

    await show_main_menu(update, context)


async def verify_membership(update, context):

    query = update.callback_query

    joined = await check_membership(
        query.from_user.id,
        context
    )

    if not joined:
        # Answer the callback only once; answering it earlier silently
        # consumed the callback and prevented this alert from appearing.
        await query.answer(
            "⚠️ You haven't joined all required channels/groups yet. "
            "Please join them first, then tap CHECK MEMBERSHIP again.",
            show_alert=True
        )
        return

    await query.answer("✅ Membership verified!")
    database.set_user_verified(query.from_user.id, True)

    await show_main_menu(update, context)


# =====================================================
# NAVIGATION
# =====================================================

async def back_to_menu(update, context):

    query = update.callback_query
    await query.answer()

    context.user_data.clear()

    await show_main_menu(update, context)


async def cancel(update, context):

    context.user_data.clear()

    if update.callback_query:
        query = update.callback_query
        await query.answer()

        await edit_or_reply(
            query,
            "Process cancelled.",
            back_keyboard()
        )

    elif update.message:
        message_id = context.user_data.get("panel_message_id")
        if message_id:
            await edit_message_panel(
                context.bot, update.effective_chat.id, message_id,
                "Process cancelled.", back_keyboard()
            )


# =====================================================
# CREATE REPORT
# =====================================================

async def create_report(update, context):

    query = update.callback_query
    await query.answer()

    joined = await check_membership(
        query.from_user.id,
        context
    )

    if not joined:
        await query.answer(
            "Please join required channels and groups first.",
            show_alert=True
        )
        return

    context.user_data["report_data"] = {}
    context.user_data["report_prompt_message_id"] = query.message.message_id
    context.user_data["panel_message_id"] = query.message.message_id

    set_state(context, "username")

    await edit_report_prompt(
        context, query.message.chat_id,
        "<b>📝 CREATE REPORT</b>\n\n"
        "<b>Step 1/8 — Telegram Username</b>\n\n"
        "Enter the reported person's Telegram username.\n"
        "Example: @username\n\n"
        "If unavailable, you can skip this step.",
        skip_keyboard()
    )


async def process_report(update, context):

    state = get_state(context)
    text = (update.message.text or "").strip()
    data = context.user_data.setdefault("report_data", {})
    chat_id = update.effective_chat.id

    if state == "username":
        username = text.lstrip("@")
        if not re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
            await edit_report_prompt(
                context, chat_id,
                "<b>Step 1/8 — Telegram Username</b>\n\n"
                "Invalid username. Enter a valid username or use Skip.",
                skip_keyboard()
            )
            return

        data["scammer_username"] = username
        set_state(context, "chat_id")
        await edit_report_prompt(
            context, chat_id,
            "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
            "Enter the reported person's numeric Telegram Chat ID. This field is required.",
            cancel_keyboard()
        )
        return

    if state == "chat_id":
        try:
            data["scammer_chat_id"] = int(text)
        except ValueError:
            await edit_report_prompt(
                context, chat_id,
                "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
                "Invalid Chat ID. Please enter a numeric Chat ID.",
                cancel_keyboard()
            )
            return

        set_state(context, "display_name")
        await edit_report_prompt(
            context, chat_id,
            "<b>Step 3/8 — Display Name</b>\n\nEnter the reported person's display name.",
            cancel_keyboard()
        )
        return

    if state == "display_name":
        if not text:
            await edit_report_prompt(context, chat_id, "Display name cannot be empty. Please enter it.", cancel_keyboard())
            return
        data["scammer_name"] = text[:100]
        set_state(context, "amount")
        await edit_report_prompt(context, chat_id, "<b>Step 4/8 — Disputed Amount</b>\n\nEnter the disputed amount.", cancel_keyboard())
        return

    if state == "amount":
        try:
            amount = float(text.replace(",", ""))
            if amount <= 0:
                raise ValueError
            data["amount"] = amount
        except ValueError:
            await edit_report_prompt(context, chat_id, "<b>Step 4/8 — Disputed Amount</b>\n\nPlease enter a valid amount greater than zero.", cancel_keyboard())
            return
        set_state(context, "currency")
        await edit_report_prompt(context, chat_id, "<b>Step 5/8 — Currency</b>\n\nSelect the currency.", currency_keyboard())
        return

    if state == "description":
        if len(text) < 10:
            await edit_report_prompt(context, chat_id, "<b>Step 6/8 — Description</b>\n\nDescription must contain at least 10 characters. Please try again.", cancel_keyboard())
            return
        data["description"] = text[:3000]
        set_state(context, "proof_link")
        await edit_report_prompt(context, chat_id, "<b>Step 7/8 — Proof Link</b>\n\nSend the Telegram link to the proof. This field is required.", cancel_keyboard())
        return

    if state == "proof_link":
        if not re.match(r"^https://t\.me/[A-Za-z0-9_+/=?-]+$", text):
            await edit_report_prompt(context, chat_id, "<b>Step 7/8 — Proof Link</b>\n\nPlease send a valid Telegram proof link. This field is required.", cancel_keyboard())
            return
        data["proof_link"] = text
        set_state(context, "confirm")
        await show_report_confirmation(update, context)
        return


# =====================================================
# SKIP FIELD
# =====================================================

async def skip_field(update, context):

    query = update.callback_query
    await query.answer()

    if get_state(context) != "username":
        await query.answer("Skip is available only for Telegram username.", show_alert=True)
        return

    data = context.user_data.setdefault("report_data", {})
    data["scammer_username"] = None
    set_state(context, "chat_id")

    await edit_report_prompt(
        context, query.message.chat_id,
        "<b>Step 2/8 — Telegram Chat ID</b>\n\nEnter the reported person's numeric Telegram Chat ID. This field is required.",
        cancel_keyboard()
    )


# =====================================================
# SELECT CURRENCY
# =====================================================

async def select_currency(update, context):

    query = update.callback_query
    await query.answer()

    currency = query.data.replace("currency_", "")

    allowed = ["INR", "USD", "USDT", "EUR", "GBP"]

    if currency not in allowed:
        return

    data = context.user_data.setdefault("report_data", {})
    data["currency"] = currency

    set_state(context, "description")

    await edit_report_prompt(
        context, query.message.chat_id,
        "<b>Step 6/8 — Description</b>\n\nEnter the complete report description. Share factual information and relevant details only.",
        cancel_keyboard()
    )


# =====================================================
# REPORT CONFIRMATION
# =====================================================

async def show_report_confirmation(update, context):

    data = context.user_data.get("report_data", {})

    # Keep the confirmation panel short: the original menu can be a photo
    # caption, and Telegram limits captions to 1024 characters. Rendering the
    # full user description here could exceed that limit, hiding the Submit
    # button even though the description and proof link were saved.
    description = str(data.get("description") or "")
    description_preview = description[:250]
    if len(description) > 250:
        description_preview += "..."

    text = (
        "<b>Review Your Report</b>\n\n"
        f"<b>Username:</b> @{escape(data.get('scammer_username'))}\n"
        f"<b>Chat ID:</b> {escape(data.get('scammer_chat_id'))}\n"
        f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
        f"<b>Amount:</b> {escape(data.get('amount'))} "
        f"{escape(data.get('currency'))}\n"
        f"<b>Description preview:</b>\n{escape(description_preview)}\n\n"
        f"<b>Proof:</b> {escape(data.get('proof_link'))}\n\n"
        "The complete description will be included in your submitted report.\n"
        "After submission, your report will be sent to the administrators for review."
    )

    await edit_report_prompt(
        context, update.effective_chat.id, text,
        report_confirmation_keyboard()
    )


# =====================================================
# SUBMIT REPORT
# =====================================================

async def submit_report(update, context):

    query = update.callback_query

    # Answer the callback exactly once, including the expired-session case.
    if get_state(context) != "confirm":
        await query.answer(
            "Report session expired. Start again.",
            show_alert=True
        )
        return

    await query.answer()
    data = context.user_data.get("report_data", {})

    try:
        report_id = database.create_report(
            reporter_id=query.from_user.id,
            scammer_chat_id=data.get("scammer_chat_id"),
            scammer_username=data.get("scammer_username"),
            scammer_name=data.get("scammer_name"),
            amount=data.get("amount", 0),
            currency=data.get("currency"),
            description=data.get("description"),
            proof_link=data.get("proof_link")
        )

        report = database.get_report(report_id)
        if not report:
            raise RuntimeError(
                f"Report {report_id} was created but could not be fetched."
            )

        username = data.get("scammer_username") or "Not provided"
        log_text = (
            "🆕 <b>NEW REPORT SUBMITTED</b>\n\n"
            f"<b>Report ID:</b> <code>{escape(report_id)}</code>\n"
            f"<b>Reporter:</b> {escape(query.from_user.full_name)}\n"
            f"<b>Reporter ID:</b> <code>{query.from_user.id}</code>\n\n"
            f"<b>Reported Username:</b> {escape(username)}\n"
            f"<b>Reported Chat ID:</b> <code>{escape(data.get('scammer_chat_id'))}</code>\n"
            f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
            f"<b>Amount:</b> {escape(data.get('amount'))} {escape(data.get('currency'))}\n\n"
            f"<b>Description:</b>\n{escape(data.get('description'))}\n\n"
            f"<b>Proof Link:</b> {escape(data.get('proof_link'))}\n\n"
            "<b>Status:</b> ⏳ Pending Approval"
        )

        notification_sent = False
        delivery_errors = []

        # First try the configured admin log channel.
        try:
            await context.bot.send_message(
                chat_id=config.ADMIN_LOG_CHANNEL_ID,
                text=log_text,
                reply_markup=keyboards.admin_report_notification_keyboard(report),
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )
            notification_sent = True
            logger.info(
                "Report notification %s sent to admin log channel %s",
                report_id, config.ADMIN_LOG_CHANNEL_ID
            )
        except TelegramError as exc:
            delivery_errors.append(f"Admin log channel: {exc}")
            logger.exception(
                "Failed to send report %s to admin log channel %s",
                report_id, config.ADMIN_LOG_CHANNEL_ID
            )

        # Always notify every super admin and moderator directly as well.
        # Channel delivery alone is not sufficient for personal notifications.
        team_delivered = await notify_admin_team(
            context,
            log_text,
            keyboards.admin_report_notification_keyboard(report),
            "new report",
        )
        notification_sent = notification_sent or team_delivered > 0

        context.user_data.clear()

        if notification_sent:
            confirmation = (
                "✅ <b>Report Submitted Successfully!</b>\n\n"
                f"Report ID: <code>{escape(report_id)}</code>\n"
                "Status: Pending Approval"
            )
        else:
            # The report is already safely stored. Do not pretend that admin
            # notification succeeded; logs contain the Telegram delivery error.
            logger.error(
                "Report %s saved, but no admin notification destination accepted it. Errors: %s",
                report_id, " | ".join(delivery_errors)
            )
            confirmation = (
                "⚠️ <b>Report Saved, Notification Delayed</b>\n\n"
                f"Report ID: <code>{escape(report_id)}</code>\n"
                "Your report is saved as Pending Approval, but the admin notification "
                "could not be delivered right now. Please contact the bot support team."
            )

        await edit_or_reply(query, confirmation, back_keyboard())

    except Exception:
        logger.exception("Report submission failed")
        await query.message.reply_text(
            "The report could not be submitted. Please try again later.",
            reply_markup=back_keyboard()
        )


# =====================================================
# APPEAL MENU
# =====================================================

async def appeal_menu(update, context):

    query = update.callback_query
    await query.answer()

    reports = database.get_user_reports(query.from_user.id)

    approved = [
        report for report in reports
        if report.get("status") == "Approved"
    ]

    if not approved:

        await edit_or_reply(
            query,
            "You do not have any approved reports eligible for an appeal.",
            back_keyboard()
        )

        return

    rows = []

    for report in approved:

        rows.append([
            InlineKeyboardButton(
                f"Appeal {report.get('report_id')}",
                callback_data=f"appeal_{report.get('report_id')}"
            )
        ])

    rows.append([
        InlineKeyboardButton(
            "⬅️ Back",
            callback_data="back_to_menu"
        )
    ])

    await edit_or_reply(
        query,
        "<b>Select report for appeal:</b>",
        InlineKeyboardMarkup(rows)
    )


# =====================================================
# START APPEAL
# =====================================================

async def start_appeal(update, context):

    query = update.callback_query

    report_id = query.data.replace("appeal_", "", 1)

    report = database.get_report(report_id)

    if not report:
        await query.answer("Report not found.", show_alert=True)
        return

    reported_chat_id = (
        report.get("scammer_chat_id")
        or report.get("linked_scammer_chat_id")
    )

    if reported_chat_id != query.from_user.id:
        await query.answer(
            "You can only appeal a report filed against your account.",
            show_alert=True
        )
        return

    if report.get("status") != "Approved":
        await query.answer(
            "Only approved reports can be appealed.",
            show_alert=True
        )
        return

    # Do not let the same user start another appeal while this report's
    # previous appeal is still waiting for an admin decision.
    existing_appeals = database.get_user_appeals(query.from_user.id)
    pending_appeal = next(
        (
            appeal for appeal in existing_appeals
            if str(appeal.get("report_id")) == str(report_id)
            and str(appeal.get("status") or "").strip().lower() == "pending"
        ),
        None
    )

    if pending_appeal:
        await query.answer(
            f"⏳ Your appeal is already pending (Appeal ID: {pending_appeal.get('appeal_id')}). "
            "Please wait for the admin to approve or reject it.",
            show_alert=True
        )
        return

    # Answer only after eligibility checks pass; error branches above
    # already answer with their own alert.
    await query.answer()

    context.user_data["appeal_data"] = {"report_id": report_id}
    context.user_data["appeal_prompt_message_id"] = query.message.message_id
    context.user_data["panel_message_id"] = query.message.message_id
    set_state(context, "appeal_description")

    await edit_or_reply(
        query,
        f"<b>⚖️ APPEAL — {escape(report_id)}</b>\n\n"
        "<b>Step 1/2</b> — Send the reason for your appeal in this chat.",
        cancel_keyboard()
    )


# =====================================================
# APPEAL TEXT PROCESSING
# =====================================================

async def process_appeal(update, context):

    state = get_state(context)
    text = (update.message.text or "").strip()

    data = context.user_data.setdefault("appeal_data", {})

    if state == "appeal_description":

        if len(text) < 10:
            await edit_appeal_prompt(
                context, update.effective_chat.id,
                "<b>Step 1/2 — Appeal Reason</b>\n\nThe reason must contain at least 10 characters. Please try again.",
                cancel_keyboard()
            )
            return

        data["description"] = text[:3000]
        set_state(context, "appeal_link")
        await edit_appeal_prompt(
            context, update.effective_chat.id,
            "<b>⚖️ APPEAL</b>\n\n<b>Step 2/2</b> — Send the Telegram link to your related post.",
            cancel_keyboard()
        )

        return

    if state == "appeal_link":

        if not re.match(
            r"^https://t\.me/[A-Za-z0-9_+/=?-]+$",
            text
        ):
            await edit_appeal_prompt(
                context, update.effective_chat.id,
                "<b>Step 2/2 — Telegram Link</b>\n\nPlease send a valid Telegram post link, for example: https://t.me/channel/123",
                cancel_keyboard()
            )
            return

        data["exposure_link"] = text
        set_state(context, "appeal_confirm")
        await edit_appeal_prompt(
            context, update.effective_chat.id,
            "<b>⚖️ CONFIRM APPEAL</b>\n\n"
            f"<b>Report ID:</b> {escape(data.get('report_id'))}\n"
            f"<b>Reason:</b>\n{escape(data.get('description'))}\n\n"
            f"<b>Exposure Link:</b> {escape(text)}\n\nSubmit your appeal?",
            appeal_confirmation_keyboard()
        )


# =====================================================
# SUBMIT APPEAL
# =====================================================

async def submit_appeal(update, context):

    query = update.callback_query
    await query.answer()

    if get_state(context) != "appeal_confirm":
        await edit_or_reply(
            query,
            "⚠️ <b>Appeal session expired.</b> Please start the appeal again.",
            back_keyboard()
        )
        return

    data = context.user_data.get("appeal_data", {})

    try:

        required = ("report_id", "description", "exposure_link")
        missing = [key for key in required if not data.get(key)]
        if missing:
            raise ValueError("Appeal session data missing: " + ", ".join(missing))

        # Re-check ownership/status before writing, then create the appeal.
        report = database.get_report(data["report_id"])
        reported_chat_id = (
            (
                report.get("scammer_chat_id")
                or report.get("linked_scammer_chat_id")
            )
            if report else None
        )

        if (
            not report
            or reported_chat_id != query.from_user.id
            or report.get("status") != "Approved"
        ):
            raise ValueError("Report is no longer eligible for appeal.")

        appeal_id = database.create_appeal(
            report_id=data["report_id"], user_id=query.from_user.id,
            description=data["description"], exposure_link=data["exposure_link"]
        )

        try:
            await context.bot.send_message(
                chat_id=config.ADMIN_LOG_CHANNEL_ID,
                text=(
                    "📩 <b>New Appeal Submitted</b>\n\n"
                    f"<b>Appeal ID:</b> {escape(str(appeal_id))}\n"
                    f"<b>Report ID:</b> {escape(data['report_id'])}\n"
                    f"<b>User ID:</b> <code>{query.from_user.id}</code>\n"
                    f"<b>Description:</b>\n{escape(data['description'])}\n"
                    f"<b>Exposure Link:</b> {escape(data['exposure_link'])}\n"
                    "<b>Status:</b> Pending"
                ),
                reply_markup=keyboards.appeal_review_keyboard(appeal_id),
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

        except TelegramError:
            logger.exception("Admin log channel notification failed for appeal %s", appeal_id)

        # UPDATED: Aesthetic appeal notification for admins and moderators.
        appeal_notification_text = (
            "⚖️ <b>NEW APPEAL RECEIVED</b> ⚖️\n"
            "━━━━━━━━━━━━━━━━━━━━\n"
            "🚨 <b>THIS IS AN APPEAL — NOT A NEW REPORT</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"

            "📋 <b>APPEAL DETAILS</b>\n\n"
            f"🆔 <b>Appeal ID:</b> <code>{escape(str(appeal_id))}</code>\n"
            f"📁 <b>Original Report ID:</b> <code>{escape(data['report_id'])}</code>\n\n"

            "👤 <b>USER INFORMATION</b>\n\n"
            f"👤 <b>Name:</b> {escape(query.from_user.full_name)}\n"
            f"🆔 <b>User ID:</b> <code>{query.from_user.id}</code>\n\n"

            "📝 <b>APPEAL REASON</b>\n\n"
            f"{escape(data['description'])}\n\n"

            "🔗 <b>SUPPORTING LINK</b>\n"
            f"{escape(data['exposure_link'])}\n\n"

            "━━━━━━━━━━━━━━━━━━━━\n"
            "⏳ <b>STATUS:</b> Pending Review\n"
            "🛡 <b>ADMIN ACTION REQUIRED</b>\n"
            "━━━━━━━━━━━━━━━━━━━━\n\n"

            "Please review this appeal and select an action below."
        )

        # Notify every configured super admin and every moderator directly.
        await notify_admin_team(
            context,
            appeal_notification_text,
            keyboards.appeal_review_keyboard(appeal_id),
            "new appeal",
        )

        context.user_data.clear()

        await edit_or_reply(
            query,
            "✅ <b>Appeal Submitted Successfully!</b>\n\n"
            f"Appeal ID: <code>{escape(str(appeal_id))}</code>\n"
            "Status: Pending",
            back_keyboard()
        )

    except Exception as exc:
        logger.exception("Appeal submission failed for user=%s report=%s: %s",
                         query.from_user.id, data.get("report_id"), exc)
        await edit_or_reply(
            query,
            "❌ <b>Appeal could not be submitted.</b>\n\n"
            "Your appeal was not confirmed. Please restart the appeal. "
            "If this continues, contact the admins with your Report ID.",
            back_keyboard()
        )


# =====================================================
# SEARCH USER
# =====================================================

async def search_scammer(update, context):

    query = update.callback_query
    await query.answer()

    set_state(context, "search_scammer")
    context.user_data["search_prompt_message_id"] = query.message.message_id
    context.user_data["panel_message_id"] = query.message.message_id

    await edit_or_reply(
        query,
        "Enter a Telegram username or Chat ID.\n\n"
        "Example: @username",
        cancel_keyboard()
    )


def search_by_username(username):

    connection = sqlite3.connect(config.DATABASE_FILE)
    connection.row_factory = sqlite3.Row

    try:
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT *
            FROM scammers
            WHERE LOWER(username) = LOWER(?)
            LIMIT 1
            """,
            (username,)
        )

        result = cursor.fetchone()

        return dict(result) if result else None

    finally:
        connection.close()


async def process_search(update, context):

    value = (update.message.text or "").strip()

    clear_state(context)

    scammer = None

    try:

        if value.lstrip("-").isdigit():

            scammer = database.get_scammer_by_chat_id(
                int(value)
            )

        else:

            username = value.lstrip("@")

            if re.fullmatch(r"[A-Za-z0-9_]{5,32}", username):
                scammer = search_by_username(username)

    except Exception:
        logger.exception("Search failed")

    if not scammer:

        message_id = context.user_data.get("search_prompt_message_id")
        if message_id:
            await edit_message_panel(
                context.bot, update.effective_chat.id, message_id,
                "No matching record found.", back_keyboard()
            )
        else:
            await update.message.reply_text(
                "No matching record found.",
                reply_markup=back_keyboard()
            )

        return

    reports = database.get_scammer_reports(
        scammer["id"]
    )

    result_text = (
        "<b>Report Search Result</b>\n\n"
        f"<b>Username:</b> @{escape(scammer.get('username'))}\n"
        f"<b>Display Name:</b> {escape(scammer.get('display_name'))}\n"
        f"<b>Approved Reports:</b> "
        f"{escape(scammer.get('total_approved_reports', 0))}\n"
        f"<b>YD Score:</b> {escape(scammer.get('yd_score', 0))}\n"
        f"<b>Total Records:</b> {len(reports)}\n\n"
        "<i>These are user-submitted reports and should not be treated "
        "as independent proof of wrongdoing.</i>"
    )

    message_id = context.user_data.get("search_prompt_message_id")
    if message_id:
        await edit_message_panel(
            context.bot, update.effective_chat.id, message_id,
            result_text, back_keyboard()
        )
    else:
        await update.message.reply_text(
            result_text,
            reply_markup=back_keyboard(),
            parse_mode=ParseMode.HTML
        )


# =====================================================
# PUBLIC STATISTICS
# =====================================================

async def public_statistics(update, context):

    query = update.callback_query
    await query.answer()

    stats = database.get_public_stats() or {}

    text = (
        "<b>📊 Expose Mafia Statistics</b>\n\n"
        f"👥 Total Users: <b>{stats.get('total_users', 0)}</b>\n"
        f"📄 Total Reports: <b>{stats.get('total_reports', 0)}</b>\n"
        f"⏳ Pending: <b>{stats.get('pending_reports', 0)}</b>\n"
        f"✅ Approved: <b>{stats.get('approved_reports', 0)}</b>\n"
        f"❌ Rejected: <b>{stats.get('rejected_reports', 0)}</b>\n"
        f"🛡 Appeal Cleared: "
        f"<b>{stats.get('appeal_cleared_reports', 0)}</b>"
    )

    await edit_or_reply(
        query,
        text,
        back_keyboard()
    )


# =====================================================
# ADD GROUP
# =====================================================

async def add_to_group(update, context):

    query = update.callback_query
    await query.answer()

    await edit_or_reply(
        query,
        "Join our official community:",
        keyboards.add_to_group_keyboard()
    )


# =====================================================
# TEXT MESSAGE ROUTER
# =====================================================

async def process_text_message(update, context):

    message = update.effective_message
    chat = update.effective_chat
    incoming_text = (message.text or "").strip() if message else ""

    # In groups, guide users to submit scam complaints privately.
    # This keyword reply does not interfere with private report/appeal flows.
    if chat and chat.type in ("group", "supergroup"):
        if re.search(r"\b(?:scam|scammer)\b", incoming_text, flags=re.IGNORECASE):
            keyboard = InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "📝 REPORT SCAMMER",
                        url="https://t.me/Exposemafiabot",
                        style="success",
                    )
                ]
            ])
            await message.reply_text(
                "🚨 <b>Want to report a scam?</b>\n\n"
                "Please submit your complaint directly to <b>Expose Mafia</b> in private chat.\n",
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True,
            )
        return

    state = get_state(context)

    if state in [
        "username",
        "chat_id",
        "display_name",
        "amount",
        "description",
        "proof_link"
    ]:
        await process_report(update, context)
        return

    if state in [
        "appeal_description",
        "appeal_link"
    ]:
        await process_appeal(update, context)
        return

    if state == "search_scammer":
        await process_search(update, context)
        return


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_handlers(application):

    application.add_handler(
        CommandHandler("start", start)
    )

    application.add_handler(
        CommandHandler("cancel", cancel)
    )

    application.add_handler(
        CallbackQueryHandler(
            verify_membership,
            pattern=r"^check_join$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            create_report,
            pattern=r"^create_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            skip_field,
            pattern=r"^skip_field$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            select_currency,
            pattern=r"^currency_(INR|USD|USDT|EUR|GBP)$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_report,
            pattern=r"^submit_report$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            appeal_menu,
            pattern=r"^appeal_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            start_appeal,
            pattern=r"^appeal_(?!management$)[A-Za-z0-9-]+$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            submit_appeal,
            pattern=r"^submit_appeal$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            search_scammer,
            pattern=r"^search_scammer$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            public_statistics,
            pattern=r"^public_statistics$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            add_to_group,
            pattern=r"^add_to_group$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            back_to_menu,
            pattern=r"^back_to_menu$"
        )
    )

    application.add_handler(
        CallbackQueryHandler(
            cancel,
            pattern=r"^cancel$"
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            process_text_message
        )
    )
