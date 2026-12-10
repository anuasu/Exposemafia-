import logging
from html import escape

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    InputMediaPhoto
)
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# =====================================================
# HELPERS
# =====================================================

def safe_text(value, default="N/A"):
    if value is None or str(value).strip() == "":
        return default

    return escape(str(value))


def get_profile_url(report):
    chat_id = report.get("scammer_chat_id")

    username = (
        report.get("scammer_username") or ""
    ).strip().lstrip("@")

    if chat_id:
        return f"tg://openmessage?user_id={chat_id}"

    if username:
        return f"https://t.me/{username}"

    return None


# =====================================================
# EXPOSURE KEYBOARD
# =====================================================

def get_exposure_keyboard(report):

    rows = []

    profile_url = get_profile_url(report)
    proof_link = report.get("proof_link")

    first_row = []

    if profile_url:
        first_row.append(
            InlineKeyboardButton(
                "👤 Scammer",
                url=profile_url,
                style="primary"
            )
        )

    if proof_link:
        first_row.append(
            InlineKeyboardButton(
                "📎 View Proof",
                url=proof_link,
                style="success"
            )
        )

    if first_row:
        rows.append(first_row)

    rows.append([
        InlineKeyboardButton(
            "🛡️ Official MM",
            url=config.OFFICIAL_MM_LINK,
            style="danger"
        )
    ])

    rows.append([
        InlineKeyboardButton(
            "🌐 Community",
            url=config.COMMUNITY_LINK,
            style="success"
        )
    ])

    return InlineKeyboardMarkup(rows)


# =====================================================
# EXPOSURE MESSAGE
# =====================================================

def build_exposure_text(report):

    username = (
        report.get("scammer_username") or ""
    ).strip().lstrip("@")

    username_value = (
        f"@{safe_text(username)}"
        if username
        else "N/A"
    )

    chat_id = safe_text(
        report.get("scammer_chat_id")
    )

    total_reports = report.get(
        "total_approved_reports"
    )

    if total_reports is None:
        total_reports = report.get("yd_score", 0)

    return (
        "⚠️ <b>THIS ACCOUNT IS EXPOSED</b>\n\n"

        f"👤 <b>Username:</b> {username_value}\n"
        f"🆔 <b>Chat ID:</b> {chat_id}\n"
        f"📊 <b>Total Reports:</b> "
        f"{safe_text(total_reports)}\n\n"

        "<blockquote>"
        "This account has been reported by users. "
        "<b>Expose Mafia</b> recommends reviewing the "
        "available proof before dealing with this account."
        "</blockquote>"
    )


# =====================================================
# PUBLISH EXPOSURE
# =====================================================

async def publish_exposure(context, report):

    channel_id = config.EXPOSURE_LIVE_CHANNEL_ID

    if not channel_id:
        logger.error(
            "EXPOSURE_LIVE_CHANNEL_ID is not configured."
        )
        return False

    report_id = report.get("report_id")

    if not report_id:
        logger.error(
            "Cannot publish exposure: report_id is missing."
        )
        return False

    try:
        text = build_exposure_text(report)

        banner = (
            database.get_banner("exposure")
            or getattr(config, "EXPOSURE_BANNER", "")
        )

        keyboard = get_exposure_keyboard(report)

        if banner:

            message = await context.bot.send_photo(
                chat_id=channel_id,
                photo=banner,
                caption=text,
                parse_mode="HTML",
                reply_markup=keyboard
            )

        else:

            message = await context.bot.send_message(
                chat_id=channel_id,
                text=text,
                parse_mode="HTML",
                reply_markup=keyboard,
                disable_web_page_preview=True
            )

        database.set_exposure_message_id(
            report_id,
            message.message_id
        )

        logger.info(
            "Exposure published: %s",
            report_id
        )

        return True

    except TelegramError:
        logger.exception(
            "Failed to publish exposure for report %s",
            report_id
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected exposure publication error: %s",
            report_id
        )
        return False


# =====================================================
# APPEAL CLEARED MESSAGE
# =====================================================

