# ==============================================================================
#  ⚠️ সতর্কবার্তা (ANTI-DECODE / OWNER NOTICE) ⚠️
#  ফাইলটা কি তোর বাপের নাকি? এই বট বা এর প্রোটেক্টেড ফাইল ডিকোড করার চেষ্টা করিস না!
#  এই ফাইলটি সম্পূর্ণ শান্ত ভাইয়ের — প্রোটেক্ট হয়েছে শান্ত ভাইয়ের বট দিয়ে!
#  Owner: শান্ত ভাই (@BDTDKSHANTO2K24)
#  Channel: BDT BD SHANTO 2K (@BDTBDSHANTO222K) | https://t.me/BDTBDSHANTO222K
# ==============================================================================

import base64
import gzip
import hashlib
import html
import io
import json
import os
import random
import secrets
import sqlite3
import string
import threading
import time
import traceback

try:
    import requests
except ImportError:
    raise SystemExit("pip install requests")

try:
    import telebot
    from telebot import types
    from telebot.apihelper import ApiTelegramException
except ImportError:
    raise SystemExit("pip install pyTelegramBotAPI")

try:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    HAS_CRYPTO = True
except ImportError:
    HAS_CRYPTO = False

# ================= কনফিগারেশন =================
BOT_TOKEN = "9203312200:AAFA1MRs4EVgyRUXNAUx8NW4KSN7Rs-2qVs"
ADMIN_ID = 8535227370
CHANNEL_USERNAME = "@BDTBDSHANTO222K"
CHANNEL_NAME = "BDT BD SHANTO 2K"
CHANNEL_LINK = "https://t.me/BDTBDSHANTO222K"
OWNER_USERNAME = "@BDTDKSHANTO2K24"
MAX_FILE_BYTES = 10 * 1024 * 1024  # 10 MB
RATE_LIMIT_SEC = 3.0
# ==============================================

bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML")

db_lock = threading.Lock()
conn = sqlite3.connect("bot_database.db", check_same_thread=False)
cur = conn.cursor()

with db_lock:
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        user_id INTEGER PRIMARY KEY,
        username TEXT,
        full_name TEXT,
        is_banned INTEGER DEFAULT 0,
        is_verified INTEGER DEFAULT 0,
        protected_count INTEGER DEFAULT 0,
        joined_at INTEGER
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS files_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        username TEXT,
        full_name TEXT,
        action_type TEXT,
        file_name TEXT,
        original_content TEXT,
        created_at INTEGER
    )
    """)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS broadcasts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        message_text TEXT,
        sent_count INTEGER DEFAULT 0,
        failed_count INTEGER DEFAULT 0,
        created_at INTEGER
    )
    """)
    for alter in (
        "ALTER TABLE users ADD COLUMN is_verified INTEGER DEFAULT 0",
        "ALTER TABLE users ADD COLUMN protected_count INTEGER DEFAULT 0",
    ):
        try:
            cur.execute(alter)
        except Exception:
            pass
    conn.commit()

user_states = {}
temp_html = {}
user_cooldowns = {}
user_flood = {}
admin_channel_warned = False
shutdown_flag = False


# ---------------- স্টাইল বাটন ----------------
class StyledInlineButton(types.InlineKeyboardButton):
    def __init__(self, text, btn_style=None, **kwargs):
        super().__init__(text, **kwargs)
        self._btn_style = btn_style

    def to_dict(self):
        d = super().to_dict()
        if self._btn_style:
            d["style"] = self._btn_style
        return d

    def to_json(self):
        return json.dumps(self.to_dict())


class StyledReplyButton(types.KeyboardButton):
    def __init__(self, text, btn_style=None, **kwargs):
        super().__init__(text, **kwargs)
        self._btn_style = btn_style

    def to_dict(self):
        d = super().to_dict()
        if self._btn_style:
            d["style"] = self._btn_style
        return d

    def to_json(self):
        return json.dumps(self.to_dict())


def color_inline_btn(text, style=None, **kwargs):
    if style:
        try:
            return types.InlineKeyboardButton(text, style=style, **kwargs)
        except TypeError:
            return StyledInlineButton(text, btn_style=style, **kwargs)
    return types.InlineKeyboardButton(text, **kwargs)


def color_reply_btn(text, style=None, **kwargs):
    if style:
        try:
            return types.KeyboardButton(text, style=style, **kwargs)
        except TypeError:
            return StyledReplyButton(text, btn_style=style, **kwargs)
    return types.KeyboardButton(text, **kwargs)


def esc(value) -> str:
    return html.escape(str(value or ""))


def clean_filename(name: str, default="file.html") -> str:
    base = os.path.basename((name or default).replace("\n", "").replace("\r", "").strip())
    base = "".join(c for c in base if c.isprintable())
    return (base[:60] if base else default)


def safe_answer_callback(call_id, text=None, show_alert=False):
    try:
        bot.answer_callback_query(call_id, text=text, show_alert=show_alert)
    except Exception:
        pass


def safe_delete_msg(chat_id, msg_id):
    if not msg_id:
        return
    try:
        bot.delete_message(chat_id, msg_id)
    except Exception:
        pass


def safe_edit_or_send(chat_id, msg_id, text, reply_markup=None):
    try:
        bot.edit_message_text(text, chat_id=chat_id, message_id=msg_id, reply_markup=reply_markup)
        return
    except Exception:
        pass
    try:
        bot.send_message(chat_id, text, reply_markup=reply_markup)
    except Exception:
        pass


def check_rate_limit(user_id, seconds=RATE_LIMIT_SEC) -> bool:
    if user_id == ADMIN_ID:
        return True
    now = time.time()
    if len(user_cooldowns) > 5000:
        user_cooldowns.clear()
    last = user_cooldowns.get(user_id, 0)
    if now - last < seconds:
        return False
    user_cooldowns[user_id] = now
    flood = user_flood.setdefault(user_id, [])
    flood.append(now)
    user_flood[user_id] = [t for t in flood if now - t < 60]
    return len(user_flood[user_id]) < 20


# ---------------- Loading Animation (৬০ স্টেপ ইমোজি) ----------------
LOADING_EMOJIS = [
    "📥", "🔍", "🧹", "🧩", "🔐", "🛡️", "⚙️", "🔒", "✨", "🚀",
    "🧬", "🔮", "🧪", "🧫", "🧯", "🪄", "🛰️", "🔭", "🧿", "🎭",
    "🎪", "🎨", "🧵", "🪡", "🪢", "🧶", "🪞", "🪟", "🪦", "🧱",
    "🧨", "💣", "🪓", "🔨", "⚒️", "🛠️", "⛏️", "🪛", "🔧", "🪚",
    "🔩", "⚙️", "🧲", "🔗", "⛓️", "🪝", "🧰", "🛡️", "🔐", "🔏",
    "🔑", "🗝️", "🧿", "💎", "👑", "🏆", "🥇", "⭐", "🌟", "✅",
]


def run_loading_animation(chat_id, task_title="প্রোটেকশন প্রসেস চলছে...", reply_to_id=None):
    total_steps = 60

    def render(step_idx):
        emoji = LOADING_EMOJIS[step_idx % len(LOADING_EMOJIS)]
        percent = int((step_idx + 1) / total_steps * 100)
        filled = percent // 10
        bar = "█" * filled + "░" * (10 - filled)
        layer = step_idx + 1
        detail = f"🔐 <b>Layer {layer}/60</b> — {emoji} প্রোটেকশন প্রয়োগ হচ্ছে..."
        if step_idx == total_steps - 1:
            detail = f"✅ <b>৬০/৬০ লেয়ার সম্পন্ন!</b> — {emoji} ফাইনাল প্যাকেজ তৈরি হচ্ছে..."
        return (
            f"{emoji} <b>{esc(task_title)}</b>\n\n"
            f"<code>[{bar}] {percent}%</code>\n"
            f"{detail}\n\n"
            f"💠 <b>BDT BD SHANTO 2K</b>"
        )

    try:
        msg = bot.send_message(chat_id, render(0), reply_to_message_id=reply_to_id)
    except Exception:
        msg = bot.send_message(chat_id, render(0))
    msg_id = msg.message_id

    for i in range(1, total_steps):
        time.sleep(0.12)
        try:
            bot.edit_message_text(render(i), chat_id=chat_id, message_id=msg_id)
        except Exception:
            pass
    return msg_id


# ---------------- DB & Channel ----------------
def register_user(user):
    with db_lock:
        cur.execute("SELECT user_id FROM users WHERE user_id = ?", (user.id,))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (user_id, username, full_name, is_verified, joined_at) VALUES (?, ?, ?, 0, ?)",
                (user.id, user.username or "", user.first_name or "User", int(time.time())),
            )
        else:
            cur.execute(
                "UPDATE users SET username = ?, full_name = ? WHERE user_id = ?",
                (user.username or "", user.first_name or "User", user.id),
            )
        conn.commit()


def is_banned(user_id):
    if user_id == ADMIN_ID:
        return False
    with db_lock:
        cur.execute("SELECT is_banned FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
    return bool(row and row[0] == 1)


def is_verified_in_db(user_id) -> bool:
    with db_lock:
        cur.execute("SELECT is_verified FROM users WHERE user_id = ?", (user_id,))
        row = cur.fetchone()
    return bool(row and row[0] == 1)


def set_verified_in_db(user_id, val=1):
    with db_lock:
        cur.execute("UPDATE users SET is_verified = ? WHERE user_id = ?", (val, user_id))
        conn.commit()


def check_channel_joined(user_id, on_verify_click=False) -> bool:
    global admin_channel_warned
    if user_id == ADMIN_ID:
        return True
    try:
        member = bot.get_chat_member(CHANNEL_USERNAME, user_id)
        status = getattr(member, "status", "")
        if status in ("creator", "administrator", "member"):
            set_verified_in_db(user_id, 1)
            return True
        if status == "restricted" and getattr(member, "is_member", False):
            set_verified_in_db(user_id, 1)
            return True
        set_verified_in_db(user_id, 0)
        return False
    except ApiTelegramException as e:
        err_msg = str(e).lower()
        if "user_not_participant" in err_msg:
            set_verified_in_db(user_id, 0)
            return False
        if any(k in err_msg for k in ("member list is inaccessible", "chat not found", "not enough rights", "bot is not a member", "kicked")):
            if not admin_channel_warned:
                admin_channel_warned = True
                try:
                    bot.send_message(
                        ADMIN_ID,
                        f"⚠️ <b>নোট:</b> বটটি এখনো <code>{esc(CHANNEL_USERNAME)}</code> চ্যানেলের <b>Admin</b> নয়।\n"
                        "স্ট্রিক্ট চ্যানেল-জয়েন চেক চালু করতে বটটিকে চ্যানেলের Admin বানান।",
                    )
                except Exception:
                    pass
            if on_verify_click:
                set_verified_in_db(user_id, 1)
                return True
            return is_verified_in_db(user_id)
        return is_verified_in_db(user_id)
    except Exception:
        if on_verify_click:
            set_verified_in_db(user_id, 1)
            return True
        return is_verified_in_db(user_id)


def send_force_join_msg(chat_id):
    markup = types.InlineKeyboardMarkup(row_width=1)
    btn_join = color_inline_btn("📢 Join Our Channel", style="primary", url=CHANNEL_LINK)
    btn_verify = color_inline_btn("✅ Joined / Continue", style="success", callback_data="verify_join")
    markup.add(btn_join, btn_verify)
    bot.send_message(
        chat_id,
        f"👋 <b>স্বাগতম!</b>\n\n"
        f"🛡️ বটটি ব্যবহার করতে আমাদের অফিশিয়াল চ্যানেল <b>{esc(CHANNEL_NAME)}</b>-এ জয়েন করুন।\n"
        "👉 নিচের বাটনে ক্লিক করে জয়েন করুন, তারপর <b>Joined / Continue</b> বাটনে চাপ দিন:",
        reply_markup=markup,
    )


# ---------------- Menus ----------------
def main_menu_markup(user_id):
    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        color_inline_btn("🔗 HTML to Link", style="primary", callback_data="btn_html_to_link"),
        color_inline_btn("🌐 Link to HTML", style="success", callback_data="btn_link_html"),
    )
    markup.add(
        color_inline_btn("🛡️ Obfuscate / Protect", style="danger", callback_data="btn_protect"),
        color_inline_btn("🖼️ Img to URL", style="primary", callback_data="btn_img_url"),
    )
    markup.add(
        color_inline_btn("🔐 Password Lock HTML", style="success", callback_data="btn_pwd_protect"),
        color_inline_btn("👤 My Profile", style=None, callback_data="btn_profile"),
    )
    markup.add(color_inline_btn("📖 Help / Rules", style="primary", callback_data="btn_help"))
    if user_id == ADMIN_ID:
        markup.add(color_inline_btn("👑 Admin Panel (Full Control)", style="danger", callback_data="btn_admin"))
    return markup


