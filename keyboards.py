# ==========================================
# EXPOSE MAFIA - KEYBOARDS
# ==========================================

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
import config


# ==========================================
# BUTTON HELPERS
# ==========================================

def button(text, callback=None, url=None, style=None):
    """
    Telegram button helper.
    'style' is accepted for compatibility but not passed to
    InlineKeyboardButton because unsupported styles can cause errors.
    """
    if url:
        return InlineKeyboardButton(text, url=url)

    if callback:
        return InlineKeyboardButton(text, callback_data=callback)

    return InlineKeyboardButton(text, callback_data="noop")


def markup(rows):
    return InlineKeyboardMarkup(rows)


# ==========================================
# FORCE JOIN
# ==========================================

def force_join_keyboard():
    return markup([
        [button("📢 MAIN CHANNEL", url=config.MAIN_CHANNEL_LINK)],
        [button("🛡 EXPOSE MAFIA", url=config.EXPOSE_CHANNEL_LINK)],
        [button("👥 MAIN GROUP", url=config.MAIN_GROUP_LINK)],
        [button("✅ CHECK MEMBERSHIP", callback="check_join")]
    ])


get_force_join_keyboard = force_join_keyboard


# ==========================================
# PUBLIC MAIN MENU
# ==========================================

def main_menu_keyboard():

    bot_username = getattr(config, "BOT_USERNAME", "sfmafiabot")
    bot_username = bot_username.lstrip("@")

    add_group_url = (
        f"https://t.me/{bot_username}?startgroup=true"
    )

    return markup([
        [
            button("📊 STATISTICS", callback="public_statistics")
        ],
        [
            button("📝 CREATE REPORT", callback="create_report")
        ],
        [
            button("⚖️ APPEAL", callback="appeal_menu"),
            button("🔎 SEARCH USERNAME", callback="search_scammer")
        ],
        [
            button("➕ ADD BOT IN YOUR GROUP", url=add_group_url)
        ],
        [
            button("🛡 OFFICIAL MM", url=config.OFFICIAL_MM_LINK)
        ]
    ])


get_main_menu = main_menu_keyboard


# ==========================================
# BACK / CANCEL
# ==========================================

def back_button(callback="back_to_menu"):
    return [
        button("⬅️ BACK", callback=callback)
    ]


def cancel_keyboard():
    return markup([
        [button("✖️ CANCEL", callback="cancel")]
    ])


def back_cancel_keyboard(back_callback="back_to_menu"):
    return markup([
        [
            button("⬅️ BACK", callback=back_callback),
            button("✖️ CANCEL", callback="cancel")
        ]
    ])


def close_keyboard():
    return markup([
        [button("✖️ CLOSE", callback="close_admin")]
    ])


# ==========================================
# PUBLIC STATISTICS
# ==========================================

def public_statistics_keyboard():
    return markup([
        [button("🔄 REFRESH STATISTICS", callback="public_statistics")],
        back_button()
    ])


# ==========================================
# REPORT FORM
# ==========================================

def report_skip_keyboard():
    return markup([
        [button("⏭ SKIP THIS STEP", callback="skip_field")],
        [button("✖️ CANCEL REPORT", callback="cancel")]
    ])


def currency_keyboard():
    currencies = [
        ["INR", "USD"],
        ["USDT", "EUR"],
        ["GBP"]
    ]

    rows = []

    for currency_row in currencies:
        rows.append([
            button(
                currency,
                callback=f"currency_{currency}"
            )
            for currency in currency_row
        ])

    rows.append([
        button("✖️ CANCEL", callback="cancel")
    ])

    return markup(rows)


def report_confirmation_keyboard():
    return markup([
        [button("✅ SUBMIT REPORT", callback="submit_report")],
        [button("✖️ CANCEL", callback="cancel")]
    ])


# ==========================================
# APPEAL MENU
# ==========================================

def appeal_list_keyboard(reports):
    rows = []

    for report in reports:
        report_id = report.get("report_id")

        if not report_id:
            continue

        rows.append([
            button(
                f"📄 {report_id}",
                callback=f"appeal_{report_id}"
            )
        ])

    rows.append(back_button())

    return markup(rows)


def appeal_confirmation_keyboard():
    return markup([
        [button("✅ SUBMIT APPEAL", callback="submit_appeal")],
        [button("✖️ CANCEL", callback="cancel")]
    ])


def appeal_review_keyboard(appeal_id):
    return markup([
        [
            button(
                "✅ APPROVE APPEAL",
                callback=f"approve_appeal_{appeal_id}"
            )
        ],
        [
            button(
                "❌ REJECT APPEAL",
                callback=f"reject_appeal_{appeal_id}"
            )
        ],
        [
            button(
                "📄 VIEW RELATED REPORT",
                callback=f"view_appeal_report_{appeal_id}"
            )
        ]
    ])


# ==========================================
# SEARCH
# ==========================================

def search_keyboard():
    return markup([
        [button("⬅️ MAIN MENU", callback="back_to_menu")]
    ])


# ==========================================
# ADD BOT TO GROUP
# ==========================================

def add_to_group_keyboard():

    bot_username = getattr(config, "BOT_USERNAME", "sfmafiabot")
    bot_username = bot_username.lstrip("@")

    add_group_url = (
        f"https://t.me/{bot_username}?startgroup=true"
    )

    return markup([
        [
            button(
                "➕ ADD EXPOSE MAFIA BOT",
                url=add_group_url
            )
        ],
        back_button()
    ])


# ==========================================
# ADMIN PANEL
# ==========================================

