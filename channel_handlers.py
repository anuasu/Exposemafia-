import logging
import html

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.constants import ParseMode
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# =====================================================
# HELPERS
# =====================================================

def esc(value):
    return html.escape(
        str(value if value is not None else "N/A")
    )


def get_banner(banner_type):
    try:
        return database.get_banner(banner_type)
    except Exception:
        logger.exception(
            "Unable to retrieve %s banner",
            banner_type
        )
        return None


# =====================================================
# EXPOSURE KEYBOARD
# =====================================================

def get_exposure_keyboard(report):
    buttons = []

    username = report.get("scammer_username")

    if username:
        username = str(username).lstrip("@")

        if username:
            buttons.append([
                InlineKeyboardButton(
                    "👤 View Username",
                    url=f"https://t.me/{username}"
                )
            ])

    proof_link = report.get("proof_link")

    if proof_link:
        buttons.append([
            InlineKeyboardButton(
                "📎 View Submitted Proof",
                url=proof_link
            )
        ])

    buttons.append([
        InlineKeyboardButton(
            "🛡 Official MM",
            url=config.OFFICIAL_MM_LINK
        ),
        InlineKeyboardButton(
            "🌐 Community",
            url=config.COMMUNITY_LINK
        )
    ])

    return InlineKeyboardMarkup(buttons)


# =====================================================
# EXPOSURE TEXT
# =====================================================

def build_exposure_text(report):
    report_id = esc(
        report.get("report_id") or "N/A"
    )

    username = report.get("scammer_username")
    display_name = report.get("scammer_name")
    amount = report.get("amount")
    currency = report.get("currency")
    description = report.get("description")

    username = (
        "@" + esc(str(username).lstrip("@"))
        if username
        else "Not provided"
    )

    return (
        "⚠️ <b>COMMUNITY REPORT</b>\n\n"
        f"🆔 <b>Report ID:</b> <code>{report_id}</code>\n"
        f"👤 <b>Username:</b> {username}\n"
        f"📛 <b>Display Name:</b> {esc(display_name or 'Not provided')}\n"
        f"💰 <b>Reported Amount:</b> "
        f"{esc(amount or 'Not provided')} {esc(currency or '')}\n\n"
        "📝 <b>Submitted Details:</b>\n"
        f"{esc(description or 'Not provided')}\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "⚠️ <b>Important Notice</b>\n"
        "This post contains a user-submitted allegation "
        "reviewed by the moderation team. It is not independent "
        "proof of wrongdoing. Please verify information carefully "
        "before making any decision.\n\n"
        "If you are the person named in this report, use the bot's "
        "<b>Appeal</b> option to request a review."
    )


# =====================================================
# PUBLISH EXPOSURE
# =====================================================

async def publish_exposure(context, report):
    """
    Publishes an approved report to the exposure channel.
    Returns True only when publishing and database saving succeed.
    """

    channel_id = getattr(
        config,
        "EXPOSURE_LIVE_CHANNEL_ID",
        None
    )

    if not channel_id:
        logger.error(
            "EXPOSURE_LIVE_CHANNEL_ID is not configured."
        )
        return False

    report_id = report.get("report_id")

    if not report_id:
        logger.error(
            "Cannot publish report without report_id."
        )
        return False

    try:
        banner_file_id = get_banner("exposure")

        if banner_file_id:
            message = await context.bot.send_photo(
                chat_id=channel_id,
                photo=banner_file_id,
                caption=build_exposure_text(report),
                parse_mode=ParseMode.HTML,
                reply_markup=get_exposure_keyboard(report)
            )
        else:
            message = await context.bot.send_message(
                chat_id=channel_id,
                text=build_exposure_text(report),
                parse_mode=ParseMode.HTML,
                reply_markup=get_exposure_keyboard(report),
                disable_web_page_preview=True
            )

        database.set_exposure_message_id(
            report_id,
            message.message_id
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
            "Unexpected error publishing report %s",
            report_id
        )
        return False


# =====================================================
# APPEAL CLEARED TEXT
# =====================================================

def build_appeal_cleared_text(report):
    report_id = esc(
        report.get("report_id") or "N/A"
    )

    username = report.get("scammer_username")
    display_name = report.get("scammer_name")
    chat_id = report.get("scammer_chat_id")

    username_text = (
        "@" + esc(str(username).lstrip("@"))
        if username
        else "Not provided"
    )

    return (
        "✅ <b>THIS REPORT HAS BEEN CLEARED</b>\n\n"
        f"🆔 <b>Report ID:</b> <code>{report_id}</code>\n"
        f"👤 <b>Username:</b> {username_text}\n"
        f"📛 <b>Display Name:</b> {esc(display_name or 'Not provided')}\n"
        f"🆔 <b>Chat ID:</b> <code>{esc(chat_id or 'Not provided')}</code>\n\n"
        "The appeal for this report has been reviewed and approved "
        "by the moderation team.\n\n"
        "The original allegation should no longer be treated as "
        "an active report.\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🛡 <b>Appeal Status: Approved</b>\n"
        "This update reflects the outcome of the appeal review."
    )


# =====================================================
# CLEARED KEYBOARD
# =====================================================

def get_cleared_keyboard():
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton(
                "🛡 Official MM",
                url=config.OFFICIAL_MM_LINK
            )
        ],
        [
            InlineKeyboardButton(
                "🌐 Community",
                url=config.COMMUNITY_LINK
            )
        ]
    ])


# =====================================================
# UPDATE EXPOSURE AFTER APPEAL
# =====================================================

async def publish_appeal_cleared(context, report):
    """
    Updates the existing exposure post after an appeal is approved.
    Returns True only when the channel message is successfully updated.
    """

    channel_id = getattr(
        config,
        "EXPOSURE_LIVE_CHANNEL_ID",
        None
    )

    if not channel_id:
        logger.error(
            "EXPOSURE_LIVE_CHANNEL_ID is not configured."
        )
        return False

    report_id = report.get("report_id")

    if not report_id:
        logger.error(
            "Cannot update exposure without report_id."
        )
        return False

    try:
        message_id = report.get("exposure_message_id")

        if not message_id:
            message_id = database.get_exposure_message_id(
                report_id
            )

        if not message_id:
            logger.warning(
                "No exposure message ID found for report %s",
                report_id
            )
            return False

        banner_file_id = get_banner("appeal")

        if banner_file_id:
            await context.bot.edit_message_media(
                chat_id=channel_id,
                message_id=message_id,
                media={
                    "type": "photo",
                    "media": banner_file_id,
                    "caption": build_appeal_cleared_text(report),
                    "parse_mode": ParseMode.HTML
                },
                reply_markup=get_cleared_keyboard()
            )
        else:
            await context.bot.edit_message_text(
                chat_id=channel_id,
                message_id=message_id,
                text=build_appeal_cleared_text(report),
                parse_mode=ParseMode.HTML,
                reply_markup=get_cleared_keyboard(),
                disable_web_page_preview=True
            )

        return True

    except TelegramError:
        logger.exception(
            "Failed to update exposure post for report %s",
            report_id
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected error clearing report %s",
            report_id
        )
        return False