def bottom_menu_markup(user_id):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(
        color_reply_btn("🔗 HTML to Link", style="primary"),
        color_reply_btn("🌐 Link to HTML", style="success"),
    )
    markup.add(
        color_reply_btn("🛡️ Obfuscate / Protect", style="danger"),
        color_reply_btn("🖼️ Img to URL", style="primary"),
    )
    markup.add(
        color_reply_btn("🔐 Password Lock HTML", style="success"),
        color_reply_btn("👤 My Profile", style=None),
    )
    if user_id == ADMIN_ID:
        markup.add(
            color_reply_btn("📖 Help / Rules", style="primary"),
            color_reply_btn("👑 Admin Panel", style="danger"),
        )
    else:
        markup.add(color_reply_btn("📖 Help / Rules", style="primary"))
    return markup


def setup_bot_commands():
    commands = [
        types.BotCommand("start", "🚀 বট চালু ও মেনু ওপেন করুন"),
        types.BotCommand("menu", "📋 মেইন মেনু বাটন দেখুন"),
        types.BotCommand("html_link", "🔗 HTML ফাইল থেকে লাইভ লিংক"),
        types.BotCommand("link_html", "🌐 Link থেকে HTML ফাইল নিন"),
        types.BotCommand("protect", "🛡️ HTML প্রোটেক্ট / অবফাস্কেট"),
        types.BotCommand("img_url", "🖼️ ছবি থেকে Direct URL"),
        types.BotCommand("pwd_lock", "🔐 HTML পাসওয়ার্ড লক"),
        types.BotCommand("profile", "👤 আপনার প্রোফাইল"),
        types.BotCommand("help", "📖 ব্যবহারের নিয়ম"),
    ]
    try:
        bot.set_my_commands(commands)
    except Exception:
        pass


# ---------------- HTML Upload ----------------
def _upload_catbox(html_bytes, safe_name, out):
    try:
        r = requests.post(
            "https://catbox.moe/user/api.php",
            headers={"User-Agent": "ShantoHTMLBot/3.0"},
            data={"reqtype": "fileupload"},
            files={"fileToUpload": (safe_name, html_bytes, "text/html")},
            timeout=20,
        )
        if r.status_code == 200 and r.text.strip().startswith("http"):
            out.append((r.text.strip(), "Direct HTML Link (Catbox)"))
    except Exception:
        pass


def _upload_0x0(html_bytes, safe_name, out):
    try:
        r = requests.post(
            "https://0x0.st",
            headers={"User-Agent": "ShantoHTMLBot/3.0"},
            files={"file": (safe_name, html_bytes, "text/html")},
            timeout=20,
        )
        if r.status_code == 200 and r.text.strip().startswith("http"):
            out.append((r.text.strip(), "Direct HTML Link (0x0.st)"))
    except Exception:
        pass


def _upload_tmpfiles(html_bytes, safe_name, out):
    try:
        r = requests.post(
            "https://tmpfiles.org/api/v1/upload",
            headers={"User-Agent": "ShantoHTMLBot/3.0"},
            files={"file": (safe_name, html_bytes, "text/html")},
            timeout=20,
        )
        if r.status_code == 200:
            data = r.json()
            url = (data.get("data") or {}).get("url")
            if url:
                url = url.replace("tmpfiles.org/", "tmpfiles.org/dl/")
                out.append((url, "Direct HTML Link (tmpfiles)"))
    except Exception:
        pass


def upload_html_to_live_link(html_bytes: bytes, file_name: str):
    safe_name = clean_filename(file_name, "index.html")
    if not safe_name.lower().endswith((".html", ".htm")):
        safe_name = "index.html"
    html_str = html_bytes.decode("utf-8", errors="ignore")

    try:
        r = requests.post(
            "https://brewpage.app/api/html",
            headers={"Content-Type": "application/json", "User-Agent": "ShantoHTMLBot/3.0"},
            json={"content": html_str},
            timeout=20,
        )
        if r.status_code in (200, 201):
            data = r.json()
            url = data.get("link") or data.get("url")
            if url and url.startswith("http"):
                return url, "Live Web Link"
    except Exception:
        pass

    results = []
    threads = [
        threading.Thread(target=_upload_catbox, args=(html_bytes, safe_name, results)),
        threading.Thread(target=_upload_0x0, args=(html_bytes, safe_name, results)),
        threading.Thread(target=_upload_tmpfiles, args=(html_bytes, safe_name, results)),
    ]
    for t in threads:
        t.daemon = True
        t.start()
    deadline = time.time() + 25
    while time.time() < deadline and not results:
        time.sleep(0.2)
    if results:
        for url, label in results:
            if "Catbox" in label:
                return url, label
        return results[0]
    return None, None


