import logging
import html
import re
import math

from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.constants import ParseMode
from telegram.error import TelegramError
from telegram.ext import (
    ContextTypes,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    ChatMemberHandler,
    filters,
)

import config
import database
import keyboards


logger = logging.getLogger(__name__)

REPORTS_PER_PAGE = 5


# =====================================================
# HELPERS
# =====================================================

def escape(value):
    return html.escape(
        str(value if value is not None else "N/A")
    )


def get_state(context):
    return context.user_data.get("state")


def set_state(context, state):
    context.user_data["state"] = state


def clear_state(context):
    context.user_data.pop("state", None)


def back_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⬅️ Back to Menu",
                callback_data="back_to_menu"
            )
        ]
    ])


def cancel_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel",
                style="danger"
            )
        ]
    ])


def skip_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "⏭ Skip",
                callback_data="skip_field",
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


def currency_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "INR",
                callback_data="currency_INR",
                style="primary"
            ),
            InlineKeyboardButton(
                "USD",
                callback_data="currency_USD",
                style="success"
            ),
        ],
        [
            InlineKeyboardButton(
                "USDT",
                callback_data="currency_USDT",
                style="primary"
            ),
            InlineKeyboardButton(
                "EUR",
                callback_data="currency_EUR",
                style="success"
            ),
        ],
        [
            InlineKeyboardButton(
                "GBP",
                callback_data="currency_GBP",
                style="primary"
            ),
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel",
                style="danger"
            )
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


def normalize_id(value):
    if value is None:
        return None

    if isinstance(value, dict):
        value = (
            value.get("user_id")
            or value.get("moderator_id")
            or value.get("chat_id")
        )

    elif hasattr(value, "keys"):
        keys = value.keys()

        for key in (
            "user_id",
            "moderator_id",
            "chat_id"
        ):
            if key in keys:
                value = value[key]
                break

    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def row_value(row, key, default=None):
    if row is None:
        return default

    try:
        value = row.get(key, default)
    except AttributeError:
        try:
            value = row[key]
        except (KeyError, IndexError, TypeError):
            value = default

    return default if value is None else value


def get_report_id(report):
    return (
        row_value(report, "report_id")
        or row_value(report, "id")
        or "N/A"
    )


def get_reporter_name(user):
    if not user:
        return "Unknown"

    first_name = row_value(user, "first_name", "")
    username = row_value(user, "username")

    if username:
        return f"{first_name or 'User'} (@{username})"

    return first_name or "Unknown"


# =====================================================
# MESSAGE EDIT HELPERS
# =====================================================

