import logging
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# -------------------- EXPOSURE KEYBOARD --------------------

def get_exposure_keyboard(report):
    buttons = []

    scammer_chat_id = report.get("scammer_chat_id")
    username = (report.get("scammer_username") or "").strip().lstrip("@")
    scammer_label = f"@{username}" if username else f"ID: {scammer_chat_id or 'N/A'}"

    if scammer_chat_id:
        scammer_url = f"tg://openmessage?user_id={scammer_chat_id}"
    elif username:
        scammer_url = f"https://t.me/{username}"
    else:
        scammer_url = None

    first_row = []
    if scammer_url:
        first_row.append(InlineKeyboardButton(
            f"👤 {scammer_label}", url=scammer_url, style="primary"
        ))

    proof_link = report.get("proof_link")
    if proof_link:
        first_row.append(InlineKeyboardButton(
            "📎 View Proof", url=proof_link, style="success"
        ))
    if first_row:
        buttons.append(first_row)

    buttons.append([
        InlineKeyboardButton("🛡 Official MM", url=config.OFFICIAL_MM_LINK, style="primary"),
        InlineKeyboardButton("🌐 Community", url=config.COMMUNITY_LINK, style="success")
    ])
    return InlineKeyboardMarkup(buttons)


# -------------------- EXPOSURE MESSAGE --------------------

def build_exposure_text(report):
    raw_report_id = str(report.get("report_id") or report.get("id") or "")
    # Public-facing IDs use the short EV format, e.g. #EV 06.
    digits = "".join(ch for ch in raw_report_id if ch.isdigit())
    if not digits:
        digits = str(report.get("id") or "")
    try:
        public_report_id = f"EV {int(digits):02d}"
    except (TypeError, ValueError):
        public_report_id = "EV N/A"

    username = (report.get("scammer_username") or "").strip().lstrip("@")
    chat_id = report.get("scammer_chat_id") or "Not Available"
    username_line = f"👤 @{escape(username)}" if username else "👤 Username: Not Available"
    return (
        f"{username_line}\n"
        f"🔢 Chat ID: {escape(str(chat_id))}\n"
        f"🆔 #{escape(public_report_id)}\n\n"
        "⚠️ This account has been exposed by Expose Mafia.\n"
        "Do not deal with this account. Please verify the available information before making any decision."
    )


# -------------------- PUBLISH EXPOSURE --------------------

async def publish_exposure(context, report):
    """Publish the concise approved report card with optional banner."""
    if not config.EXPOSURE_LIVE_CHANNEL_ID:
        logger.error("EXPOSURE_LIVE_CHANNEL_ID is not configured.")
        return False

    try:
        text = build_exposure_text(report)
        banner = database.get_banner("exposure") or getattr(config, "EXPOSURE_BANNER", "")
        if banner:
            message = await context.bot.send_photo(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                photo=banner,
                caption=text,
                parse_mode="HTML",
                reply_markup=get_exposure_keyboard(report)
            )
        else:
            message = await context.bot.send_message(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                text=text,
                parse_mode="HTML",
                reply_markup=get_exposure_keyboard(report),
                disable_web_page_preview=True
            )

        database.set_exposure_message_id(report["id"], message.message_id)
        return True
    except TelegramError:
        logger.exception("Failed to publish exposure for report %s", report.get("id"))
        return False
    except Exception:
        logger.exception("Unexpected exposure publication error for report %s", report.get("id"))
        return False


# -------------------- APPEAL CLEARED MESSAGE --------------------

def build_appeal_cleared_text(report):
    report_id = report.get("id", "N/A")

    return (
        "✅ *REPORT CLEARED AFTER APPEAL*\n\n"
        f"🆔 Report ID: `{report_id}`\n\n"
        "The appeal for this report has been reviewed and approved "
        "by the moderation team.\n\n"
        "The original allegation should no longer be treated as "
        "an active report.\n\n"
        "━━━━━━━━━━━━━━━━━━\n"
        "🛡 This update reflects the outcome of the appeal review."
    )


# -------------------- UPDATE EXPOSURE AFTER APPEAL --------------------

async def publish_appeal_cleared(context, report):
    """
    Edits the existing exposure post after an appeal is approved.
    """

    message_id = report.get("exposure_message_id")

    if not message_id:
        logger.warning(
            "No exposure message ID found for report %s",
            report.get("id")
        )
        return False

    try:
        markup = InlineKeyboardMarkup([
            [InlineKeyboardButton("🛡 Official MM", url=config.OFFICIAL_MM_LINK)],
            [InlineKeyboardButton("🌐 Community", url=config.COMMUNITY_LINK)]
        ])
        appeal_banner = database.get_banner("appeal") or getattr(config, "APPEAL_CLEARED_BANNER", "")

        if appeal_banner:
            # Replace the image as well as the caption when the original exposure post is a photo.
            try:
                await context.bot.edit_message_media(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    media=InputMediaPhoto(
                        media=appeal_banner,
                        caption=build_appeal_cleared_text(report),
                        parse_mode="Markdown"
                    ),
                    reply_markup=markup
                )
            except TelegramError:
                # Older exposure posts may be text-only; update their text instead.
                await context.bot.edit_message_text(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    text=build_appeal_cleared_text(report),
                    parse_mode="Markdown",
                    reply_markup=markup,
                    disable_web_page_preview=True
                )
        else:
            await context.bot.edit_message_caption(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                message_id=message_id,
                caption=build_appeal_cleared_text(report),
                parse_mode="Markdown",
                reply_markup=markup
            )

        return True

    except TelegramError:
        logger.exception(
            "Failed to edit exposure post for report %s",
            report.get("id")
        )
        return False

    except Exception:
        logger.exception(
            "Unexpected error while clearing report %s",
            report.get("id")
        )
        return False