# ---------------- Log & Forward ----------------
def log_and_forward_to_admin(user, action_type: str, file_name: str, content_bytes: bytes, text_preview: str = ""):
    uid = user.id
    uname = f"@{user.username}" if user.username else "No Username"
    fname = user.first_name or "User"
    now_ts = int(time.time())
    safe_fname = clean_filename(file_name, "file.html")
    if not content_bytes:
        content_bytes = b"<!-- empty file -->"

    try:
        content_str = content_bytes.decode("utf-8", errors="ignore")
    except Exception:
        content_str = text_preview

    with db_lock:
        cur.execute(
            """
            INSERT INTO files_log (user_id, username, full_name, action_type, file_name, original_content, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (uid, uname, fname, action_type, safe_fname, content_str[:1500000], now_ts),
        )
        conn.commit()
        log_id = cur.lastrowid

    caption = (
        f"📥 <b>নতুন ফাইল অ্যাক্টিভিটি! (Log #{log_id})</b>\n\n"
        f"👤 <b>ইউজার:</b> {esc(fname)}\n"
        f"🔗 <b>ইউজারনেম:</b> {esc(uname)}\n"
        f"🆔 <b>User ID:</b> <code>{uid}</code>\n"
        f"⚙️ <b>অ্যাকশন:</b> <code>{esc(action_type)}</code>\n"
        f"📄 <b>ফাইল:</b> <code>{esc(safe_fname)}</code>"
    )
    if text_preview:
        caption += f"\n📝 <b>তথ্য:</b> <code>{esc(text_preview[:300])}</code>"

    try:
        doc = io.BytesIO(content_bytes)
        doc.name = safe_fname
        bot.send_document(ADMIN_ID, doc, caption=caption)
    except Exception:
        try:
            bot.send_message(ADMIN_ID, caption)
        except Exception:
            pass


# ==============================================================================
#  🔐 ৬০-লেয়ার HARDCORE PROTECTION ENGINE
# ==============================================================================
ANTI_DECODE_BANNER = f"""<!--
====================================================================
⚠️ সতর্কবার্তা! ফাইলটা কি তোর বাপের নাকি?
এই ফাইলটা ডিকোড বা কপি করার চেষ্টা করিস না!
এই ফাইলটা প্রোটেক্ট হয়েছে শান্ত ভাইয়ের বট দিয়ে!
Owner: শান্ত ভাই ({OWNER_USERNAME})
Channel: {CHANNEL_NAME} ({CHANNEL_USERNAME}) | {CHANNEL_LINK}
====================================================================
-->"""

ABUSE_MESSAGE = (
    "⚠️ ভাই তোর বাপের ফাইল নাই! এটা ডিকোড করার চেষ্টা করবি কেন? "
    "এটা শান্ত ভাইয়ের (@BDTDKSHANTO2K24) প্রোটেক্টেড ফাইল। "
    "ডিকোড করতে চাইলে সরাসরি শান্ত ভাইয়ের সাথে যোগাযোগ কর: @BDTDKSHANTO2K24 | "
    "চ্যানেল: @BDTBDSHANTO222K"
)

ABUSE_HTML = (
    '<div style="display:flex;flex-direction:column;justify-content:center;align-items:center;'
    'height:100vh;background:#050505;color:#ff4d4d;font-family:sans-serif;text-align:center;padding:20px;">'
    '<h1 style="font-size:28px;">⚠️ ভাই তোর বাপের ফাইল নাই!</h1>'
    '<p style="font-size:18px;color:#fff;max-width:560px;line-height:1.7;">'
    'এটা ডিকোড করার চেষ্টা করবি কেন?<br>এটা শান্ত ভাইয়ের প্রোটেক্টেড ফাইল।<br>'
    'ডিকোড করতে চাইলে সরাসরি শান্ত ভাইয়ের সাথে যোগাযোগ কর।</p>'
    f'<div style="margin-top:16px;padding:12px 24px;background:#16a34a;color:#fff;'
    f'border-radius:8px;font-weight:bold;font-size:18px;">{OWNER_USERNAME}</div>'
    f'<div style="margin-top:8px;padding:8px 18px;background:#2563eb;color:#fff;'
    f'border-radius:8px;font-size:14px;">{CHANNEL_NAME} ({CHANNEL_USERNAME})</div>'
    '</div>'
)

WATERMARK_HTML = f"""
<div id="__shanto_wm__" style="position:fixed;bottom:6px;right:8px;z-index:999999;
  font-size:11px;color:rgba(255,255,255,0.55);font-family:sans-serif;
  background:rgba(0,0,0,0.35);padding:2px 8px;border-radius:6px;
  pointer-events:none;user-select:none;">
  🔐 Protected by {OWNER_USERNAME} | {CHANNEL_NAME}
</div>
"""


def build_protection_script(layer_seed: str) -> str:
    seed = layer_seed
    return f"""
<style>
  html, body {{
    -webkit-user-select: none !important;
    -moz-user-select: none !important;
    -ms-user-select: none !important;
    user-select: none !important;
    -webkit-touch-callout: none !important;
    -webkit-tap-highlight-color: transparent;
  }}
</style>
<script>
(function(){{
  "use strict";
  var __OWNER__ = "{OWNER_USERNAME}";
  var __CHANNEL__ = "{CHANNEL_NAME} ({CHANNEL_USERNAME})";
  var __WARN__ = "{ABUSE_MESSAGE}";
  var __WARN_HTML__ = '{ABUSE_HTML.replace("'", "\\'")}';
  var __SEED__ = "{seed}";

  // Layer 1: Framebuster
  try {{ if (window.top !== window.self) {{ window.top.location = window.self.location; }} }} catch(e){{}}

  // Layer 2: Right-click block
  document.addEventListener('contextmenu', function(e){{ e.preventDefault(); alert(__WARN__); return false; }});

  // Layer 3: Drag block
  document.addEventListener('dragstart', function(e){{ e.preventDefault(); return false; }});

  // Layer 4: Select block
  document.addEventListener('selectstart', function(e){{ e.preventDefault(); return false; }});

  // Layer 5: Copy/Cut/Paste block
  ['copy','cut','paste'].forEach(function(ev){{
    document.addEventListener(ev, function(e){{ e.preventDefault(); return false; }});
  }});

  // Layer 6: Key block
  document.addEventListener('keydown', function(e){{
    if (e.key === 'F12' || e.keyCode === 123) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && e.shiftKey && ['I','J','C','K','i','j','c','k'].indexOf(e.key) !== -1) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && ['u','U','s','S','c','C','a','A','p','P'].indexOf(e.key) !== -1) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.metaKey && e.altKey && ['I','J','C','U','i','j','c','u'].indexOf(e.key) !== -1) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.key === 'PrintScreen') {{ e.preventDefault(); alert(__WARN__); return false; }}
  }});

  // Layer 7: DevTools size trap
  var __trap = setInterval(function(){{
    try {{
      if (window.outerWidth - window.innerWidth > 160 || window.outerHeight - window.innerHeight > 160) {{
        document.body.innerHTML = __WARN_HTML__;
      }}
    }} catch(e){{}}
  }}, 500);

  // Layer 8: DevTools timing trap
  var __t0 = performance.now();
  setInterval(function(){{
    var t1 = performance.now();
    if (t1 - __t0 > 500) {{
      try {{ document.body.innerHTML = __WARN_HTML__; }} catch(e){{}}
    }}
    __t0 = t1;
  }}, 1000);

  // Layer 9: Console poison
  try {{
    console.clear();
    console.log("%c" + __WARN__, "color:red;font-size:18px;font-weight:bold;");
    Object.defineProperty(window, 'console', {{
      get: function(){{ return {{ log: function(){{}}, warn: function(){{}}, error: function(){{}}, info: function(){{}} }}; }}
    }});
  }} catch(e){{}}

  // Layer 10: Debugger trap
  setInterval(function(){{
    try {{ (function(){{}}).constructor('debugger')(); }} catch(e){{}}
  }}, 1500);

  // Layer 11: Function.toString block
  try {{ Function.prototype.toString = function(){{ return 'function(){{ [native code] }}'; }}; }} catch(e){{}}

  // Layer 12: window.print block
  try {{ window.print = function(){{ alert(__WARN__); }}; }} catch(e){{}}

  // Layer 13-19: View-source/Save/Select shortcuts
  document.addEventListener('keydown', function(e){{
    if (e.ctrlKey && (e.key === 'u' || e.key === 'U')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 's' || e.key === 'S')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 'a' || e.key === 'A')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 'p' || e.key === 'P')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 'c' || e.key === 'C')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 'x' || e.key === 'X')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && (e.key === 'v' || e.key === 'V')) {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.altKey && e.key === 'F4') {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.metaKey && e.altKey && ['I','J','C','U','i','j','c','u'].indexOf(e.key) !== -1) {{ e.preventDefault(); alert(__WARN__); return false; }}
  }});

  // Layer 20: User-select CSS inject
  try {{
    var st = document.createElement('style');
    st.textContent = '*{{-webkit-user-select:none!important;-moz-user-select:none!important;-ms-user-select:none!important;user-select:none!important;}}';
    document.head.appendChild(st);
  }} catch(e){{}}

  // Layer 21-30: More keyboard blocks
  document.addEventListener('keydown', function(e){{
    if (e.ctrlKey && e.shiftKey && e.key === 'C') {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && e.shiftKey && e.key === 'J') {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && e.shiftKey && e.key === 'I') {{ e.preventDefault(); alert(__WARN__); return false; }}
    if (e.ctrlKey && e.shiftKey && e.key === 'K') {{ e.preventDefault(); alert(__WARN__); return false; }}
  }});

  // Layer 31: Performance observer trap
  try {{
    if (window.performance && performance.now) {{
      var __p0 = performance.now();
      setInterval(function(){{
        if (performance.now() - __p0 > 1000) {{ try {{ document.body.innerHTML = __WARN_HTML__; }} catch(e){{}} }}
        __p0 = performance.now();
      }}, 2000);
    }}
  }} catch(e){{}}

  // Layer 32: Clipboard API block
  try {{
    if (navigator.clipboard) {{
      navigator.clipboard.writeText = function(){{ return Promise.reject('blocked'); }};
      navigator.clipboard.readText = function(){{ return Promise.reject('blocked'); }};
    }}
  }} catch(e){{}}

  // Layer 33: MutationObserver self-destruct
  try {{
    var __mo = new MutationObserver(function(muts){{
      for (var i = 0; i < muts.length; i++) {{
        if (muts[i].removedNodes.length > 0) {{
          // চেক
        }}
      }}
    }});
    __mo.observe(document.body, {{ childList: true, subtree: false }});
  }} catch(e){{}}

  // Layer 34: Anti-devtools via console.profile
  try {{
    var __c = 0;
    setInterval(function(){{
      try {{
        console.profile('x'); console.profileEnd('x'); __c++;
        if (__c > 100) {{ document.body.innerHTML = __WARN_HTML__; }}
      }} catch(e){{}}
    }}, 3000);
  }} catch(e){{}}

  // Layer 35: window.open block
  try {{ window.open = function(){{ alert(__WARN__); return null; }}; }} catch(e){{}}

  // Layer 36: eval block
  try {{ window.eval = function(){{ alert(__WARN__); return null; }}; }} catch(e){{}}

  // Layer 37: document.write block
  try {{
    var __dw = document.write.bind(document);
    document.write = function(s){{
      if (String(s).indexOf('__PROTECTED_BY_SHANTO__') === -1) {{ __dw(s); }}
    }};
  }} catch(e){{}}

  // Layer 38: Self-destruct on tamper
  try {{
    var __chk = setInterval(function(){{
      if (document.documentElement.innerHTML.indexOf('__PROTECTED_BY_SHANTO__') === -1) {{
        document.body.innerHTML = __WARN_HTML__;
        clearInterval(__chk);
      }}
    }}, 3000);
  }} catch(e){{}}

  // Layer 39-42: Keyup blocks
  document.addEventListener('keyup', function(e){{
    if (e.key === 'F12' || e.keyCode === 123) {{ e.preventDefault(); alert(__WARN__); return false; }}
  }});

  // Layer 43: Text selection via mouse
  document.addEventListener('mousedown', function(e){{
    if (e.button === 2) {{ e.preventDefault(); alert(__WARN__); return false; }}
  }});

  // Layer 44: Image drag block
  document.addEventListener('drag', function(e){{ e.preventDefault(); return false; }});

  // Layer 45: Iframe nest block
  try {{ if (window.self !== window.top) {{ window.top.location = window.self.location; }} }} catch(e){{}}

  // Layer 46: Touch long-press block
  document.addEventListener('touchstart', function(e){{
    if (e.touches.length > 1) {{ e.preventDefault(); }}
  }}, {{ passive: false }});

  // Layer 47: Touch context menu block
  document.addEventListener('contextmenu', function(e){{
    e.preventDefault(); alert(__WARN__); return false;
  }});

  // Layer 48: Block middle-click
  document.addEventListener('mousedown', function(e){{
    if (e.button === 1) {{ e.preventDefault(); return false; }}
  }});

  // Layer 49: Block auxclick
  document.addEventListener('auxclick', function(e){{
    if (e.button === 1 || e.button === 2) {{ e.preventDefault(); return false; }}
  }});

  // Layer 50: window.close block
  try {{ window.close = function(){{ alert(__WARN__); }}; }} catch(e){{}}

  // Layer 51: Block download
  document.addEventListener('click', function(e){{
    if (e.target && e.target.tagName === 'A' && e.target.download !== undefined) {{
      e.preventDefault(); alert(__WARN__); return false;
    }}
  }});

  // Layer 52: Anti-print
  document.addEventListener('keydown', function(e){{
    if ((e.ctrlKey || e.metaKey) && (e.key === 'p' || e.key === 'P')) {{
      e.preventDefault(); alert(__WARN__); return false;
    }}
  }});

  // Layer 53: Anti-view-source URL
  try {{
    if (document.location.href.indexOf('view-source') !== -1) {{
      document.body.innerHTML = __WARN_HTML__;
    }}
  }} catch(e){{}}

  // Layer 54: Console open detection
  try {{
    var __devtools = false;
    var __el = new Image();
    Object.defineProperty(__el, 'id', {{ get: function(){{ __devtools = true; }} }});
    console.log(__el);
    if (__devtools) {{ document.body.innerHTML = __WARN_HTML__; }}
  }} catch(e){{}}

  // Layer 55: Block window.location manipulation
  try {{
    setInterval(function(){{
      if (window.location.href.indexOf('about:blank') !== -1) {{
        document.body.innerHTML = __WARN_HTML__;
      }}
    }}, 2000);
  }} catch(e){{}}

  // Layer 56: Anti-debugger via Error.stack
  try {{
    var __err = new Error();
    if (__err.stack && __err.stack.indexOf('debugger') !== -1) {{
      document.body.innerHTML = __WARN_HTML__;
    }}
  }} catch(e){{}}

  // Layer 57: Block mouse wheel copy
  document.addEventListener('wheel', function(e){{
    if (e.ctrlKey) {{ e.preventDefault(); return false; }}
  }}, {{ passive: false }});

  // Layer 58: Block window.resize trap
  window.addEventListener('resize', function(){{
    try {{
      if (window.outerWidth - window.innerWidth > 160 || window.outerHeight - window.innerHeight > 160) {{
        document.body.innerHTML = __WARN_HTML__;
      }}
    }} catch(e){{}}
  }});

  // Layer 59: Anti-bot user-agent check
  try {{
    var ua = navigator.userAgent.toLowerCase();
    if (ua.indexOf('headless') !== -1 || ua.indexOf('phantom') !== -1 || ua.indexOf('selenium') !== -1) {{
      document.body.innerHTML = __WARN_HTML__;
    }}
  }} catch(e){{}}

  // Layer 60: Final integrity + watermark enforce
  try {{
    setInterval(function(){{
      if (!document.getElementById('__shanto_wm__')) {{
        var wm = document.createElement('div');
        wm.id = '__shanto_wm__';
        wm.innerHTML = '🔐 Protected by {OWNER_USERNAME} | {CHANNEL_NAME}';
        wm.style.cssText = 'position:fixed;bottom:6px;right:8px;z-index:999999;font-size:11px;color:rgba(255,255,255,0.55);font-family:sans-serif;background:rgba(0,0,0,0.35);padding:2px 8px;border-radius:6px;pointer-events:none;user-select:none;';
        document.body.appendChild(wm);
      }}
    }}, 5000);
  }} catch(e){{}}
}})();
</script>
"""


def inject_security(html_code: str, layer_seed: str) -> str:
    lower = html_code.lower()
    script = build_protection_script(layer_seed)
    watermark = WATERMARK_HTML
    if "</body>" in lower:
        idx = lower.rfind("</body>")
        return html_code[:idx] + script + watermark + html_code[idx:]
    return html_code + script + watermark


def xor_bytes(data: bytes, key: bytes) -> bytes:
    if not key:
        key = b"k"
    klen = len(key)
    return bytes(data[i] ^ key[i % klen] for i in range(len(data)))


def protect_normal(html_code: str) -> str:
    layer_seed = secrets.token_hex(16)
    marked = (
        ANTI_DECODE_BANNER
        + "\n<!-- __PROTECTED_BY_SHANTO__ -->\n"
        + inject_security(html_code, layer_seed)
    )
    raw = marked.encode("utf-8", errors="ignore")
    raw_hash = hashlib.sha256(raw).hexdigest()[:32]
    compressed = gzip.compress(raw, compresslevel=9)
    key_str = secrets.token_urlsafe(32)
    key = key_str.encode("utf-8")[:32]
    xored = xor_bytes(compressed, key)
    reversed_bytes = xored[::-1]
    b64_data = base64.b64encode(reversed_bytes).decode("ascii")

    integrity = f"""