async def edit_or_reply(
    query,
    text,
    reply_markup=None
):
    try:

        if query.message.photo:

            return await query.edit_message_caption(
                caption=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML
            )

        return await query.edit_message_text(
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError as exc:

        logger.warning(
            "Could not edit existing message: %s",
            exc
        )

        try:

            return await query.message.reply_text(
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

        except TelegramError:

            logger.exception(
                "Could not send replacement message."
            )

            return None


async def edit_saved_prompt(
    context,
    chat_id,
    message_id,
    text,
    reply_markup=None,
    is_photo=False
):

    if message_id:

        try:

            if is_photo:

                return await context.bot.edit_message_caption(
                    chat_id=chat_id,
                    message_id=message_id,
                    caption=text,
                    reply_markup=reply_markup,
                    parse_mode=ParseMode.HTML
                )

            return await context.bot.edit_message_text(
                chat_id=chat_id,
                message_id=message_id,
                text=text,
                reply_markup=reply_markup,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

        except TelegramError as exc:

            logger.warning(
                "Could not edit saved prompt: %s",
                exc
            )

    try:

        return await context.bot.send_message(
            chat_id=chat_id,
            text=text,
            reply_markup=reply_markup,
            parse_mode=ParseMode.HTML,
            disable_web_page_preview=True
        )

    except TelegramError:

        logger.exception(
            "Could not send replacement prompt."
        )

        return None


async def edit_report_prompt(
    context,
    chat_id,
    text,
    reply_markup=None
):

    message = await edit_saved_prompt(
        context=context,
        chat_id=chat_id,
        message_id=context.user_data.get(
            "report_prompt_message_id"
        ),
        text=text,
        reply_markup=reply_markup,
        is_photo=context.user_data.get(
            "report_prompt_is_photo",
            False
        )
    )

    if message:

        context.user_data["report_prompt_message_id"] = (
            message.message_id
        )

        context.user_data["report_prompt_is_photo"] = (
            bool(message.photo)
        )

    return message


async def edit_appeal_prompt(
    context,
    chat_id,
    text,
    reply_markup=None
):

    message = await edit_saved_prompt(
        context=context,
        chat_id=chat_id,
        message_id=context.user_data.get(
            "appeal_prompt_message_id"
        ),
        text=text,
        reply_markup=reply_markup,
        is_photo=context.user_data.get(
            "appeal_prompt_is_photo",
            False
        )
    )

    if message:

        context.user_data["appeal_prompt_message_id"] = (
            message.message_id
        )

        context.user_data["appeal_prompt_is_photo"] = (
            bool(message.photo)
        )

    return message


# =====================================================
# PRIVATE CHAT CHECK
# =====================================================

async def private_only(update):

    if (
        not update.effective_chat
        or update.effective_chat.type != "private"
    ):

        if update.effective_message:

            await update.effective_message.reply_text(
                "Please DM me to use this bot."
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

            logger.exception(
                "Membership check failed: %s",
                chat_id
            )

            return False

    return True


# =====================================================
# MAIN MENU
# =====================================================

async def show_main_menu(update, context):

    user = update.effective_user

    text = (
        f"Welcome <b>{escape(user.first_name)}</b>!\n\n"
        "<b>Expose Mafia</b>\n"
        "Select an option below."
    )

    if update.callback_query:

        await edit_or_reply(
            update.callback_query,
            text,
            keyboards.main_menu_keyboard()
        )

        return

    banner = (
        database.get_banner("welcome")
        or getattr(config, "WELCOME_BANNER", "")
    )

    if banner:

        try:

            await context.bot.send_photo(
                chat_id=user.id,
                photo=banner,
                caption=text,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboards.main_menu_keyboard()
            )

            return

        except TelegramError:

            logger.exception(
                "Welcome banner error."
            )

    await update.effective_message.reply_text(
        text,
        reply_markup=keyboards.main_menu_keyboard(),
        parse_mode=ParseMode.HTML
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

    joined = await check_membership(
        user.id,
        context
    )

    if not joined:

        await update.message.reply_text(
            "<b>Welcome to Expose Mafia!</b>\n\n"
            "Please join all required channels and groups "
            "to continue.",
            reply_markup=keyboards.force_join_keyboard(),
            parse_mode=ParseMode.HTML
        )

        return

    database.set_user_verified(
        user.id,
        True
    )

    await show_main_menu(
        update,
        context
    )


async def verify_membership(update, context):

    query = update.callback_query

    joined = await check_membership(
        query.from_user.id,
        context
    )

    if not joined:

        await query.answer(
            "⚠️ You haven't joined all required channels/groups yet.",
            show_alert=True
        )

        return

    await query.answer(
        "✅ Membership verified!"
    )

    database.set_user_verified(
        query.from_user.id,
        True
    )

    await show_main_menu(
        update,
        context
    )


# =====================================================
# NAVIGATION
# =====================================================

async def back_to_menu(update, context):

    query = update.callback_query

    await query.answer()

    context.user_data.clear()

    await show_main_menu(
        update,
        context
    )


async def cancel(update, context):

    context.user_data.clear()

    if update.callback_query:

        query = update.callback_query

        await query.answer()

        await edit_or_reply(
            query,
            "❌ <b>Process cancelled.</b>",
            back_keyboard()
        )

    elif update.message:

        await update.message.reply_text(
            "❌ Process cancelled.",
            reply_markup=keyboards.main_menu_keyboard()
        )


# =====================================================
# CREATE REPORT
# =====================================================

async def create_report(update, context):

    query = update.callback_query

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

    await query.answer()

    context.user_data.clear()
    context.user_data["report_data"] = {}

    context.user_data["report_prompt_message_id"] = (
        query.message.message_id
    )

    context.user_data["report_prompt_is_photo"] = (
        bool(query.message.photo)
    )

    set_state(
        context,
        "username"
    )

    await edit_report_prompt(
        context,
        query.message.chat_id,
        "<b>📝 CREATE REPORT</b>\n\n"
        "<b>Step 1/8 — Telegram Username</b>\n\n"
        "Enter the reported person's Telegram username.\n"
        "Example: @username\n\n"
        "If unavailable, you can skip this step.",
        skip_keyboard()
    )


# =====================================================
# REPORT PROCESSING
# =====================================================

async def process_report(update, context):

    state = get_state(context)

    text = (
        update.message.text or ""
    ).strip()

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    chat_id = update.effective_chat.id

    if state == "username":

        username = text.lstrip("@")

        if not re.fullmatch(
            r"[A-Za-z0-9_]{5,32}",
            username
        ):

            await edit_report_prompt(
                context,
                chat_id,
                "<b>Step 1/8 — Telegram Username</b>\n\n"
                "Invalid username. Enter a valid username or use Skip.",
                skip_keyboard()
            )

            return

        data["scammer_username"] = username

        set_state(context, "chat_id")

        await edit_report_prompt(
            context,
            chat_id,
            "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
            "Enter the reported person's numeric Telegram Chat ID.",
            cancel_keyboard()
        )

        return

    if state == "chat_id":

        try:

            chat_id_value = int(text)

            if chat_id_value == 0:
                raise ValueError

            data["scammer_chat_id"] = chat_id_value

        except ValueError:

            await edit_report_prompt(
                context,
                chat_id,
                "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
                "Invalid Chat ID. Please enter a numeric Chat ID.",
                cancel_keyboard()
            )

            return

        set_state(context, "display_name")

        await edit_report_prompt(
            context,
            chat_id,
            "<b>Step 3/8 — Display Name</b>\n\n"
            "Enter the reported person's display name.",
            cancel_keyboard()
        )

        return

    if state == "display_name":

        if not text:

            await edit_report_prompt(
                context,
                chat_id,
                "Display name cannot be empty. Please enter it.",
                cancel_keyboard()
            )

            return

        data["scammer_name"] = text[:100]

        set_state(context, "amount")

        await edit_report_prompt(
            context,
            chat_id,
            "<b>Step 4/8 — Disputed Amount</b>\n\n"
            "Enter the disputed amount.",
            cancel_keyboard()
        )

        return

    if state == "amount":

        try:

            amount = float(
                text.replace(",", "")
            )

            if amount <= 0:
                raise ValueError

            data["amount"] = amount

        except ValueError:

            await edit_report_prompt(
                context,
                chat_id,
                "<b>Step 4/8 — Disputed Amount</b>\n\n"
                "Please enter a valid amount greater than zero.",
                cancel_keyboard()
            )

            return

        set_state(context, "currency")

        await edit_report_prompt(
            context,
            chat_id,
            "<b>Step 5/8 — Currency</b>\n\n"
            "Select the currency.",
            currency_keyboard()
        )

        return

    if state == "description":

        if len(text) < 10:

            await edit_report_prompt(
                context,
                chat_id,
                "<b>Step 6/8 — Description</b>\n\n"
                "Description must contain at least 10 characters.",
                cancel_keyboard()
            )

            return

        data["description"] = text[:3000]

        set_state(context, "proof_link")

        await edit_report_prompt(
            context,
            chat_id,
            "<b>Step 7/8 — Proof Link</b>\n\n"
            "Send the Telegram link to the proof.",
            cancel_keyboard()
        )

        return

    if state == "proof_link":

        if not re.fullmatch(
            r"https://t\.me/[A-Za-z0-9_+/=?-]+",
            text
        ):

            await edit_report_prompt(
                context,
                chat_id,
                "<b>Step 7/8 — Proof Link</b>\n\n"
                "Please send a valid Telegram proof link.",
                cancel_keyboard()
            )

            return

        data["proof_link"] = text

        set_state(context, "confirm")

        await show_report_confirmation(
            update,
            context
        )

        return


# =====================================================
# SKIP FIELD
# =====================================================

async def skip_field(update, context):

    query = update.callback_query

    if get_state(context) != "username":

        await query.answer(
            "Skip is available only for Telegram username.",
            show_alert=True
        )

        return

    await query.answer()

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    data["scammer_username"] = None

    set_state(context, "chat_id")

    await edit_report_prompt(
        context,
        query.message.chat_id,
        "<b>Step 2/8 — Telegram Chat ID</b>\n\n"
        "Enter the reported person's numeric Telegram Chat ID.",
        cancel_keyboard()
    )


# =====================================================
# SELECT CURRENCY
# =====================================================

async def select_currency(update, context):

    query = update.callback_query

    currency = query.data.replace(
        "currency_",
        "",
        1
    )

    allowed = [
        "INR",
        "USD",
        "USDT",
        "EUR",
        "GBP"
    ]

    if currency not in allowed:

        await query.answer(
            "Invalid currency.",
            show_alert=True
        )

        return

    if get_state(context) != "currency":

        await query.answer(
            "This report session has expired.",
            show_alert=True
        )

        return

    await query.answer()

    data = context.user_data.setdefault(
        "report_data",
        {}
    )

    data["currency"] = currency

    set_state(context, "description")

    await edit_report_prompt(
        context,
        query.message.chat_id,
        "<b>Step 6/8 — Description</b>\n\n"
        "Enter the complete report description. "
        "Share factual information and relevant details only.",
        cancel_keyboard()
    )


# =====================================================
# REPORT CONFIRMATION
# =====================================================

async def show_report_confirmation(update, context):

    data = context.user_data.get(
        "report_data",
        {}
    )

    username = (
        data.get("scammer_username")
        or "Not provided"
    )

    text = (
        "<b>📋 REVIEW YOUR REPORT</b>\n\n"
        f"<b>Username:</b> {escape(username)}\n"
        f"<b>Chat ID:</b> {escape(data.get('scammer_chat_id'))}\n"
        f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
        f"<b>Amount:</b> {escape(data.get('amount'))} "
        f"{escape(data.get('currency'))}\n"
        f"<b>Description:</b>\n{escape(data.get('description'))}\n\n"
        f"<b>Proof:</b> {escape(data.get('proof_link'))}\n\n"
        "Submit karne ke baad report admin review mein jayegi."
    )

    await edit_report_prompt(
        context,
        update.effective_chat.id,
        text,
        report_confirmation_keyboard()
    )


# =====================================================
# REPORT REVIEWER NOTIFICATIONS
# =====================================================

async def notify_report_reviewers(
    context,
    report,
    data,
    user,
    report_id
):

    username = (
        data.get("scammer_username")
        or "Not provided"
    )

    text = (
        "🆕 <b>NEW REPORT SUBMITTED</b>\n\n"
        f"<b>Report ID:</b> <code>{escape(report_id)}</code>\n"
        f"<b>Reporter:</b> {escape(user.full_name)}\n"
        f"<b>Reporter ID:</b> <code>{user.id}</code>\n\n"
        f"<b>Reported Username:</b> {escape(username)}\n"
        f"<b>Reported Chat ID:</b> "
        f"<code>{escape(data.get('scammer_chat_id'))}</code>\n"
        f"<b>Display Name:</b> {escape(data.get('scammer_name'))}\n"
        f"<b>Amount:</b> {escape(data.get('amount'))} "
        f"{escape(data.get('currency'))}\n\n"
        f"<b>Description:</b>\n{escape(data.get('description'))}\n\n"
        f"<b>Proof Link:</b> {escape(data.get('proof_link'))}\n\n"
        "<b>Status:</b> ⏳ Pending Approval"
    )

    notification_keyboard = (
        keyboards.admin_report_notification_keyboard(report)
    )

    destinations = []

    log_channel = getattr(
        config,
        "ADMIN_LOG_CHANNEL_ID",
        None
    )

    if log_channel:
        destinations.append(log_channel)

    destinations.extend(
        getattr(config, "SUPER_ADMIN_IDS", [])
    )

    try:

        moderators = database.get_all_moderators() or []

        for moderator in moderators:

            moderator_id = normalize_id(moderator)

            if moderator_id is not None:
                destinations.append(moderator_id)

    except Exception:

        logger.exception(
            "Could not fetch moderators for report notification."
        )

    unique_destinations = []
    seen = set()

    for destination in destinations:

        normalized = normalize_id(destination)

        if normalized is None:
            continue

        if normalized in seen:
            continue

        seen.add(normalized)
        unique_destinations.append(normalized)

    successful = 0

    for destination in unique_destinations:

        try:

            await context.bot.send_message(
                chat_id=destination,
                text=text,
                reply_markup=notification_keyboard,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

            successful += 1

        except TelegramError:

            logger.exception(
                "Report notification failed for destination %s",
                destination
            )

    return successful


# =====================================================
# SUBMIT REPORT
# =====================================================

async def submit_report(update, context):

    query = update.callback_query

    if get_state(context) != "confirm":

        await query.answer(
            "Report session expired. Start again.",
            show_alert=True
        )

        return

    await query.answer()

    data = context.user_data.get(
        "report_data",
        {}
    )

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
                f"Report {report_id} could not be fetched."
            )

        successful = await notify_report_reviewers(
            context=context,
            report=report,
            data=data,
            user=query.from_user,
            report_id=report_id
        )

        context.user_data.clear()

        if successful:

            confirmation = (
                "✅ <b>Report Submitted Successfully!</b>\n\n"
                f"Report ID: <code>{escape(report_id)}</code>\n"
                "Status: Pending Approval"
            )

        else:

            confirmation = (
                "⚠️ <b>Report Saved, Notification Delayed</b>\n\n"
                f"Report ID: <code>{escape(report_id)}</code>\n"
                "Your report is saved as Pending Approval, "
                "but reviewer notifications could not be delivered."
            )

        await edit_or_reply(
            query,
            confirmation,
            back_keyboard()
        )

    except Exception:

        logger.exception(
            "Report submission failed."
        )

        await edit_or_reply(
            query,
            "❌ <b>Report submission failed.</b>\n"
            "Please try again later.",
            back_keyboard()
        )


# =====================================================
# APPEAL MENU
# =====================================================

async def appeal_menu(update, context):

    query = update.callback_query

    await query.answer()

    reports = database.get_user_reports(
        query.from_user.id
    )

    approved = [
        report
        for report in reports
        if row_value(report, "status") == "Approved"
    ]

    if not approved:

        await edit_or_reply(
            query,
            "You don't have any eligible approved reports.",
            back_keyboard()
        )

        return

    rows = []

    for report in approved:

        report_id = get_report_id(report)

        rows.append([
            InlineKeyboardButton(
                f"⚖️ Appeal {report_id}",
                callback_data=f"appeal_{report_id}"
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
        "<b>SELECT REPORT FOR APPEAL</b>",
        InlineKeyboardMarkup(rows)
    )


# =====================================================
# START APPEAL
# =====================================================

async def start_appeal(update, context):

    query = update.callback_query

    report_id = query.data.replace(
        "appeal_",
        "",
        1
    )

    report = database.get_report(report_id)

    if not report:

        await query.answer(
            "Report not found.",
            show_alert=True
        )

        return

    if row_value(report, "reporter_id") != query.from_user.id:

        await query.answer(
            "You can only appeal your own report.",
            show_alert=True
        )

        return

    if row_value(report, "status") != "Approved":

        await query.answer(
            "Only approved reports can be appealed.",
            show_alert=True
        )

        return

    await query.answer()

    context.user_data.clear()

    context.user_data["appeal_data"] = {
        "report_id": report_id
    }

    context.user_data["appeal_prompt_message_id"] = (
        query.message.message_id
    )

    context.user_data["appeal_prompt_is_photo"] = (
        bool(query.message.photo)
    )

    set_state(context, "appeal_description")

    await edit_appeal_prompt(
        context,
        query.message.chat_id,
        f"<b>⚖️ APPEAL — {escape(report_id)}</b>\n\n"
        "<b>Step 1/2 — Appeal Reason</b>\n\n"
        "Apni appeal ka reason isi chat mein message karke bhejein.",
        cancel_keyboard()
    )


# =====================================================
# APPEAL TEXT PROCESSING
# =====================================================

async def process_appeal(update, context):

    state = get_state(context)

    text = (
        update.message.text or ""
    ).strip()

    data = context.user_data.setdefault(
        "appeal_data",
        {}
    )

    chat_id = update.effective_chat.id

    if state == "appeal_description":

        if len(text) < 10:

            await edit_appeal_prompt(
                context,
                chat_id,
                "<b>Step 1/2 — Appeal Reason</b>\n\n"
                "Reason minimum 10 characters ka hona chahiye.",
                cancel_keyboard()
            )

            return

        data["description"] = text[:3000]

        set_state(context, "appeal_link")

        await edit_appeal_prompt(
            context,
            chat_id,
            "<b>⚖️ APPEAL</b>\n\n"
            "<b>Step 2/2 — Exposure Link</b>\n\n"
            "Ab apne exposure post ka Telegram link bhejein.",
            cancel_keyboard()
        )

        return

    if state == "appeal_link":

        if not re.fullmatch(
            r"https://t\.me/[A-Za-z0-9_+/=?-]+",
            text
        ):

            await edit_appeal_prompt(
                context,
                chat_id,
                "<b>Step 2/2 — Exposure Link</b>\n\n"
                "Valid Telegram post link bhejein.",
                cancel_keyboard()
            )

            return

        data["exposure_link"] = text

        set_state(context, "appeal_confirm")

        await edit_appeal_prompt(
            context,
            chat_id,
            "<b>⚖️ CONFIRM APPEAL</b>\n\n"
            f"<b>Report ID:</b> {escape(data.get('report_id'))}\n"
            f"<b>Reason:</b>\n{escape(data.get('description'))}\n\n"
            f"<b>Exposure Link:</b> {escape(text)}\n\n"
            "Submit your appeal?",
            appeal_confirmation_keyboard()
        )


# =====================================================
# APPEAL NOTIFICATIONS
# =====================================================

async def notify_appeal_reviewers(
    context,
    appeal_id,
    data,
    user
):

    text = (
        "📩 <b>NEW APPEAL SUBMITTED</b>\n\n"
        f"<b>Appeal ID:</b> <code>{escape(appeal_id)}</code>\n"
        f"<b>Report ID:</b> <code>{escape(data['report_id'])}</code>\n"
        f"<b>User:</b> {escape(user.full_name)}\n"
        f"<b>User ID:</b> <code>{user.id}</code>\n\n"
        f"<b>Description:</b>\n{escape(data['description'])}\n\n"
        f"<b>Exposure Link:</b> {escape(data['exposure_link'])}\n\n"
        "<b>Status:</b> ⏳ Pending"
    )

    keyboard = keyboards.appeal_review_keyboard(
        appeal_id
    )

    destinations = []

    log_channel = getattr(
        config,
        "ADMIN_LOG_CHANNEL_ID",
        None
    )

    if log_channel:
        destinations.append(log_channel)

    destinations.extend(
        getattr(config, "SUPER_ADMIN_IDS", [])
    )

    try:

        moderators = database.get_all_moderators() or []

        for moderator in moderators:

            moderator_id = normalize_id(moderator)

            if moderator_id is not None:
                destinations.append(moderator_id)

    except Exception:

        logger.exception(
            "Could not fetch moderators for appeal notification."
        )

    unique_destinations = list(dict.fromkeys(
        normalize_id(item)
        for item in destinations
        if normalize_id(item) is not None
    ))

    successful = 0

    for destination in unique_destinations:

        try:

            await context.bot.send_message(
                chat_id=destination,
                text=text,
                reply_markup=keyboard,
                parse_mode=ParseMode.HTML,
                disable_web_page_preview=True
            )

            successful += 1

        except TelegramError:

            logger.exception(
                "Appeal notification failed for %s",
                destination
            )

    return successful


# =====================================================
# SUBMIT APPEAL
# =====================================================

async def submit_appeal(update, context):

    query = update.callback_query

    if get_state(context) != "appeal_confirm":

        await query.answer(
            "Appeal session expired. Please start again.",
            show_alert=True
        )

        return

    data = context.user_data.get(
        "appeal_data",
        {}
    )

    required = [
        "report_id",
        "description",
        "exposure_link"
    ]

    if any(not data.get(key) for key in required):

        await query.answer(
            "Appeal information is incomplete.",
            show_alert=True
        )

        return

    report = database.get_report(
        data["report_id"]
    )

    if (
        not report
        or row_value(report, "reporter_id") != query.from_user.id
        or row_value(report, "status") != "Approved"
    ):

        await query.answer(
            "This report is no longer eligible for appeal.",
            show_alert=True
        )

        return

    await query.answer()

    try:

        appeal_id = database.create_appeal(
            report_id=data["report_id"],
            user_id=query.from_user.id,
            description=data["description"],
            exposure_link=data["exposure_link"]
        )

        successful = await notify_appeal_reviewers(
            context=context,
            appeal_id=appeal_id,
            data=data,
            user=query.from_user
        )

        context.user_data.clear()

        if successful:

            confirmation = (
                "✅ <b>APPEAL SUBMITTED SUCCESSFULLY!</b>\n\n"
                f"<b>Appeal ID:</b> <code>{escape(appeal_id)}</code>\n"
                "<b>Status:</b> Pending"
            )

        else:

            confirmation = (
                "⚠️ <b>APPEAL SAVED</b>\n\n"
                f"<b>Appeal ID:</b> <code>{escape(appeal_id)}</code>\n"
                "<b>Status:</b> Pending\n\n"
                "Reviewer notifications could not be delivered."
            )

        await edit_or_reply(
            query,
            confirmation,
            back_keyboard()
        )

    except ValueError as exc:

        logger.warning(
            "Appeal rejected for user %s: %s",
            query.from_user.id,
            exc
        )

        await edit_or_reply(
            query,
            "⚠️ <b>Appeal could not be submitted.</b>\n\n"
            f"{escape(exc)}",
            back_keyboard()
        )

    except Exception:

        logger.exception(
            "Appeal submission failed for user %s",
            query.from_user.id
        )

        await edit_or_reply(
            query,
            "❌ <b>Appeal submission failed.</b>\n\n"
            "Please try again later.",
            back_keyboard()
        )


# =====================================================
# SEARCH USER
# =====================================================

async def search_scammer(update, context):

    query = update.callback_query

    await query.answer()

    set_state(context, "search_scammer")

    await edit_or_reply(
        query,
        "<b>🔎 SEARCH USER</b>\n\n"
        "Username ya Telegram Chat ID enter karein.\n\n"
        "Example: @username",
        cancel_keyboard()
    )


def search_by_username(username):

    conn = database.get_connection()

    try:

        normalized = username.lstrip("@").lower()

        row = conn.execute(
            """
            SELECT *
            FROM scammers
            WHERE LOWER(REPLACE(username, '@', '')) = ?
            ORDER BY id ASC
            LIMIT 1
            """,
            (normalized,)
        ).fetchone()

        return dict(row) if row else None

    finally:
        conn.close()


async def process_search(update, context):

    value = (
        update.message.text or ""
    ).strip()

    clear_state(context)

    scammer = None

    try:

        if value.lstrip("-").isdigit():

            scammer = database.get_scammer_by_chat_id(
                int(value)
            )

        else:

            username = value.lstrip("@")

            if re.fullmatch(
                r"[A-Za-z0-9_]{5,32}",
                username
            ):

                scammer = search_by_username(username)

    except Exception:

        logger.exception(
            "Scammer search failed."
        )

    if not scammer:

        await update.message.reply_text(
            "No matching record found.",
            reply_markup=keyboards.main_menu_keyboard()
        )

        return

    reports = database.get_scammer_reports(
        scammer["id"]
    ) or []

    context.user_data["last_scammer_id"] = scammer["id"]

    username = scammer.get("username") or "Not provided"

    result_text = (
        "<b>📋 REPORT SEARCH RESULT</b>\n\n"
        f"<b>Username:</b> {escape(username)}\n"
        f"<b>Display Name:</b> {escape(scammer.get('display_name'))}\n"
        f"<b>Approved Reports:</b> "
        f"{escape(scammer.get('total_approved_reports', 0))}\n"
        f"<b>YD Score:</b> {escape(scammer.get('yd_score', 0))}\n"
        f"<b>Total Reports:</b> {len(reports)}\n\n"
        "<i>Reports are user-submitted allegations and are not "
        "independent proof of wrongdoing.</i>"
    )

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "📂 Show All Reports",
                callback_data=f"show_scam_reports:{scammer['id']}:0",
                style="primary"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="back_to_menu",
                style="danger"
            )
        ]
    ])

    await update.message.reply_text(
        result_text,
        reply_markup=markup,
        parse_mode=ParseMode.HTML,
        disable_web_page_preview=True
    )


# =====================================================
# SHOW ALL REPORTS
# =====================================================

async def show_all_scammer_reports(update, context):

    query = update.callback_query

    await query.answer()

    try:

        _, scammer_id, page = query.data.split(":")

        scammer_id = int(scammer_id)
        page = int(page)

    except (ValueError, TypeError):

        await query.answer(
            "Invalid page request.",
            show_alert=True
        )

        return

    scammer = database.get_scammer(scammer_id)

    if not scammer:

        await edit_or_reply(
            query,
            "No matching record found.",
            back_keyboard()
        )

        return

    reports = database.get_scammer_reports(
        scammer_id
    ) or []

    if not reports:

        await edit_or_reply(
            query,
            "<b>📂 ALL REPORTS</b>\n\n"
            "No reports found for this user.",
            back_keyboard()
        )

        return

    total = len(reports)
    total_pages = max(
        1,
        math.ceil(total / REPORTS_PER_PAGE)
    )

    page = max(
        0,
        min(page, total_pages - 1)
    )

    start_index = page * REPORTS_PER_PAGE

    page_reports = reports[
        start_index:start_index + REPORTS_PER_PAGE
    ]

    username = row_value(
        scammer,
        "username",
        "Not provided"
    )

    text = (
        "<b>📂 ALL REPORTS</b>\n"
        f"<b>User:</b> {escape(username)}\n"
        f"<b>Total Reports:</b> {total}\n"
        f"<b>Page:</b> {page + 1}/{total_pages}\n\n"
    )

    for index, report in enumerate(
        page_reports,
        start=start_index + 1
    ):

        report_id = get_report_id(report)

        reporter_id = row_value(
            report,
            "reporter_id"
        )

        reporter = None

        if reporter_id is not None:

            try:

                reporter = database.get_user(
                    reporter_id
                )

            except Exception:

                logger.exception(
                    "Could not fetch reporter %s",
                    reporter_id
                )

        reporter_name = get_reporter_name(reporter)

        created_at = row_value(
            report,
            "created_at",
            "N/A"
        )

        status = row_value(
            report,
            "status",
            "Pending Approval"
        )

        proof_link = row_value(
            report,
            "proof_link",
            "Not provided"
        )

        description = row_value(
            report,
            "description",
            "Not provided"
        )

        amount = row_value(
            report,
            "amount",
            "N/A"
        )

        currency = row_value(
            report,
            "currency",
            ""
        )

        text += (
            f"<b>{index}. Report ID:</b> "
            f"<code>{escape(report_id)}</code>\n"
            f"<b>Date:</b> {escape(created_at)}\n"
            f"<b>Reporter:</b> {escape(reporter_name)}\n"
            f"<b>Reporter ID:</b> <code>{escape(reporter_id)}</code>\n"
            f"<b>Status:</b> {escape(status)}\n"
            f"<b>Amount:</b> {escape(amount)} {escape(currency)}\n"
            f"<b>Description:</b> {escape(description)}\n"
            f"<b>Proof:</b> {escape(proof_link)}\n\n"
            "━━━━━━━━━━━━━━━━━━\n\n"
        )

    rows = []

    navigation = []

    if page > 0:

        navigation.append(
            InlineKeyboardButton(
                "⬅️ Previous",
                callback_data=(
                    f"show_scam_reports:{scammer_id}:{page - 1}"
                )
            )
        )

    if page < total_pages - 1:

        navigation.append(
            InlineKeyboardButton(
                "Next ➡️",
                callback_data=(
                    f"show_scam_reports:{scammer_id}:{page + 1}"
                )
            )
        )

    if navigation:
        rows.append(navigation)

    rows.append([
        InlineKeyboardButton(
            "❌ Cancel",
            callback_data="back_to_menu",
            style="danger"
        )
    ])

    # Keep the Telegram message within its size limit.
    if len(text) > 3900:
        text = text[:3800] + "\n\n<i>Page content shortened.</i>"

    await edit_or_reply(
        query,
        text,
        InlineKeyboardMarkup(rows)
    )


# =====================================================
# PUBLIC STATISTICS
# =====================================================

async def public_statistics(update, context):

    query = update.callback_query

    await query.answer()

    stats = database.get_public_stats() or {}

    text = (
        "<b>📊 EXPOSE MAFIA STATISTICS</b>\n\n"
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

    bot_username = getattr(
        config,
        "BOT_USERNAME",
        "sfmafiabot"
    ).lstrip("@")

    add_group_url = (
        f"https://t.me/{bot_username}?startgroup=true"
    )

    markup = InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "➕ ADD BOT TO GROUP",
                url=add_group_url,
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "⬅️ Back to Menu",
                callback_data="back_to_menu"
            )
        ]
    ])

    await edit_or_reply(
        query,
        "<b>👥 ADD EXPOSE MAFIA TO YOUR GROUP</b>\n\n"
        "Use the button below to select a Telegram group "
        "and add the bot.\n\n"
        "Make sure the bot has the permissions required "
        "for your intended group features.",
        markup
    )