def build_appeal_cleared_text(report):

    username = (
        report.get("scammer_username") or ""
    ).strip().lstrip("@")

    display_name = (
        report.get("display_name")
        or report.get("scammer_display_name")
        or report.get("scammer_name")
        or "Unknown"
    )

    chat_id = report.get("scammer_chat_id")

    username_text = (
        f"@{safe_text(username)}"
        if username
        else "N/A"
    )

    return (
        "✅ <b>This guy is not a scammer</b>\n\n"

        f"👤 <b>Username:</b> {username_text}\n"
        f"📛 <b>Name:</b> {safe_text(display_name)}\n"
        f"🆔 <b>Chat ID:</b> "
        f"<code>{safe_text(chat_id)}</code>\n\n"

        "<blockquote>"
        "This account has been reviewed and cleared "
        "after appeal."
        "</blockquote>"
    )


# =====================================================
# CLEARED KEYBOARD
# =====================================================

def get_appeal_cleared_keyboard():

    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🛡️ Official MM",
                url=config.OFFICIAL_MM_LINK,
                style="success"
            )
        ],
        [
            InlineKeyboardButton(
                "🌐 Community",
                url=config.COMMUNITY_LINK,
                style="primary"
            )
        ]
    ])


# =====================================================
# UPDATE EXPOSURE AFTER APPEAL
# =====================================================

async def publish_appeal_cleared(context, report):

    report_id = report.get("report_id")
    channel_id = config.EXPOSURE_LIVE_CHANNEL_ID

    if not channel_id:
        logger.error(
            "Cannot update exposure: channel ID is missing."
        )
        return False

    if not report_id:
        logger.error(
            "Cannot update exposure: report ID is missing."
        )
        return False

    # Get original exposure message ID.
    message_id = report.get("exposure_message_id")

    if not message_id:

        try:
            message_id = database.get_exposure_message_id(
                report_id
            )

        except Exception:
            logger.exception(
                "Unable to retrieve exposure message ID: %s",
                report_id
            )
            return False

    if not message_id:
        logger.error(
            "No exposure message ID found for %s",
            report_id
        )
        return False

    cleared_text = build_appeal_cleared_text(report)
    markup = get_appeal_cleared_keyboard()

    appeal_banner = (
        database.get_banner("appeal")
        or getattr(config, "APPEAL_CLEARED_BANNER", "")
    )

    # -------------------------------------------------
    # TRY REPLACING ORIGINAL MEDIA WITH CLEARED BANNER
    # -------------------------------------------------

    if appeal_banner:

        try:
            await context.bot.edit_message_media(
                chat_id=channel_id,
                message_id=message_id,
                media=InputMediaPhoto(
                    media=appeal_banner,
                    caption=cleared_text,
                    parse_mode="HTML"
                ),
                reply_markup=markup
            )

            logger.info(
                "Appeal-cleared banner updated: %s",
                report_id
            )

            return True

        except TelegramError:
            logger.warning(
                "Media replacement unavailable for %s. "
                "Trying existing message edit.",
                report_id
            )

    # -------------------------------------------------
    # TRY PHOTO CAPTION EDIT
    # -------------------------------------------------

    try:

        await context.bot.edit_message_caption(
            chat_id=channel_id,
            message_id=message_id,
            caption=cleared_text,
            parse_mode="HTML",
            reply_markup=markup
        )

        logger.info(
            "Exposure caption updated: %s",
            report_id
        )

        return True

    except TelegramError:
        pass

    # -------------------------------------------------
    # TRY TEXT MESSAGE EDIT
    # -------------------------------------------------

    try:

        await context.bot.edit_message_text(
            chat_id=channel_id,
            message_id=message_id,
            text=cleared_text,
            parse_mode="HTML",
            reply_markup=markup,
            disable_web_page_preview=True
        )

        logger.info(
            "Exposure text updated: %s",
            report_id
        )

        return True

    except TelegramError:
        logger.exception(
            "Failed to update original exposure post: %s",
            report_id
        )

        return False

    except Exception:
        logger.exception(
            "Unexpected error while clearing report: %s",
            report_id
        )

        return False