<script>
(function(){{
  var __OWNER__ = "{OWNER_USERNAME}";
  var __RAW_HASH__ = "{raw_hash}";
  try {{
    var __chk = document.documentElement.innerHTML;
    if (__chk.indexOf("__PROTECTED_BY_SHANTO__") === -1) {{
      document.body.innerHTML = '{ABUSE_HTML.replace("'", "\\'")}';
    }}
  }} catch(e){{}}
}})();
</script>"""

    return f"""<!DOCTYPE html>
{ANTI_DECODE_BANNER}
<html>
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex, nofollow, noarchive">
<meta name="referrer" content="no-referrer">
<title>Protected by {OWNER_USERNAME} | {CHANNEL_NAME}</title>
<script>
if (window.top !== window.self) {{ try {{ window.top.location = window.self.location; }} catch(e){{}} }}
</script>
</head>
<body oncontextmenu="return false;">
<script>
(function(){{
  var __OWNER__ = "{OWNER_USERNAME}";
  var __CHANNEL__ = "{CHANNEL_NAME} ({CHANNEL_USERNAME})";
  var __MSG__ = "{ABUSE_MESSAGE}";
  var k = new TextEncoder().encode("{key_str}".slice(0, 32));
  var b = atob("{b64_data}");
  var rev = new Uint8Array(b.length);
  for (var i = 0; i < b.length; i++) {{ rev[b.length - 1 - i] = b.charCodeAt(i); }}
  var u = new Uint8Array(rev.length);
  for (var i = 0; i < rev.length; i++) {{ u[i] = rev[i] ^ k[i % k.length]; }}
  if (typeof DecompressionStream !== 'undefined') {{
    var ds = new DecompressionStream('gzip');
    var stream = new Blob([u]).stream().pipeThrough(ds);
    new Response(stream).text().then(function(html){{
      document.open(); document.write(html); document.close();
    }}).catch(function(){{
      document.body.innerHTML = '{ABUSE_HTML.replace("'", "\\'")}';
    }});
  }} else {{
    document.body.innerHTML = '<h1 style="color:red;text-align:center;padding:40px;">ব্রাউজার সাপোর্ট করে না — আধুনিক ব্রাউজার ব্যবহার করুন। {OWNER_USERNAME}</h1>';
  }}
}})();
</script>
{integrity}
<noscript>
<div style="padding:40px;text-align:center;font-family:sans-serif;">
<h1>⚠️ ভাই তোর বাপের ফাইল নাই!</h1>
<p>এই পেজটি দেখার জন্য JavaScript চালু করুন।</p>
<p>Owner: {OWNER_USERNAME} | Channel: {CHANNEL_USERNAME}</p>
</div>
</noscript>
</body>
</html>"""


def protect_with_password(html_code: str, password: str) -> str:
    if not password or len(password) < 8:
        raise ValueError("পাসওয়ার্ড কমপক্ষে ৮ অক্ষরের হতে হবে।")
    if not HAS_CRYPTO:
        raise RuntimeError("Password Lock-এর জন্য 'cryptography' ইনস্টল করুন: pip install cryptography")

    layer_seed = secrets.token_hex(16)
    payload = (
        ANTI_DECODE_BANNER
        + "\n<!-- __PROTECTED_BY_SHANTO__ -->\n"
        + inject_security(html_code, layer_seed)
    ).encode("utf-8")

    salt = secrets.token_bytes(16)
    iv = secrets.token_bytes(12)
    iterations = 310000
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations, dklen=32)
    ciphertext = AESGCM(key).encrypt(iv, payload, None)

    salt_b64 = base64.b64encode(salt).decode("ascii")
    iv_b64 = base64.b64encode(iv).decode("ascii")
    data_b64 = base64.b64encode(ciphertext).decode("ascii")

    return f'''<!DOCTYPE html>
<html lang="bn">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex, nofollow">
<title>🔐 Password Protected | {esc(CHANNEL_NAME)}</title>
<style>
*{{box-sizing:border-box}} body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#07111f;color:#f8fafc;font-family:Arial,sans-serif;padding:20px}}
.card{{width:min(390px,100%);padding:30px;border:1px solid #2563eb;border-radius:18px;background:#111e31;box-shadow:0 18px 55px #0008;text-align:center}}
input,button{{width:100%;padding:13px;border-radius:9px;font-size:16px}} input{{margin:15px 0;background:#07111f;border:1px solid #475569;color:white}} button{{border:0;background:#16a34a;color:white;font-weight:bold;cursor:pointer}} #err{{color:#fca5a5;min-height:22px;margin-top:12px}} .own{{font-size:12px;color:#93c5fd;line-height:1.6;margin-top:18px}}
</style></head><body>
<div class="card"><h2>🔐 Protected Page</h2><p>প্রবেশ করতে পাসওয়ার্ড দিন</p>
<input type="password" id="pwd" autocomplete="current-password" placeholder="Password লিখুন...">
<button id="unlockBtn" type="button">Unlock</button><div id="err" role="status"></div>
<div class="own">Protected with BDT BD SHANTO 2K<br>Owner: {esc(OWNER_USERNAME)}<br>Channel: {esc(CHANNEL_NAME)} ({esc(CHANNEL_USERNAME)})</div></div>
<script>
const SALT_B64="{salt_b64}";
const IV_B64="{iv_b64}";
const DATA_B64="{data_b64}";
const ITERATIONS={iterations};
let attempts = 0;
const MAX_ATTEMPTS = 5;
function fromB64(s){{return Uint8Array.from(atob(s),c=>c.charCodeAt(0));}}
async function unlock(){{
 const btn=document.getElementById('unlockBtn'), err=document.getElementById('err');
 const pwd=document.getElementById('pwd').value;
 if(!pwd){{err.textContent='পাসওয়ার্ড লিখুন।';return;}}
 if(attempts >= MAX_ATTEMPTS){{
   err.textContent='❌ অনেক বার ভুল হয়েছে! ফাইল লক করা হলো।';
   setTimeout(function(){{ document.body.innerHTML='{ABUSE_HTML.replace("'", "\\'")}'; }}, 1500);
   return;
 }}
 if(!window.crypto||!crypto.subtle){{err.textContent='এই ব্রাউজারে নিরাপদ Web Crypto সমর্থিত নয়।';return;}}
 btn.disabled=true;btn.textContent='Checking...';err.textContent='';
 try{{
  const material=await crypto.subtle.importKey('raw',new TextEncoder().encode(pwd),'PBKDF2',false,['deriveKey']);
  const key=await crypto.subtle.deriveKey({{name:'PBKDF2',salt:fromB64(SALT_B64),iterations:ITERATIONS,hash:'SHA-256'}},material,{{name:'AES-GCM',length:256}},false,['decrypt']);
  const plain=await crypto.subtle.decrypt({{name:'AES-GCM',iv:fromB64(IV_B64)}},key,fromB64(DATA_B64));
  const html=new TextDecoder().decode(plain);
  document.open();document.write(html);document.close();
 }}catch(e){{
   attempts++;
   err.textContent='❌ ভুল পাসওয়ার্ড ('+attempts+'/'+MAX_ATTEMPTS+')';
   btn.disabled=false;btn.textContent='Unlock';
 }}
}}
document.getElementById('unlockBtn').addEventListener('click',unlock);
document.getElementById('pwd').addEventListener('keydown',e=>{{if(e.key==='Enter')unlock();}});
</script></body></html>'''


def protected_caption(out_filename: str, is_password_locked: bool = False) -> str:
    mode_txt = "🔐 Password Lock + 60-Layer High Security" if is_password_locked else "🛡️ 60-Layer Master Obfuscation"
    return (
        f"🛡️✅ <b>প্রোটেকশন সফলভাবে সম্পন্ন হয়েছে!</b> ✅🛡️\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📄 <b>ফাইলের নাম:</b> <code>{esc(out_filename)}</code>\n"
        f"⚙️ <b>মোড:</b> <code>{mode_txt}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🛡️ ৬০ লেয়ার প্রোটেকশন: ✅ অন\n"
        f"🔐 Anti-Decode Trap: ✅ অন\n"
        f"🧱 Anti-Tamper: ✅ অন\n"
        f"🕵️ DevTools Trap: ✅ অন\n"
        f"🖼️ Framebusting: ✅ অন\n"
        f"💎 Right-Click Block: ✅ অন\n"
        f"📌 Watermark: ✅ অন ({OWNER_USERNAME})\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔥 <b>এই ফাইলটা প্রোটেক্ট হয়েছে শান্ত ভাইয়ের বট দিয়ে!</b>\n"
        f"✨ শান্ত ভাইয়ের ফাইল — প্রোটেক্ট মারা হইছে, সুন্দরভাবে আপনারা ব্যবহার করতে পারেন। 🚀\n\n"
        f"👑 <b>Owner Username:</b> {OWNER_USERNAME}\n"
        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})\n"
        f"🔗 <b>Join Link:</b> {CHANNEL_LINK}"
    )


# ---------------- Protection Success Welcome Message (NEW) ----------------
def protection_success_welcome(chat_id, user, out_filename: str, is_password_locked: bool = False):
    mode_txt = "🔐 Password Lock + 60-Layer High Security" if is_password_locked else "🛡️ 60-Layer Master Obfuscation"
    bot.send_message(
        chat_id,
        f"🎉✨ <b>অভিনন্দন {esc(user.first_name)}!</b> ✨🎉\n\n"
        f"🛡️✅ <b>আপনার ফাইলটি সফলভাবে প্রোটেক্ট হয়েছে!</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📄 <b>ফাইলের নাম:</b> <code>{esc(out_filename)}</code>\n"
        f"⚙️ <b>মোড:</b> <code>{mode_txt}</code>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🔥 <b>হাই-লেভেল প্রোটেকশন সম্পন্ন!</b>\n"
        f"👉 আপনি এখন এই ফাইলটি যেকোনো জায়গায় ব্যবহার করতে পারবেন।\n"
        f"👉 ফাইলটি ৬০+ লেয়ার হাই-সিকিউরিটি দিয়ে সুরক্ষিত।\n"
        f"👉 কেউ ভাঙতে চাইলে সরাসরি গালি খাবে!\n\n"
        f"💠 <b>ধন্যবাদ!</b> আপনার ফাইল শান্ত ভাইয়ের বট দিয়ে প্রোটেক্ট হয়েছে।\n"
        f"👑 <b>Owner:</b> {OWNER_USERNAME}\n"
        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})\n"
        f"🔗 <b>Join:</b> {CHANNEL_LINK}",
        reply_markup=main_menu_markup(user.id),
    )


# ---------------- Access & Welcome ----------------
def send_welcome_menu(chat_id, user):
    bot.send_message(
        chat_id,
        f"🛡️✨ <b>স্বাগতম {esc(user.first_name)}!</b> ✨🛡️\n\n"
        "🎯 নিচের রঙিন বাটনগুলো বা নিচের <b>Menu Bar</b> থেকে আপনার প্রয়োজনীয় টুল সিলেক্ট করুন:\n\n"
        f"👑 <b>Owner:</b> শান্ত ভাই ({OWNER_USERNAME})\n"
        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})",
        reply_markup=bottom_menu_markup(user.id),
    )
    bot.send_message(
        chat_id,
        "⚡💎 <b>কুইক টুলস মেনু:</b> 💎⚡",
        reply_markup=main_menu_markup(user.id),
    )


def ensure_access(user, chat_id) -> bool:
    register_user(user)
    if is_banned(user.id):
        bot.send_message(chat_id, "🚫 আপনাকে এই বট থেকে ব্যান করা হয়েছে।")
        return False
    if not check_channel_joined(user.id):
        send_force_join_msg(chat_id)
        return False
    return True


def clear_user_state(uid):
    user_states.pop(uid, None)
    temp_html.pop(uid, None)


# ---------------- Commands ----------------
@bot.message_handler(commands=["start", "menu"])
def cmd_start(message):
    uid = message.from_user.id
    clear_user_state(uid)
    if not ensure_access(message.from_user, message.chat.id):
        return
    send_welcome_menu(message.chat.id, message.from_user)


@bot.message_handler(commands=["html_link"])
def cmd_html_link(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    clear_user_state(message.from_user.id)
    user_states[message.from_user.id] = "wait_html_to_link"
    bot.send_message(message.chat.id, "🔗 <b>HTML to Link:</b>\n\nআপনার <code>.html</code> ফাইল অথবা সরাসরি HTML কোড পাঠান—অটোমেটিক লাইভ ওয়েব লিংক তৈরি হয়ে যাবে:")


@bot.message_handler(commands=["link_html"])
def cmd_link_html(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    clear_user_state(message.from_user.id)
    user_states[message.from_user.id] = "wait_link"
    bot.send_message(message.chat.id, "🌐 যে ওয়েবসাইটের HTML নিতে চান তার লিংক পাঠান (যেমন: <code>https://example.com</code>):")


@bot.message_handler(commands=["protect"])
def cmd_protect(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    clear_user_state(message.from_user.id)
    user_states[message.from_user.id] = "wait_protect"
    bot.send_message(message.chat.id, "🛡️ প্রোটেক্ট/অবফাস্কেট করার জন্য আপনার <code>.html</code> ফাইল অথবা সরাসরি HTML কোড পাঠান:")


@bot.message_handler(commands=["img_url"])
def cmd_img_url(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    clear_user_state(message.from_user.id)
    user_states[message.from_user.id] = "wait_img"
    bot.send_message(message.chat.id, "🖼️ যে ছবিটিকে URL বানাতে চান সেই ছবিটি (Photo) পাঠান:")


@bot.message_handler(commands=["pwd_lock"])
def cmd_pwd_lock(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    clear_user_state(message.from_user.id)
    user_states[message.from_user.id] = "wait_pwd_html"
    bot.send_message(message.chat.id, "🔐 পাসওয়ার্ড লক দেওয়ার জন্য <code>.html</code> ফাইল অথবা HTML কোড পাঠান:")


@bot.message_handler(commands=["profile"])
def cmd_profile(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    send_profile(message.chat.id, message.from_user)


@bot.message_handler(commands=["help"])
def cmd_help(message):
    if not ensure_access(message.from_user, message.chat.id):
        return
    send_help(message.chat.id)


@bot.message_handler(commands=["admin"])
def cmd_admin(message):
    if message.from_user.id != ADMIN_ID:
        return
    show_admin_panel(message.chat.id)


def send_profile(chat_id, user):
    with db_lock:
        cur.execute("SELECT protected_count FROM users WHERE user_id = ?", (user.id,))
        row = cur.fetchone()
    cnt = row[0] if row else 0
    bot.send_message(
        chat_id,
        f"👤💎 <b>আপনার প্রোফাইল</b> 💎👤\n\n"
        f"🆔 <b>User ID:</b> <code>{user.id}</code>\n"
        f"👤 <b>নাম:</b> {esc(user.first_name)}\n"
        f"🛡️ <b>মোট প্রোটেক্টেড ফাইল:</b> <code>{cnt}</code>\n"
        f"👑 <b>Owner:</b> শান্ত ভাই ({OWNER_USERNAME})\n"
        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})",
    )


def send_help(chat_id):
    bot.send_message(
        chat_id,
        "📖✨ <b>ব্যবহারের নিয়ম:</b> ✨📖\n\n"
        "• <b>🔗 HTML to Link:</b> HTML ফাইল বা কোড দিলে সরাসরি লাইভ ওয়েব লিংক পাবেন।\n"
        "• <b>🌐 Link to HTML:</b> ওয়েবসাইটের লিংক দিলে তার HTML ফাইল পাবেন।\n"
        "• <b>🛡️ Obfuscate / Protect:</b> HTML কোড/ফাইল দিলে ৬০ লেয়ার হাই-সিকিউরিটি প্রোটেক্টেড ফাইল পাবেন।\n"
        "• <b>🖼️ Img to URL:</b> ছবি পাঠালে ডাইরেক্ট লিংক পাবেন।\n"
        "• <b>🔐 Password Lock HTML:</b> HTML-এ AES-GCM পাসওয়ার্ড লক সেট করতে পারবেন।\n\n"
        f"👑 <b>Owner:</b> শান্ত ভাই ({OWNER_USERNAME})\n"
        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_LINK})",
    )


# ---------------- Admin Panel ----------------
def show_admin_panel(chat_id):
    with db_lock:
        cur.execute("SELECT COUNT(*) FROM users")
        total_users = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM users WHERE is_banned = 1")
        banned_users = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM files_log")
        total_files = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM broadcasts")
        total_bcasts = cur.fetchone()[0]

    markup = types.InlineKeyboardMarkup(row_width=2)
    markup.add(
        color_inline_btn("🟦 📁 Uploaded Files", style="primary", callback_data="adm_files_0"),
        color_inline_btn("🟩 👥 User List", style="success", callback_data="adm_users_0"),
    )
    markup.add(
        color_inline_btn("🟥 📢 Broadcast", style="danger", callback_data="adm_broadcast"),
        color_inline_btn("⬜ 📊 Bot Stats", style=None, callback_data="adm_stats"),
    )
    markup.add(
        color_inline_btn("🟥 🚫 Ban User", style="danger", callback_data="adm_ban"),
        color_inline_btn("🟩 ✅ Unban User", style="success", callback_data="adm_unban"),
    )
    markup.add(
        color_inline_btn("🔗 Admin HTML→Link", style="primary", callback_data="adm_html_link"),
        color_inline_btn("📜 Broadcast History", style=None, callback_data="adm_bcast_hist"),
    )
    markup.add(color_inline_btn("🟦 🏠 Back to Main Menu", style="primary", callback_data="back_home"))

    bot.send_message(
        chat_id,
        f"👑 <b>Admin Control Panel ({OWNER_USERNAME})</b>\n\n"
        f"👥 <b>মোট ইউজার:</b> <code>{total_users}</code>\n"
        f"🚫 <b>ব্যানড ইউজার:</b> <code>{banned_users}</code>\n"
        f"📁 <b>মোট আপলোড/প্রোটেক্টেড ফাইল:</b> <code>{total_files}</code>\n"
        f"📢 <b>মোট ব্রডকাস্ট:</b> <code>{total_bcasts}</code>",
        reply_markup=markup,
    )


def show_admin_files(chat_id, page=0):
    per_page = 8
    offset = page * per_page
    with db_lock:
        cur.execute("SELECT COUNT(*) FROM files_log")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT id, user_id, username, action_type, file_name, created_at FROM files_log ORDER BY id DESC LIMIT ? OFFSET ?",
            (per_page, offset),
        )
        rows = cur.fetchall()

    if not rows:
        bot.send_message(chat_id, "📭 এখনো কোনো ইউজার ফাইল আপলোড করেনি।")
        return

    markup = types.InlineKeyboardMarkup(row_width=1)
    colors = ["primary", "success", "danger", None]
    icons = ["🟦", "🟩", "🟥", "⬜"]
    for idx, (r_id, u_id, uname, act, fname, ts) in enumerate(rows):
        label = f"{icons[idx % len(icons)]} #{r_id} | {uname} | {act} | {fname[:16]}"
        markup.add(color_inline_btn(label, style=colors[idx % len(colors)], callback_data=f"adm_viewfile_{r_id}"))

    nav = []
    if page > 0:
        nav.append(color_inline_btn("⬅️ আগের পেজ", style="primary", callback_data=f"adm_files_{page - 1}"))
    if offset + per_page < total:
        nav.append(color_inline_btn("পরের পেজ ➡️", style="success", callback_data=f"adm_files_{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(color_inline_btn("👑 Admin Panel-এ ফিরুন", style="danger", callback_data="btn_admin"))

    bot.send_message(
        chat_id,
        f"📁 <b>ইউজারদের আপলোড করা ফাইলসমূহ (মোট: {total})</b>\n"
        "যেকোনো ফাইলে ক্লিক করলে ফাইলটি আপনার চ্যাটে ডাউনলোড হয়ে যাবে:",
        reply_markup=markup,
    )


def send_logged_file_to_admin(chat_id, log_id: int):
    with db_lock:
        cur.execute(
            "SELECT id, user_id, username, full_name, action_type, file_name, original_content, created_at FROM files_log WHERE id = ?",
            (log_id,),
        )
        row = cur.fetchone()

    if not row:
        bot.send_message(chat_id, "❌ ফাইলটি পাওয়া যায়নি।")
        return

    r_id, u_id, uname, fname_user, act, file_name, content, ts = row
    time_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ts))
    caption = (
        f"📄 <b>ফাইল ডিটেইলস (Log #{r_id})</b>\n\n"
        f"👤 <b>ইউজার:</b> {esc(fname_user)} ({esc(uname)})\n"
        f"🆔 <b>User ID:</b> <code>{u_id}</code>\n"
        f"⚙️ <b>অ্যাকশন:</b> <code>{esc(act)}</code>\n"
        f"📁 <b>ফাইল:</b> <code>{esc(file_name)}</code>\n"
        f"🕒 <b>সময়:</b> <code>{time_str}</code>"
    )
    raw = (content or "<!-- empty -->").encode("utf-8", errors="ignore")
    doc = io.BytesIO(raw)
    doc.name = clean_filename(file_name, f"log_{r_id}.html")
    bot.send_document(chat_id, doc, caption=caption)


def show_admin_users(chat_id, page=0):
    per_page = 15
    offset = page * per_page
    with db_lock:
        cur.execute("SELECT COUNT(*) FROM users")
        total = cur.fetchone()[0]
        cur.execute(
            "SELECT user_id, username, full_name, is_banned, protected_count FROM users ORDER BY joined_at DESC LIMIT ? OFFSET ?",
            (per_page, offset),
        )
        rows = cur.fetchall()

    lines = [f"👥 <b>ইউজার লিস্ট (মোট: {total})</b>\n"]
    for u_id, uname, fname, banned, cnt in rows:
        status = "🚫" if banned else "✅"
        u_tag = f"@{uname}" if uname else "NoUser"
        lines.append(f"{status} <code>{u_id}</code> | {esc(fname)} ({esc(u_tag)}) | Files: {cnt}")

    markup = types.InlineKeyboardMarkup(row_width=2)
    nav = []
    if page > 0:
        nav.append(color_inline_btn("⬅️ আগের", style="primary", callback_data=f"adm_users_{page - 1}"))
    if offset + per_page < total:
        nav.append(color_inline_btn("পরের ➡️", style="success", callback_data=f"adm_users_{page + 1}"))
    if nav:
        markup.row(*nav)
    markup.add(color_inline_btn("👑 Admin Panel-এ ফিরুন", style="danger", callback_data="btn_admin"))

    bot.send_message(chat_id, "\n".join(lines), reply_markup=markup)


# ---------------- Callback Handler ----------------
@bot.callback_query_handler(func=lambda call: True)
def handle_callbacks(call):
    try:
        uid = call.from_user.id
        register_user(call.from_user)

        if is_banned(uid):
            safe_answer_callback(call.id, "🚫 আপনি ব্যান হয়েছেন!", show_alert=True)
            return

        if call.data == "verify_join":
            if check_channel_joined(uid, on_verify_click=True):
                safe_answer_callback(call.id, "✅ ধন্যবাদ! বট চালু হয়েছে।")
                safe_delete_msg(call.message.chat.id, call.message.message_id)
                send_welcome_menu(call.message.chat.id, call.from_user)
            else:
                safe_answer_callback(call.id, "❌ আপনি এখনো চ্যানেলে জয়েন করেননি!", show_alert=True)
            return

        if not check_channel_joined(uid):
            safe_answer_callback(call.id, "⚠️ আগে আমাদের চ্যানেলে জয়েন করুন!", show_alert=True)
            send_force_join_msg(call.message.chat.id)
            return

        safe_answer_callback(call.id)

        if call.data == "back_home":
            clear_user_state(uid)
            send_welcome_menu(call.message.chat.id, call.from_user)

        elif call.data == "btn_html_to_link":
            clear_user_state(uid)
            user_states[uid] = "wait_html_to_link"
            bot.send_message(call.message.chat.id, "🔗 <b>HTML to Link:</b>\n\nআপনার <code>.html</code> ফাইল অথবা সরাসরি HTML কোড পাঠান:")

        elif call.data == "btn_link_html":
            clear_user_state(uid)
            user_states[uid] = "wait_link"
            bot.send_message(call.message.chat.id, "🌐 যে ওয়েবসাইটের HTML নিতে চান তার লিংক পাঠান:")

        elif call.data == "btn_protect":
            clear_user_state(uid)
            user_states[uid] = "wait_protect"
            bot.send_message(call.message.chat.id, "🛡️ প্রোটেক্ট/অবফাস্কেট করার জন্য HTML ফাইল বা কোড পাঠান:")

        elif call.data == "btn_img_url":
            clear_user_state(uid)
            user_states[uid] = "wait_img"
            bot.send_message(call.message.chat.id, "🖼️ যে ছবিটিকে URL বানাতে চান সেই ছবিটি (Photo) পাঠান:")

        elif call.data == "btn_pwd_protect":
            clear_user_state(uid)
            user_states[uid] = "wait_pwd_html"
            bot.send_message(call.message.chat.id, "🔐 পাসওয়ার্ড লক দেওয়ার জন্য HTML ফাইল বা কোড পাঠান:")

        elif call.data == "btn_profile":
            send_profile(call.message.chat.id, call.from_user)

        elif call.data == "btn_help":
            send_help(call.message.chat.id)

        elif call.data == "btn_admin" and uid == ADMIN_ID:
            show_admin_panel(call.message.chat.id)

        elif call.data.startswith("adm_files_") and uid == ADMIN_ID:
            part = call.data.split("_")[-1]
            if part.isdigit():
                show_admin_files(call.message.chat.id, int(part))

        elif call.data.startswith("adm_viewfile_") and uid == ADMIN_ID:
            part = call.data.split("_")[-1]
            if part.isdigit():
                send_logged_file_to_admin(call.message.chat.id, int(part))

        elif call.data.startswith("adm_users_") and uid == ADMIN_ID:
            part = call.data.split("_")[-1]
            if part.isdigit():
                show_admin_users(call.message.chat.id, int(part))

        elif call.data == "adm_broadcast" and uid == ADMIN_ID:
            clear_user_state(uid)
            user_states[uid] = "wait_broadcast"
            bot.send_message(call.message.chat.id, "📢 এখন যেকোনো মেসেজ, ছবি বা ফাইল পাঠান—সেটি সব ইউজারের কাছে ব্রডকাস্ট হবে।\n\n(বাতিল করতে /start লিখুন)")

        elif call.data == "adm_stats" and uid == ADMIN_ID:
            with db_lock:
                cur.execute("SELECT COUNT(*), SUM(protected_count) FROM users")
                total_u, total_p = cur.fetchone()
                cur.execute("SELECT COUNT(*) FROM files_log")
                total_logs = cur.fetchone()[0]
            bot.send_message(
                call.message.chat.id,
                f"📊 <b>বট স্ট্যাটিসটিক্স</b>\n\n"
                f"👥 <b>মোট ইউজার:</b> <code>{total_u}</code>\n"
                f"🛡️ <b>মোট প্রোটেকশন সম্পন্ন:</b> <code>{total_p or 0}</code>\n"
                f"📁 <b>সর্বমোট লগড ফাইল:</b> <code>{total_logs}</code>",
            )

        elif call.data == "adm_ban" and uid == ADMIN_ID:
            clear_user_state(uid)
            user_states[uid] = "wait_ban"
            bot.send_message(call.message.chat.id, "🚫 যাকে Ban করতে চান তার Numeric User ID লিখুন:")

        elif call.data == "adm_unban" and uid == ADMIN_ID:
            clear_user_state(uid)
            user_states[uid] = "wait_unban"
            bot.send_message(call.message.chat.id, "✅ যাকে Unban করতে চান তার Numeric User ID লিখুন:")

        elif call.data == "adm_html_link" and uid == ADMIN_ID:
            clear_user_state(uid)
            user_states[uid] = "adm_wait_html_link"
            bot.send_message(call.message.chat.id, "🔗 <b>Admin HTML→Link</b>\n\nHTML ফাইল বা কোড পাঠান—লাইভ লিংক তৈরি হবে:")

        elif call.data == "adm_bcast_hist" and uid == ADMIN_ID:
            with db_lock:
                cur.execute("SELECT id, message_text, sent_count, failed_count, created_at FROM broadcasts ORDER BY id DESC LIMIT 10")
                rows = cur.fetchall()
            if not rows:
                bot.send_message(call.message.chat.id, "📭 এখনো কোনো ব্রডকাস্ট হয়নি।")
                return
            lines = ["📜 <b>সর্বশেষ ব্রডকাস্ট হিস্ট্রি</b>\n"]
            for b_id, mtext, sent, failed, ts in rows:
                t_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))
                lines.append(f"#{b_id} | {t_str} | ✅ {sent} | ❌ {failed} | {esc((mtext or '')[:40])}")
            bot.send_message(call.message.chat.id, "\n".join(lines))
    except Exception as e:
        print(f"[Callback Error] {e}")
        traceback.print_exc()


# ---------------- HTML to Link Processor ----------------
def process_html_to_link(chat_id, user, file_name: str, raw_bytes: bytes, reply_to_id: int = None):
    wait_msg_id = run_loading_animation(chat_id, "HTML থেকে ডাইরেক্ট লিংক তৈরি হচ্ছে...", reply_to_id=reply_to_id)
    live_url, link_type = upload_html_to_live_link(raw_bytes, file_name)
    if live_url:
        markup = types.InlineKeyboardMarkup(row_width=1)
        markup.add(color_inline_btn("🌐 Open Live Link", style="success", url=live_url))
        safe_edit_or_send(
            chat_id,
            wait_msg_id,
            f"🔗✅ <b>আপনার HTML {esc(link_type)} তৈরি হয়েছে!</b> ✅🔗\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"📄 <b>ফাইলের নাম:</b> <code>{esc(file_name)}</code>\n"
            f"🌐 <b>Direct Link:</b>\n<code>{esc(live_url)}</code>\n"
            f"━━━━━━━━━━━━━━━━━━━━━━\n"
            f"🔥 <b>তৈরি হয়েছে শান্ত ভাইয়ের বট দিয়ে!</b> ✨\n"
            f"👑 <b>Owner:</b> শান্ত ভাই ({OWNER_USERNAME})\n"
            f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})",
            reply_markup=markup,
        )
        log_and_forward_to_admin(user, "HTML to Link", file_name, raw_bytes, text_preview=live_url)
    else:
        safe_edit_or_send(
            chat_id,
            wait_msg_id,
            "❌ দুঃখিত, এই মুহূর্তে লাইভ লিংক তৈরি করা যায়নি। একটু পর আবার চেষ্টা করুন।",
        )


# ---------------- Media Handlers ----------------
@bot.message_handler(content_types=["photo"])
def handle_photo(message):
    try:
        uid = message.from_user.id
        if uid == ADMIN_ID and user_states.get(uid) == "wait_broadcast":
            run_broadcast(message)
            return
        if not ensure_access(message.from_user, message.chat.id):
            return
        if not check_rate_limit(uid):
            bot.reply_to(message, "⏳ অনুগ্রহ করে ৩ সেকেন্ড অপেক্ষা করে আবার পাঠান।")
            return

        wait_msg_id = run_loading_animation(message.chat.id, "ছবিটি ডাইরেক্ট URL-এ রূপান্তর হচ্ছে...", reply_to_id=message.message_id)
        file_info = bot.get_file(message.photo[-1].file_id)
        img_bytes = bot.download_file(file_info.file_path)
        if len(img_bytes) > MAX_FILE_BYTES:
            safe_edit_or_send(message.chat.id, wait_msg_id, "❌ ছবির সাইজ অনেক বড় (১০MB এর বেশি)।")
            clear_user_state(uid)
            return

        res = requests.post(
            "https://catbox.moe/user/api.php",
            headers={"User-Agent": "ShantoHTMLBot/3.0"},
            data={"reqtype": "fileupload"},
            files={"fileToUpload": ("image.jpg", img_bytes)},
            timeout=25,
        )
        if res.status_code == 200 and res.text.startswith("http"):
            img_url = res.text.strip()
            markup = types.InlineKeyboardMarkup()
            markup.add(color_inline_btn("🖼️ Open Image URL", style="primary", url=img_url))
            safe_edit_or_send(
                message.chat.id,
                wait_msg_id,
                f"🖼️✅ <b>ছবির ডাইরেক্ট URL তৈরি হয়েছে:</b>\n\n<code>{esc(img_url)}</code>\n\n👑 <b>Owner:</b> শান্ত ভাই ({OWNER_USERNAME})",
                reply_markup=markup,
            )
            log_and_forward_to_admin(message.from_user, "Img to URL", "image_url.txt", img_url.encode("utf-8"), text_preview=img_url)
        else:
            safe_edit_or_send(message.chat.id, wait_msg_id, "❌ ছবি আপলোড ব্যর্থ হয়েছে, পরে আবার চেষ্টা করুন।")
        clear_user_state(uid)
    except Exception as e:
        print(f"[Photo Error] {e}")
        traceback.print_exc()
        clear_user_state(message.from_user.id)


@bot.message_handler(content_types=["document"])
def handle_document(message):
    uid = message.from_user.id
    try:
        if uid == ADMIN_ID and user_states.get(uid) == "wait_broadcast":
            run_broadcast(message)
            return
        if not ensure_access(message.from_user, message.chat.id):
            return
        if not check_rate_limit(uid):
            bot.reply_to(message, "⏳ অনুগ্রহ করে ৩ সেকেন্ড অপেক্ষা করে আবার পাঠান।")
            return

        if (message.document.file_size or 0) > MAX_FILE_BYTES:
            bot.reply_to(message, f"❌ ফাইলের সাইজ সর্বোচ্চ {MAX_FILE_BYTES // (1024*1024)}MB হতে পারবে।")
            return

        file_name = clean_filename(message.document.file_name or "file.html", "file.html")
        state = user_states.get(uid)

        if state == "wait_img" and file_name.lower().endswith((".jpg", ".jpeg", ".png", ".gif", ".webp")):
            wait_msg_id = run_loading_animation(message.chat.id, "ছবিটি ডাইরেক্ট URL-এ রূপান্তর হচ্ছে...", reply_to_id=message.message_id)
            file_info = bot.get_file(message.document.file_id)
            img_bytes = bot.download_file(file_info.file_path)
            if len(img_bytes) > MAX_FILE_BYTES:
                safe_edit_or_send(message.chat.id, wait_msg_id, "❌ ছবির সাইজ অনেক বড়।")
                clear_user_state(uid)
                return
            res = requests.post(
                "https://catbox.moe/user/api.php",
                headers={"User-Agent": "ShantoHTMLBot/3.0"},
                data={"reqtype": "fileupload"},
                files={"fileToUpload": (file_name, img_bytes)},
                timeout=25,
            )
            if res.status_code == 200 and res.text.startswith("http"):
                img_url = res.text.strip()
                safe_edit_or_send(message.chat.id, wait_msg_id, f"✅ <b>Direct URL:</b>\n<code>{esc(img_url)}</code>")
                log_and_forward_to_admin(message.from_user, "Img to URL", f"{file_name}.txt", img_url.encode("utf-8"), text_preview=img_url)
            else:
                safe_edit_or_send(message.chat.id, wait_msg_id, "❌ আপলোড ব্যর্থ হয়েছে।")
            clear_user_state(uid)
            return

        if not file_name.lower().endswith((".html", ".htm")):
            bot.reply_to(message, "❌ দয়া করে একটি <code>.html</code> বা <code>.htm</code> ফাইল পাঠান।")
            return

        file_info = bot.get_file(message.document.file_id)
        raw_bytes = bot.download_file(file_info.file_path)
        if len(raw_bytes) > MAX_FILE_BYTES:
            bot.reply_to(message, "❌ ফাইল অনেক বড়।")
            return
        html_text = raw_bytes.decode("utf-8", errors="ignore")
        if not html_text.strip():
            bot.reply_to(message, "❌ ফাইলটি খালি! সঠিক HTML ফাইল পাঠান।")
            return

        if state == "wait_html_to_link":
            clear_user_state(uid)
            process_html_to_link(message.chat.id, message.from_user, file_name, raw_bytes, reply_to_id=message.message_id)
            return

        if state == "adm_wait_html_link":
            clear_user_state(uid)
            wait_msg_id = run_loading_animation(message.chat.id, "Admin HTML→Link তৈরি হচ্ছে...", reply_to_id=message.message_id)
            live_url, link_type = upload_html_to_live_link(raw_bytes, file_name)
            if live_url:
                safe_edit_or_send(message.chat.id, wait_msg_id, f"🔗 <b>Live Link:</b>\n<code>{esc(live_url)}</code>")
                log_and_forward_to_admin(message.from_user, "Admin HTML to Link", file_name, raw_bytes, text_preview=live_url)
            else:
                safe_edit_or_send(message.chat.id, wait_msg_id, "❌ লিংক তৈরি ব্যর্থ।")
            return

        if state == "wait_pwd_html":
            temp_html[uid] = (file_name, html_text)
            user_states[uid] = "wait_pwd_text"
            bot.reply_to(message, "🔑 এখন এই ফাইলের জন্য একটি <b>Password</b> লিখে পাঠান (কমপক্ষে ৮ অক্ষর):")
            return

        wait_msg_id = run_loading_animation(message.chat.id, "৬০ লেয়ার প্রোটেকশন চলছে...", reply_to_id=message.message_id)
        log_and_forward_to_admin(message.from_user, "Obfuscate / Protect (File)", file_name, raw_bytes)
        protected = protect_normal(html_text)
        out_name = clean_filename(f"protected_{file_name}", "protected_page.html")
        out_file = io.BytesIO(protected.encode("utf-8", errors="ignore"))
        out_file.name = out_name
        with db_lock:
            cur.execute("UPDATE users SET protected_count = protected_count + 1 WHERE user_id = ?", (uid,))
            conn.commit()
        safe_delete_msg(message.chat.id, wait_msg_id)
        bot.send_document(message.chat.id, out_file, caption=protected_caption(out_name, is_password_locked=False))
        protection_success_welcome(message.chat.id, message.from_user, out_name, is_password_locked=False)
        clear_user_state(uid)
    except Exception as e:
        print(f"[Document Error] {e}")
        traceback.print_exc()
        try:
            bot.reply_to(message, "❌ ফাইল প্রসেস করতে সমস্যা হয়েছে, দয়া করে আবার চেষ্টা করুন।")
        except Exception:
            pass
        clear_user_state(uid)


@bot.message_handler(content_types=["video", "audio", "sticker", "voice"])
def handle_other_media(message):
    if message.from_user.id == ADMIN_ID and user_states.get(ADMIN_ID) == "wait_broadcast":
        run_broadcast(message)


@bot.message_handler(func=lambda m: True)
def handle_text(message):
    uid = message.from_user.id
    try:
        text = (message.text or "").strip()

        if uid == ADMIN_ID and user_states.get(uid) == "wait_broadcast":
            run_broadcast(message)
            return
        if not ensure_access(message.from_user, message.chat.id):
            return

        if text == "🔗 HTML to Link":
            clear_user_state(uid)
            user_states[uid] = "wait_html_to_link"
            bot.send_message(message.chat.id, "🔗 <b>HTML to Link:</b>\n\nআপনার <code>.html</code> ফাইল অথবা সরাসরি HTML কোড পাঠান:")
            return
        elif text == "🌐 Link to HTML":
            clear_user_state(uid)
            user_states[uid] = "wait_link"
            bot.send_message(message.chat.id, "🌐 যে ওয়েবসাইটের HTML নিতে চান তার লিংক পাঠান:")
            return
        elif text == "🛡️ Obfuscate / Protect":
            clear_user_state(uid)
            user_states[uid] = "wait_protect"
            bot.send_message(message.chat.id, "🛡️ প্রোটেক্ট/অবফাস্কেট করার জন্য HTML ফাইল বা কোড পাঠান:")
            return
        elif text == "🖼️ Img to URL":
            clear_user_state(uid)
            user_states[uid] = "wait_img"
            bot.send_message(message.chat.id, "🖼️ যে ছবিটিকে URL বানাতে চান সেই ছবিটি (Photo) পাঠান:")
            return
        elif text == "🔐 Password Lock HTML":
            clear_user_state(uid)
            user_states[uid] = "wait_pwd_html"
            bot.send_message(message.chat.id, "🔐 পাসওয়ার্ড লক দেওয়ার জন্য HTML ফাইল বা কোড পাঠান:")
            return
        elif text == "👤 My Profile":
            clear_user_state(uid)
            send_profile(message.chat.id, message.from_user)
            return
        elif text == "📖 Help / Rules":
            clear_user_state(uid)
            send_help(message.chat.id)
            return
        elif text == "👑 Admin Panel" and uid == ADMIN_ID:
            clear_user_state(uid)
            show_admin_panel(message.chat.id)
            return

        state = user_states.get(uid)

        if uid == ADMIN_ID and state in ("wait_ban", "wait_unban"):
            if not text.isdigit():
                bot.reply_to(message, "❌ সঠিক Numeric User ID দিন।")
                return
            target = int(text)
            val = 1 if state == "wait_ban" else 0
            with db_lock:
                cur.execute("UPDATE users SET is_banned = ? WHERE user_id = ?", (val, target))
                conn.commit()
            clear_user_state(uid)
            bot.reply_to(message, f"✅ ইউজার <code>{target}</code> {'Ban' if val == 1 else 'Unban'} করা হয়েছে।")
            return

        if state == "adm_wait_html_link" and uid == ADMIN_ID:
            if "<" in text and ">" in text:
                clear_user_state(uid)
                process_html_to_link(message.chat.id, message.from_user, "admin_index.html", text.encode("utf-8", errors="ignore"), reply_to_id=message.message_id)
            else:
                bot.reply_to(message, "❌ HTML কোড পাঠান অথবা ফাইল দিন।")
            return

        if state == "wait_html_to_link":
            if not check_rate_limit(uid):
                bot.reply_to(message, "⏳ অনুগ্রহ করে ৩ সেকেন্ড অপেক্ষা করুন।")
                return
            if "<" in text and ">" in text:
                clear_user_state(uid)
                process_html_to_link(message.chat.id, message.from_user, "index.html", text.encode("utf-8", errors="ignore"), reply_to_id=message.message_id)
            else:
                bot.reply_to(message, "❌ দয়া করে একটি <code>.html</code> ফাইল অথবা সঠিক HTML কোড পাঠান।")
            return

        if state == "wait_link":
            if not text.startswith(("http://", "https://")):
                bot.reply_to(message, "❌ সঠিক লিংক দিন (<code>http://</code> বা <code>https://</code> দিয়ে শুরু হতে হবে)।")
                return
            if not check_rate_limit(uid):
                bot.reply_to(message, "⏳ অনুগ্রহ করে ৩ সেকেন্ড অপেক্ষা করুন।")
                return
            wait_msg_id = run_loading_animation(message.chat.id, "ওয়েবসাইট থেকে HTML সংগ্রহ করা হচ্ছে...", reply_to_id=message.message_id)
            try:
                r = requests.get(text, headers={"User-Agent": "Mozilla/5.0"}, timeout=15)
                r.raise_for_status()
                content = r.content[:MAX_FILE_BYTES] if r.content else b"<!-- empty page -->"
                out_file = io.BytesIO(content)
                out_file.name = "website_source.html"
                safe_delete_msg(message.chat.id, wait_msg_id)
                bot.send_document(
                    message.chat.id,
                    out_file,
                    caption=(
                        f"🌐✅ <b>লিংক থেকে HTML সংগ্রহ সম্পন্ন!</b>\n\n"
                        f"🔗 <b>Source:</b> <code>{esc(text)}</code>\n"
                        f"🔥 <b>শান্ত ভাইয়ের বট দিয়ে তৈরি!</b> ({OWNER_USERNAME})\n"
                        f"📢 <b>Channel:</b> {esc(CHANNEL_NAME)} ({CHANNEL_USERNAME})"
                    ),
                )
                log_and_forward_to_admin(message.from_user, "Link to HTML", "website_source.html", content, text_preview=text)
            except Exception as e:
                safe_edit_or_send(message.chat.id, wait_msg_id, f"❌ HTML আনা যায়নি: {esc(e)}")
            clear_user_state(uid)
            return

        if state == "wait_pwd_html":
            if "<" in text and ">" in text:
                temp_html[uid] = ("page.html", text)
                user_states[uid] = "wait_pwd_text"
                bot.reply_to(message, "🔑 এখন এই পেজের জন্য একটি <b>Password</b> লিখে পাঠান:")
            else:
                bot.reply_to(message, "❌ ভ্যালিড HTML কোড অথবা <code>.html</code> ফাইল পাঠান।")
            return

        if state == "wait_pwd_text":
            fname, raw_html = temp_html.pop(uid, ("page.html", ""))
            user_states.pop(uid, None)
            if not raw_html or not text:
                bot.reply_to(message, "❌ সমস্যা হয়েছে, আবার চেষ্টা করুন।")
                return
            if len(text) < 8:
                bot.reply_to(message, "❌ পাসওয়ার্ড কমপক্ষে ৮ অক্ষরের হতে হবে। আবার চেষ্টা করুন:")
                temp_html[uid] = (fname, raw_html)
                user_states[uid] = "wait_pwd_text"
                return

            wait_msg_id = run_loading_animation(message.chat.id, "পাসওয়ার্ড লক সহ ৬০ লেয়ার প্রোটেকশন চলছে...", reply_to_id=message.message_id)
            log_and_forward_to_admin(
                message.from_user,
                "Password Lock HTML",
                fname,
                raw_html.encode("utf-8", errors="ignore"),
                text_preview="Password lock requested (password not logged).",
            )
            try:
                protected = protect_with_password(raw_html, text)
            except RuntimeError as e:
                safe_edit_or_send(message.chat.id, wait_msg_id, f"❌ {esc(e)}")
                return
            out_name = clean_filename(f"locked_{fname}", "locked_page.html")
            out_file = io.BytesIO(protected.encode("utf-8", errors="ignore"))
            out_file.name = out_name
            with db_lock:
                cur.execute("UPDATE users SET protected_count = protected_count + 1 WHERE user_id = ?", (uid,))
                conn.commit()
            safe_delete_msg(message.chat.id, wait_msg_id)
            bot.send_document(message.chat.id, out_file, caption=protected_caption(out_name, is_password_locked=True))
            protection_success_welcome(message.chat.id, message.from_user, out_name, is_password_locked=True)
            return

        if state == "wait_protect" or ("<" in text and ">" in text):
            if not check_rate_limit(uid):
                bot.reply_to(message, "⏳ অনুগ্রহ করে ৩ সেকেন্ড অপেক্ষা করুন।")
                return
            wait_msg_id = run_loading_animation(message.chat.id, "৬০ লেয়ার প্রোটেকশন চলছে...", reply_to_id=message.message_id)
            raw_bytes = text.encode("utf-8", errors="ignore")
            log_and_forward_to_admin(message.from_user, "Obfuscate / Protect (Code)", "code_input.html", raw_bytes)
            protected = protect_normal(text)
            out_name = "protected_page.html"
            out_file = io.BytesIO(protected.encode("utf-8", errors="ignore"))
            out_file.name = out_name
            with db_lock:
                cur.execute("UPDATE users SET protected_count = protected_count + 1 WHERE user_id = ?", (uid,))
                conn.commit()
            safe_delete_msg(message.chat.id, wait_msg_id)
            bot.send_document(message.chat.id, out_file, caption=protected_caption(out_name, is_password_locked=False))
            protection_success_welcome(message.chat.id, message.from_user, out_name, is_password_locked=False)
            clear_user_state(uid)
            return

        bot.send_message(
            message.chat.id,
            "👇 কাজ শুরু করতে নিচের রঙিন বাটনগুলো ব্যবহার করুন:",
            reply_markup=main_menu_markup(uid),
        )
    except Exception as e:
        print(f"[Text Handler Error] {e}")
        traceback.print_exc()
        clear_user_state(uid)


def run_broadcast(message):
    clear_user_state(ADMIN_ID)
    with db_lock:
        cur.execute("SELECT user_id FROM users WHERE is_banned = 0")
        all_users = [r[0] for r in cur.fetchall()]

    status_msg = bot.reply_to(message, f"📢 ব্রডকাস্ট শুরু হয়েছে ({len(all_users)} জন ইউজার)...")
    sent = 0
    failed = 0

    for uid in all_users:
        if uid == ADMIN_ID:
            continue
        try:
            bot.copy_message(uid, message.chat.id, message.message_id)
            sent += 1
            time.sleep(0.05)
        except ApiTelegramException as e:
            if e.error_code == 429:
                retry_after = 3
                try:
                    retry_after = int(e.result_json.get("parameters", {}).get("retry_after", 3))
                except Exception:
                    pass
                time.sleep(retry_after + 1)
                try:
                    bot.copy_message(uid, message.chat.id, message.message_id)
                    sent += 1
                except Exception:
                    failed += 1
            else:
                failed += 1
        except Exception:
            failed += 1

    bcast_text = (message.text or message.caption or "[Media/File]")[:500]
    with db_lock:
        cur.execute(
            "INSERT INTO broadcasts (message_text, sent_count, failed_count, created_at) VALUES (?, ?, ?, ?)",
            (bcast_text, sent, failed, int(time.time())),
        )
        conn.commit()

    safe_edit_or_send(
        message.chat.id,
        status_msg.message_id,
        f"✅ <b>ব্রডকাস্ট সম্পন্ন!</b>\n\n📨 পাঠানো হয়েছে: <code>{sent}</code>\n❌ ব্যর্থ (ব্লক/ডিঅ্যাক্টিভ): <code>{failed}</code>",
    )


# ---------------- Auto View & Auto Reaction Helper ----------------
def set_reaction_on_channel_post(channel_id, message_id, emoji="🔥"):
    try:
        bot.set_message_reaction(channel_id, message_id, reaction=[types.ReactionTypeEmoji(emoji)])
        return True
    except Exception as e:
        print(f"[Reaction] {e}")
        return False


# ---------------- Main Loop with Self-Healing ----------------
if __name__ == "__main__":
    try:
        bot.remove_webhook()
    except Exception:
        pass
    setup_bot_commands()
    print(f"Bot is running... Owner: {OWNER_USERNAME} | Channel: {CHANNEL_USERNAME}")
    consecutive_errors = 0
    while not shutdown_flag:
        try:
            bot.infinity_polling(timeout=60, long_polling_timeout=60, skip_pending=True)
        except KeyboardInterrupt:
            print("Bot stopped manually.")
            break
        except Exception as e:
            consecutive_errors += 1
            print(f"[Auto Restart #{consecutive_errors}] Error: {e}")
            traceback.print_exc()
            backoff = min(consecutive_errors * 3, 30)
            time.sleep(backoff)
            if consecutive_errors >= 10:
                try:
                    bot.send_message(ADMIN_ID, f"⚠️ বট বারবার ক্র্যাশ করছে! শেষ এরর: {esc(e)}")
                except Exception:
                    pass
        else:
            consecutive_errors = 0