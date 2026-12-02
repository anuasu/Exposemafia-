from telegram import InlineKeyboardButton, InlineKeyboardMarkup

import config


# ==========================================
# BUTTON STYLE HELPERS
# ==========================================

def blue(text, callback_data=None, url=None):
    return InlineKeyboardButton(
        text=text,
        callback_data=callback_data,
        url=url,
        style="primary"
    )


def green(text, callback_data=None, url=None):
    return InlineKeyboardButton(
        text=text,
        callback_data=callback_data,
        url=url,
        style="success"
    )


def red(text, callback_data=None, url=None):
    return InlineKeyboardButton(
        text=text,
        callback_data=callback_data,
        url=url,
        style="danger"
    )


# ==========================================
# FORCE JOIN KEYBOARD
# ==========================================

def force_join_keyboard(*args, **kwargs):

    rows = []

    channels = [
        ("📢 Main Channel", config.MAIN_CHANNEL_LINK),
        ("🚨 Expose Channel", config.EXPOSE_CHANNEL_LINK),
        ("👥 Main Community", config.MAIN_GROUP_LINK),
    ]

    for title, link in channels:
        if link:
            rows.append([blue(title, url=link)])

    rows.append([
        green("✅ VERIFY MEMBERSHIP", callback_data="check_join")
    ])

    return InlineKeyboardMarkup(rows)


# ==========================================
# MAIN MENU
# ==========================================

