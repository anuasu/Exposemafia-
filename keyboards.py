from telegram import InlineKeyboardButton, InlineKeyboardMarkup


# ==========================================
# MAIN MENU
# ==========================================

def main_menu_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "🚨 Create a Report",
                callback_data="create_report"
            )
        ],
        [
            InlineKeyboardButton(
                "⚖️ Appeal",
                callback_data="appeal_menu"
            ),
            InlineKeyboardButton(
                "🔍 Search Scammer",
                callback_data="search_scammer"
            )
        ],
        [
            InlineKeyboardButton(
                "🤝 Official MM",
                callback_data="official_mm"
            )
        ],
        [
            InlineKeyboardButton(
                "➕ Add to Any Group",
                callback_data="add_to_group"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# FORCE JOIN
# ==========================================

def force_join_keyboard(
    main_link,
    expose_link,
    group_link
):

    keyboard = [
        [
            InlineKeyboardButton(
                "📢 Main Channel",
                url=main_link
            )
        ],
        [
            InlineKeyboardButton(
                "🚨 Expose Channel",
                url=expose_link
            )
        ],
        [
            InlineKeyboardButton(
                "👥 Main Group",
                url=group_link
            )
        ],
        [
            InlineKeyboardButton(
                "✅ Verify Membership",
                callback_data="verify_membership"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REPORT CURRENCY
# ==========================================

def currency_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "🇮🇳 INR",
                callback_data="currency_INR"
            ),
            InlineKeyboardButton(
                "💵 USDT",
                callback_data="currency_USDT"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# SKIP USERNAME
# ==========================================

def skip_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "⏭ Skip Username",
                callback_data="skip_username"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REPORT CONFIRMATION
# ==========================================

def report_confirmation_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Submit Report",
                callback_data="submit_report"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_report"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# APPEAL REPORT LIST
# ==========================================

def appeal_report_keyboard(reports):

    keyboard = []

    for report in reports:

        keyboard.append([
            InlineKeyboardButton(
                f"📄 {report['report_id']} - Appeal",
                callback_data=f"appeal_{report['report_id']}"
            )
        ])

    keyboard.append([
        InlineKeyboardButton(
            "🔙 Main Menu",
            callback_data="main_menu"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# APPEAL CONFIRMATION
# ==========================================

def appeal_confirmation_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Submit Appeal",
                callback_data="submit_appeal"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_appeal"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# SEARCH RESULTS
# ==========================================

def scammer_profile_keyboard(chat_id):

    profile_link = f"tg://openmessage?user_id={chat_id}"

    keyboard = [
        [
            InlineKeyboardButton(
                "👤 View Profile",
                url=profile_link
            )
        ],
        [
            InlineKeyboardButton(
                "🔙 Main Menu",
                callback_data="main_menu"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# EXPOSURE POST BUTTONS
# ==========================================

def exposure_keyboard(
    chat_id,
    proof_link,
    mm_link,
    community_link
):

    profile_link = f"tg://openmessage?user_id={chat_id}"

    keyboard = [
        [
            InlineKeyboardButton(
                "👤 Scammer",
                url=profile_link
            ),
            InlineKeyboardButton(
                "📂 View Proof",
                url=proof_link
            )
        ],
        [
            InlineKeyboardButton(
                "🤝 Official MM",
                url=mm_link
            ),
            InlineKeyboardButton(
                "👥 Community",
                url=community_link
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# APPEAL CLEARED POST
# ==========================================

def appeal_cleared_keyboard(mm_link):

    keyboard = [
        [
            InlineKeyboardButton(
                "🤝 USE OFFICIAL MM",
                url=mm_link
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# ADMIN MAIN PANEL
# ==========================================

def admin_panel_keyboard(is_super_admin=False):

    keyboard = [
        [
            InlineKeyboardButton(
                "📊 Dashboard",
                callback_data="admin_dashboard"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Report Management",
                callback_data="report_management"
            ),
            InlineKeyboardButton(
                "⚖️ Appeal Management",
                callback_data="appeal_management"
            )
        ],
        [
            InlineKeyboardButton(
                "👥 User Management",
                callback_data="user_management"
            )
        ]
    ]

    if is_super_admin:

        keyboard.extend([
            [
                InlineKeyboardButton(
                    "📢 Broadcast",
                    callback_data="admin_broadcast"
                )
            ],
            [
                InlineKeyboardButton(
                    "💾 Backup & Restore",
                    callback_data="backup_restore"
                )
            ],
            [
                InlineKeyboardButton(
                    "🛡 Admin Management",
                    callback_data="admin_management"
                )
            ],
            [
                InlineKeyboardButton(
                    "📜 Admin Activity History",
                    callback_data="admin_activity"
                )
            ],
            [
                InlineKeyboardButton(
                    "🖼 Image & Banner Management",
                    callback_data="banner_management"
                )
            ]
        ])

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REPORT REVIEW
# ==========================================

def report_review_keyboard(report_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Approve Report",
                callback_data=f"approve_report_{report_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Reject Report",
                callback_data=f"reject_report_{report_id}"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REJECTION OPTIONS
# ==========================================

def rejection_keyboard(report_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "⚡ Quick Reject",
                callback_data=f"quick_reject_{report_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "📝 Add Review Note",
                callback_data=f"review_note_{report_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "🔙 Back",
                callback_data=f"review_back_{report_id}"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REVIEW NOTE CONFIRMATION
# ==========================================

def review_note_confirmation_keyboard(report_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Confirm Rejection",
                callback_data=f"confirm_reject_{report_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data=f"cancel_reject_{report_id}"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# APPEAL REVIEW
# ==========================================

def appeal_review_keyboard(appeal_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Approve Appeal",
                callback_data=f"approve_appeal_{appeal_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Reject Appeal",
                callback_data=f"reject_appeal_{appeal_id}"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# MODERATOR MANAGEMENT
# ==========================================

def moderator_management_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "➕ Add Moderator",
                callback_data="add_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                "➖ Remove Moderator",
                callback_data="remove_moderator"
            )
        ],
        [
            InlineKeyboardButton(
                "📋 Moderator List",
                callback_data="moderator_list"
            )
        ],
        [
            InlineKeyboardButton(
                "👑 Super Admin List",
                callback_data="super_admin_list"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# MODERATOR SELECTION
# ==========================================

def moderator_list_keyboard(moderators):

    keyboard = []

    for moderator in moderators:

        name = (
            moderator.get("username")
            or moderator.get("first_name")
            or "Unknown"
        )

        keyboard.append([
            InlineKeyboardButton(
                f"👤 {name} | {moderator['user_id']}",
                callback_data=f"select_mod_{moderator['user_id']}"
            )
        ])

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# REMOVE MODERATOR CONFIRMATION
# ==========================================

def remove_moderator_confirmation_keyboard(user_id):

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Confirm Remove",
                callback_data=f"confirm_remove_mod_{user_id}"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="admin_management"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BROADCAST MENU
# ==========================================

def broadcast_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "👥 Broadcast to All Users",
                callback_data="broadcast_users"
            )
        ],
        [
            InlineKeyboardButton(
                "📢 Broadcast to Groups",
                callback_data="broadcast_groups"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BROADCAST CONFIRMATION
# ==========================================

def broadcast_confirmation_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Confirm Broadcast",
                callback_data="confirm_broadcast"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data="cancel_broadcast"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BROADCAST CONTROL
# ==========================================

def broadcast_control_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "⏸ Pause",
                callback_data="pause_broadcast"
            ),
            InlineKeyboardButton(
                "▶️ Resume",
                callback_data="resume_broadcast"
            )
        ],
        [
            InlineKeyboardButton(
                "❌ Cancel Broadcast",
                callback_data="stop_broadcast"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BACKUP & RESTORE
# ==========================================

def backup_restore_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "💾 Manual Backup",
                callback_data="manual_backup"
            )
        ],
        [
            InlineKeyboardButton(
                "♻️ Restore Database",
                callback_data="restore_database"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BANNER MANAGEMENT
# ==========================================

def banner_management_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "👋 Welcome Banner",
                callback_data="welcome_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "🚨 Exposure Banner",
                callback_data="exposure_banner"
            )
        ],
        [
            InlineKeyboardButton(
                "⚖️ Appeal Cleared Banner",
                callback_data="appeal_banner"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# CONFIRMATION KEYBOARD
# ==========================================

def confirmation_keyboard(confirm_data, cancel_data):

    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Confirm",
                callback_data=confirm_data
            ),
            InlineKeyboardButton(
                "❌ Cancel",
                callback_data=cancel_data
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# PAGINATION
# ==========================================

def pagination_keyboard(
    page,
    total_pages,
    prefix
):

    keyboard = []

    buttons = []

    if page > 1:

        buttons.append(
            InlineKeyboardButton(
                "⬅️ Previous",
                callback_data=f"{prefix}_{page - 1}"
            )
        )

    if page < total_pages:

        buttons.append(
            InlineKeyboardButton(
                "Next ➡️",
                callback_data=f"{prefix}_{page + 1}"
            )
        )

    if buttons:
        keyboard.append(buttons)

    keyboard.append([
        InlineKeyboardButton(
            "🏠 Main Menu",
            callback_data="main_menu"
        )
    ])

    return InlineKeyboardMarkup(keyboard)


# ==========================================
# BACK TO MAIN MENU
# ==========================================

def back_to_main_keyboard():

    keyboard = [
        [
            InlineKeyboardButton(
                "🔙 Main Menu",
                callback_data="main_menu"
            )
        ]
    ]

    return InlineKeyboardMarkup(keyboard)