# =====================================================
# GROUP REGISTRATION
# =====================================================

async def track_group_membership(update, context):

    member_update = update.my_chat_member

    if not member_update:
        return

    chat = member_update.chat

    if chat.type not in ["group", "supergroup"]:
        return

    old_status = member_update.old_chat_member.status
    new_status = member_update.new_chat_member.status

    active_statuses = [
        "member",
        "administrator"
    ]

    if new_status not in active_statuses:
        return

    if old_status in active_statuses:
        return

    group_link = ""

    try:

        full_chat = await context.bot.get_chat(
            chat.id
        )

        group_link = (
            getattr(full_chat, "invite_link", None)
            or ""
        )

    except TelegramError:

        logger.warning(
            "Could not retrieve group link for %s",
            chat.id
        )

    try:

        database.add_group(
            group_id=chat.id,
            group_name=chat.title or "Unknown Group",
            group_link=group_link
        )

        logger.info(
            "Group registered: %s (%s)",
            chat.title,
            chat.id
        )

    except Exception:

        logger.exception(
            "Could not save group %s",
            chat.id
        )


# =====================================================
# TEXT MESSAGE ROUTER
# =====================================================

async def process_text_message(update, context):

    if (
        not update.effective_chat
        or update.effective_chat.type != "private"
    ):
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

        await process_report(
            update,
            context
        )

        return

    if state in [
        "appeal_description",
        "appeal_link"
    ]:

        await process_appeal(
            update,
            context
        )

        return

    if state == "search_scammer":

        await process_search(
            update,
            context
        )

        return


# =====================================================
# REGISTER HANDLERS
# =====================================================

def register_handlers(application):

    application.add_handler(
        CommandHandler(
            "start",
            start
        )
    )

    application.add_handler(
        CommandHandler(
            "cancel",
            cancel
        )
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
            pattern=r"^appeal_[A-Za-z0-9-]+$"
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
            show_all_scammer_reports,
            pattern=r"^show_scam_reports:\d+:\d+$"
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
        ChatMemberHandler(
            track_group_membership,
            ChatMemberHandler.MY_CHAT_MEMBER
        )
    )

    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND,
            process_text_message
        )
    )

    logger.info(
        "User handlers registered successfully."
    )