def main_menu_keyboard():

    keyboard = [

        [
            red("🚨 CREATE A REPORT", callback_data="create_report")
        ],

        [
            blue("⚖️ APPEAL", callback_data="appeal_menu"),
            blue("🔍 SEARCH REPORT", callback_data="search_scammer")
        ],

        [
            green("🤝 OFFICIAL MM", url=config.OFFICIAL_MM_LINK)
        ],

        [
            blue("➕ ADD TO GROUP", callback_data="add_to_group")
        ],

    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REPORT FLOW
# ==========================================

def skip_keyboard():

    return InlineKeyboardMarkup([
        [
            blue("⏭ SKIP", callback_data="skip")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


def cancel_keyboard():

    return InlineKeyboardMarkup([
        [
            red("✖ CANCEL REPORT", callback_data="cancel")
        ]
    ])


def currency_keyboard():

    return InlineKeyboardMarkup([
        [
            blue("🇮🇳 INR", callback_data="currency_INR"),
            green("💵 USDT", callback_data="currency_USDT")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


def report_confirmation_keyboard():

    return InlineKeyboardMarkup([
        [
            green("✅ SUBMIT REPORT", callback_data="submit_report")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


# ==========================================
# APPEAL KEYBOARDS
# ==========================================

def appeal_report_keyboard(reports):

    rows = []

    for report in reports:

        report_id = report.get("report_id")

        if report_id:
            rows.append([
                blue(
                    f"📄 {report_id}",
                    callback_data=f"appeal_{report_id}"
                )
            ])

    rows.append([
        red("⬅ BACK", callback_data="back_to_menu")
    ])

    return InlineKeyboardMarkup(rows)


def appeal_confirmation_keyboard():

    return InlineKeyboardMarkup([
        [
            green("✅ SUBMIT APPEAL", callback_data="submit_appeal")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


def appeal_review_keyboard(appeal_id):

    return InlineKeyboardMarkup([
        [
            green(
                "✅ APPROVE APPEAL",
                callback_data=f"approve_appeal_{appeal_id}"
            )
        ],
        [
            red(
                "❌ REJECT APPEAL",
                callback_data=f"reject_appeal_{appeal_id}"
            )
        ]
    ])


def appeal_cleared_keyboard(mm_link):

    return InlineKeyboardMarkup([
        [
            green("🤝 USE OFFICIAL MM", url=mm_link)
        ]
    ])


# ==========================================
# REPORT REVIEW
# ==========================================

def report_review_keyboard(report_id):

    return InlineKeyboardMarkup([
        [
            green(
                "✅ APPROVE REPORT",
                callback_data=f"approve_report_{report_id}"
            )
        ],
        [
            red(
                "❌ REJECT REPORT",
                callback_data=f"reject_report_{report_id}"
            )
        ]
    ])


# ==========================================
# ADMIN PANEL
# ==========================================

def admin_panel_keyboard():

    keyboard = [

        [
            blue("📊 DASHBOARD", callback_data="admin_dashboard")
        ],

        [
            blue("📋 REPORT MANAGEMENT", callback_data="report_management")
        ],

        [
            blue("⚖️ APPEAL MANAGEMENT", callback_data="appeal_management")
        ],

        [
            blue("👥 USER MANAGEMENT", callback_data="user_management")
        ],

        [
            blue("🔎 SEARCH USER", callback_data="search_user")
        ],

        [
            blue("📢 BROADCAST", callback_data="broadcast_menu")
        ],

        [
            blue("💾 BACKUP & RESTORE", callback_data="backup_menu")
        ],

        [
            red("⬅ CLOSE PANEL", callback_data="close_admin")
        ]

    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# ADMIN MANAGEMENT
# ==========================================

def admin_management_keyboard():

    return InlineKeyboardMarkup([
        [
            green("➕ ADD MODERATOR", callback_data="add_moderator")
        ],
        [
            red("➖ REMOVE MODERATOR", callback_data="remove_moderator")
        ],
        [
            blue("👥 MODERATOR LIST", callback_data="moderator_list")
        ],
        [
            blue("🛡 SUPER ADMIN LIST", callback_data="super_admin_list")
        ],
        [
            blue("⬅ BACK", callback_data="admin_panel")
        ]
    ])


def moderator_confirmation_keyboard():

    return InlineKeyboardMarkup([
        [
            green("✅ CONFIRM", callback_data="confirm_add_moderator")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


def remove_moderator_keyboard(moderators):

    rows = []

    for moderator in moderators:

        user_id = moderator.get("user_id")

        if user_id:
            rows.append([
                red(
                    f"➖ {moderator.get('first_name') or user_id}",
                    callback_data=f"select_remove_moderator_{user_id}"
                )
            ])

    rows.append([
        blue("⬅ BACK", callback_data="admin_management")
    ])

    return InlineKeyboardMarkup(rows)


# ==========================================
# DASHBOARD
# ==========================================

def dashboard_keyboard():

    return InlineKeyboardMarkup([
        [
            blue("🔄 REFRESH", callback_data="admin_dashboard")
        ],
        [
            blue("⬅ ADMIN PANEL", callback_data="admin_panel")
        ]
    ])


# ==========================================
# REPORT MANAGEMENT
# ==========================================

def report_management_keyboard():

    return InlineKeyboardMarkup([
        [
            blue("⏳ PENDING REPORTS", callback_data="pending_reports")
        ],
        [
            green("✅ APPROVED REPORTS", callback_data="approved_reports")
        ],
        [
            red("❌ REJECTED REPORTS", callback_data="rejected_reports")
        ],
        [
            blue("⬅ ADMIN PANEL", callback_data="admin_panel")
        ]
    ])


# ==========================================
# BACKUP KEYBOARD
# ==========================================

def backup_keyboard():

    return InlineKeyboardMarkup([
        [
            green("💾 CREATE BACKUP", callback_data="create_backup")
        ],
        [
            blue("📤 RESTORE BACKUP", callback_data="restore_backup")
        ],
        [
            blue("⬅ ADMIN PANEL", callback_data="admin_panel")
        ]
    ])


def confirmation_keyboard():

    return InlineKeyboardMarkup([
        [
            green("✅ CONFIRM", callback_data="confirm")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


# ==========================================
# BROADCAST KEYBOARD
# ==========================================

def broadcast_keyboard():

    return InlineKeyboardMarkup([
        [
            blue("👤 BROADCAST TO USERS", callback_data="broadcast_users")
        ],
        [
            blue("👥 BROADCAST TO GROUPS", callback_data="broadcast_groups")
        ],
        [
            red("✖ CANCEL", callback_data="cancel")
        ]
    ])


def broadcast_confirmation_keyboard():

    return InlineKeyboardMarkup([
        [
            green("🚀 START BROADCAST", callback_data="confirm_broadcast")
        ],
        [
            red("✖ CANCEL", callback_data="cancel_broadcast")
        ]
    ])


# ==========================================
# ADD TO GROUP
# ==========================================

def add_to_group_keyboard():

    return InlineKeyboardMarkup([
        [
            blue(
                "➕ ADD BOT TO GROUP",
                url=f"https://t.me/{config.BOT_USERNAME}?startgroup=true"
            )
        ],
        [
            blue("⬅ BACK TO MENU", callback_data="back_to_menu")
        ]
    ])


# ==========================================
# SEARCH KEYBOARD
# ==========================================

def search_keyboard():

    return InlineKeyboardMarkup([
        [
            red("✖ CANCEL SEARCH", callback_data="cancel")
        ]
    ])


# ==========================================
# BACK BUTTON
# ==========================================

def back_keyboard(callback_data="back_to_menu"):

    return InlineKeyboardMarkup([
        [
            blue("⬅ BACK", callback_data=callback_data)
        ]
    ])


# ==========================================
# CLOSE BUTTON
# ==========================================

def close_keyboard():

    return InlineKeyboardMarkup([
        [
            red("✖ CLOSE", callback_data="close")
        ]
    ])


# ==========================================
# ALIAS FUNCTIONS
# ==========================================

def get_main_menu():
    return main_menu_keyboard()


def admin_keyboard():
    return admin_panel_keyboard()


def get_admin_keyboard():
    return admin_panel_keyboard()


def get_force_join_keyboard():
    return force_join_keyboard()
