import logging
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto
from telegram.error import TelegramError

import config
import database


logger = logging.getLogger(__name__)


# -------------------- EXPOSURE KEYBOARD --------------------

def get_exposure_keyboard(report):
    """Build the four-button layout used on the original exposure card."""
    rows = []

    chat_id = report.get("scammer_chat_id")
    username = (report.get("scammer_username") or "").strip().lstrip("@")

    if chat_id:
        profile_url = f"tg://openmessage?user_id={chat_id}"
    elif username:
        profile_url = f"https://t.me/{username}"
    else:
        profile_url = None

    # Row 1: Profile and proof side by side.
    first_row = []
    if profile_url:
        first_row.append(InlineKeyboardButton(
            "👤 View Profile", url=profile_url, style="primary"
        ))

    proof_link = report.get("proof_link")
    if proof_link:
        first_row.append(InlineKeyboardButton(
            "📎 View Proof", url=proof_link, style="success"
        ))
    if first_row:
        rows.append(first_row)

    # Keep Official MM and Community on separate full-width rows.
    rows.append([
        InlineKeyboardButton(
            "🛡️ Official MM", url=config.OFFICIAL_MM_LINK, style="danger"
        )
    ])
    rows.append([
        InlineKeyboardButton(
            "🌐 Community", url=config.COMMUNITY_LINK, style="success"
        )
    ])
    return InlineKeyboardMarkup(rows)


# -------------------- EXPOSURE MESSAGE --------------------

def build_exposure_text(report):
    """Return the original professional exposure-card caption."""
    username = (report.get("scammer_username") or "").strip().lstrip("@")
    username_value = f"@{escape(username)}" if username else "N/A"
    chat_id = report.get("scammer_chat_id") or "N/A"

    # get_report() supplies this count after the report is approved.
    total_reports = report.get("total_approved_reports")
    if total_reports is None:
        total_reports = report.get("yd_score", 0)

    return (
        "⚠️ <b>THIS ACCOUNT IS EXPOSED</b>\n\n"
        f"👤 <b>Username:</b> {username_value}\n"
        f"🆔 <b>Chat ID:</b> {escape(str(chat_id))}\n"
        f"📊 <b>Total Reports:</b> {escape(str(total_reports))}\n\n"
        "<blockquote>This account has been reported and exposed by "
        "<b>Expose Mafia</b>. Please review and verify the available proof "
        "before dealing with this account.</blockquote>"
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

        # Store against the public report_id, not the internal integer ID.
        database.set_exposure_message_id(report["report_id"], message.message_id)
        return True
    except TelegramError:
        logger.exception("Failed to publish exposure for report %s", report.get("id"))
        return False
    except Exception:
        logger.exception("Unexpected exposure publication error for report %s", report.get("id"))
        return False


# -------------------- APPEAL CLEARED MESSAGE --------------------

def build_appeal_cleared_text(report):
    """Build the requested cleared notice with username, name and chat ID."""
    username = (report.get("scammer_username") or "").strip().lstrip("@")
    display_name = (
        report.get("display_name")
        or report.get("scammer_display_name")
        or report.get("scammer_name")
        or "Unknown"
    )
    chat_id = report.get("scammer_chat_id") or "N/A"
    username_text = f"@{escape(username)}" if username else "N/A"
    return (
        "✅ <b>This guy is not a scammer</b>\n\n"
        f"<b>Username:</b> {username_text}\n"
        f"<b>Name:</b> {escape(str(display_name))}\n"
        f"<b>Chat ID:</b> <code>[{escape(str(chat_id))}]</code>\n\n"
        "This account has been reviewed and cleared after appeal."
    )


# -------------------- UPDATE EXPOSURE AFTER APPEAL --------------------

async def publish_appeal_cleared(context, report):
    """Replace the original exposure card with the appeal-cleared banner."""
    message_id = report.get("exposure_message_id")
    if not message_id:
        # Recover from the database by the public report ID if the report dict
        # did not include the stored message ID.
        message_id = database.get_exposure_message_id(report.get("report_id"))

    if not message_id:
        logger.error(
            "Cannot update exposure post: no stored message ID for report %s",
            report.get("report_id")
        )
        return False

    markup = InlineKeyboardMarkup([
        [InlineKeyboardButton("🛡️ OFFICIAL MM", url=config.OFFICIAL_MM_LINK, style="success")],
        [InlineKeyboardButton("🌐 COMMUNITY", url=config.COMMUNITY_LINK, style="primary")]
    ])
    cleared_text = build_appeal_cleared_text(report)
    appeal_banner = database.get_banner("appeal") or getattr(
        config, "APPEAL_CLEARED_BANNER", ""
    )

    try:
        if appeal_banner:
            try:
                await context.bot.edit_message_media(
                    chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                    message_id=message_id,
                    media=InputMediaPhoto(
                        media=appeal_banner,
                        caption=cleared_text,
                        parse_mode="HTML"
                    ),
                    reply_markup=markup
                )
                return True
            except TelegramError:
                logger.exception(
                    "Could not replace exposure media for report %s; trying caption/text edit",
                    report.get("report_id")
                )

        # Existing exposure posts may be photos or text-only messages.
        try:
            await context.bot.edit_message_caption(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                message_id=message_id,
                caption=cleared_text,
                parse_mode="HTML",
                reply_markup=markup
            )
        except TelegramError:
            await context.bot.edit_message_text(
                chat_id=config.EXPOSURE_LIVE_CHANNEL_ID,
                message_id=message_id,
                text=cleared_text,
                parse_mode="HTML",
                reply_markup=markup,
                disable_web_page_preview=True
            )
        return True

    except TelegramError:
        logger.exception(
            "Failed to update exposure post for report %s",
            report.get("report_id")
        )
        return False
    except Exception:
        logger.exception(
            "Unexpected error while clearing report %s",
            report.get("report_id")
        )
        return False