def admin_panel_keyboard(super_admin=True):

    rows = [
        [button("📊 DASHBOARD", callback="dashboard")],
        [button("📋 REPORT MANAGEMENT", callback="report_management")],
        [button("⚖️ APPEAL MANAGEMENT", callback="appeal_management")],
        [button("📢 BROADCAST", callback="broadcast_menu")]
    ]

    if super_admin:
        rows.extend([
            [button("🛡 MODERATOR MANAGEMENT", callback="admin_management")],
            [button("🖼 BANNER MANAGEMENT", callback="banner_management")],
            [button("👥 GROUP MANAGEMENT", callback="group_management")],
            [button("💾 BACKUP & RESTORE", callback="backup_menu")]
        ])

    rows.append([
        button("✖️ CLOSE PANEL", callback="close_admin")
    ])

    return markup(rows)


admin_keyboard = admin_panel_keyboard
get_admin_keyboard = admin_panel_keyboard


# ==========================================
# ADMIN DASHBOARD
# ==========================================

def dashboard_keyboard():
    return markup([
        [button("🔄 REFRESH", callback="dashboard")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


# ==========================================
# REPORT MANAGEMENT
# ==========================================

def report_management_keyboard():
    return markup([
        [button("⏳ PENDING REPORTS", callback="pending_reports")],
        [button("✅ APPROVED REPORTS", callback="approved_reports")],
        [button("❌ REJECTED REPORTS", callback="rejected_reports")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


def report_review_keyboard(report_id):
    return markup([
        [
            button("✅ APPROVE", callback=f"approve_report_{report_id}"),
            button("❌ REJECT", callback=f"reject_report_{report_id}")
        ],
        [
            button("📄 VIEW DETAILS", callback=f"view_report_{report_id}")
        ],
        [
            button("⬅️ REPORT LIST", callback="pending_reports")
        ]
    ])


def admin_report_notification_keyboard(report):

    report_id = report.get("report_id")
    proof_link = report.get("proof_link")

    rows = [
        [
            button(
                "✅ APPROVE REPORT",
                callback=f"approve_report_{report_id}"
            )
        ],
        [
            button(
                "❌ REJECT REPORT",
                callback=f"reject_report_{report_id}"
            )
        ],
        [
            button(
                "📄 VIEW FULL DETAILS",
                callback=f"view_report_{report_id}"
            )
        ],
        [
            button(
                "👤 VIEW REPORTER",
                callback=f"view_reporter_{report_id}"
            )
        ]
    ]

    if proof_link and proof_link.startswith(("https://", "http://")):
        rows.append([
            button("📎 VIEW PROOF", url=proof_link)
        ])

    return markup(rows)


# ==========================================
# APPEAL MANAGEMENT
# ==========================================

def appeal_management_keyboard():
    return markup([
        [button("⏳ PENDING APPEALS", callback="pending_appeals")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


# ==========================================
# MODERATOR MANAGEMENT
# ==========================================

def admin_management_keyboard():
    return markup([
        [button("➕ ADD MODERATOR", callback="add_moderator")],
        [button("➖ REMOVE MODERATOR", callback="remove_moderator")],
        [button("👥 MODERATOR LIST", callback="moderator_list")],
        [button("🛡 SUPER ADMIN LIST", callback="super_admin_list")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


def remove_moderator_keyboard(moderators):

    rows = []

    for moderator in moderators:
        user_id = moderator.get("user_id")

        if user_id is None:
            continue

        rows.append([
            button(
                f"➖ {user_id}",
                callback=f"remove_mod_{user_id}"
            )
        ])

    rows.append([
        button("⬅️ MODERATOR MANAGEMENT", callback="admin_management")
    ])

    return markup(rows)


def moderator_confirmation_keyboard():
    return markup([
        [button("✅ CONFIRM ADD", callback="confirm_add_moderator")],
        [button("✖️ CANCEL", callback="cancel_admin_action")]
    ])


# ==========================================
# BACKUP & RESTORE
# ==========================================

def backup_keyboard():
    return markup([
        [button("💾 CREATE BACKUP", callback="create_backup")],
        [button("♻️ RESTORE BACKUP", callback="restore_backup")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


def backup_restore_confirmation_keyboard():
    return markup([
        [button("✅ CONFIRM RESTORE", callback="confirm_restore")],
        [button("✖️ CANCEL", callback="cancel_admin_action")]
    ])


# ==========================================
# BROADCAST
# ==========================================

def broadcast_keyboard():
    return markup([
        [button("📢 START BROADCAST", callback="start_broadcast")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


def broadcast_confirmation_keyboard():
    return markup([
        [button("✅ CONFIRM BROADCAST", callback="confirm_broadcast")],
        [button("✖️ CANCEL", callback="cancel_admin_action")]
    ])


# ==========================================
# BANNER MANAGEMENT
# ==========================================

def banner_management_keyboard():
    return markup([
        [button("🖼 SET WELCOME BANNER", callback="set_welcome_banner")],
        [button("🖼 SET EXPOSURE BANNER", callback="set_exposure_banner")],
        [button("🖼 SET APPEAL CLEARED BANNER", callback="set_appeal_banner")],
        [button("🗑 REMOVE WELCOME BANNER", callback="remove_welcome_banner")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


# ==========================================
# GROUP MANAGEMENT
# ==========================================

def group_management_keyboard():
    return markup([
        [button("➕ ADD GROUP", callback="add_group")],
        [button("➖ REMOVE GROUP", callback="remove_group")],
        [button("👥 GROUP LIST", callback="group_list")],
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])


# ==========================================
# ADMIN BACK
# ==========================================

def admin_back_keyboard():
    return markup([
        [button("⬅️ ADMIN PANEL", callback="admin_panel")]
    ])
