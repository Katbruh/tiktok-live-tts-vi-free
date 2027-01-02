import asyncio
import io
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import scrolledtext
import traceback
import edge_tts
import keyboard
import pygame
from gtts import gTTS
from TikTokLive import TikTokLiveClient
from TikTokLive.events import ConnectEvent, CommentEvent, DisconnectEvent, JoinEvent

# --- CONFIGURATION ---
TIKTOK_USERNAME = "kitkatgold7"    # Your TikTok @handle (no @)
CHECK_INTERVAL = 5                 # Seconds between checking if you're live
TTS_ENGINE = "gtts"                # Starting engine: "gtts" (Chị Google) or "edge" (HoaiMy)
EDGE_VOICE = "vi-VN-HoaiMyNeural"  # Used only when engine = "edge"
VOLUME_PERCENT = 100               # Starting volume (gtts: 0-100%, edge: 0-200%)
VOLUME_STEP = 10                   # % change per button/hotkey press
SPEED_PERCENT = 0                  # Starting speed change (-50% to +100%, pitch preserved)
SPEED_STEP = 5                     # % change per speed button press
AUDIO_DEVICE = None                # Leave None for default
MAX_CHARS = 150                    # Ignore super long spam comments
MAX_QUEUE_SIZE = 20                # Clear waiting queue when reaching 20 messages
MAX_NUMBER_DIGITS = 10             # Ignore spam numbers longer than 10 digits
MAX_LOG_LINES = 300                # Cap GUI log lines to prevent lag on long streams
DUPLICATE_WINDOW_SEC = 12          # Ignore identical comments within 12 seconds
TTS_TIMEOUT = 6                    # Seconds before retrying a stuck TTS request
TTS_RETRIES = 2                    # Total attempts per message before dropping

# Hotkeys
PAUSE_HOTKEY = "f8"
VOL_DOWN_HOTKEY = "f9"
VOL_UP_HOTKEY = "f10"
SKIP_HOTKEY = "f12"

# --- 1. VIETNAMESE SHORTHAND EXPANDER ---
SHORTHAND_MAP = {
    # Everyday chat shorthand
    "ko": "không",
    "k": "không",
    "kh": "không",
    "hog": "hong",
    "đc": "được",
    "dc": "được",
    "r": "rồi",
    "j": "gì",
    "v": "vậy",
    "z": "vậy",
    "vs": "với",
    "cx": "cũng",
    "nx": "nữa",
    "mn": "mọi người",
    "ae": "anh em",
    "ng": "người",
    "ngta": "người ta",
    "t": "tao",
    "m": "mày",
    "mk": "mình",
    "b": "bạn",
    "a": "anh",
    "e": "em",
    "cj": "chị",
    "nka": "nha",
    "zo": "dô",
    "thg": "thằng",
    "thk": "thằng",
    "đg": "đang",
    "đag": "đang",
    "ch": "chưa",
    "chx": "chưa",
    "trc": "trước",
    "tr": "trời",
    "th": "thôi",
    "ms": "mới",
    "đr": "đúng rồi",
    "kbt": "không biết",
    "nch": "nói chuyện",
    "bh": "bây giờ",
    "hnay": "hôm nay",
    "hqua": "hôm qua",
    "trg": "trong",
    "nhìu": "nhiều",
    "ns": "nói",
    "lm": "làm",
    "s": "sao",
    "ntn": "như thế nào",
    "tnao": "thế nào",
    "nhg": "nhưng",
    "nhm": "nhưng mà",
    "nma": "nhưng mà",
    "nhma": "nhưng mà",
    "lun": "luôn",
    "wa": "quá",
    "qá": "quá",
    "bik": "biết",
    "bt": "biết",
    "bth": "bình thường",
    "h": "giờ",
    "uk": "ừ",
    "uh": "ừ",
    "iu": "yêu",
    "nt": "nhắn tin",
    "kb": "kết bạn",
    "đt": "điện thoại",
    "ny": "người yêu",
    "vk": "vợ",
    "ck": "chồng",
    "xl": "xin lỗi",

    # TikTok & gaming slang
    "fl": "follow",
    "tym": "tim",
    "ib": "inbox",
    "sp": "support",
    "jg": "đi rừng",
    "cb": "combat",
    "ulti": "chiêu cuối",
    "ult": "chiêu cuối",
    "gg": "hay quá",
    "ez": "dễ",
    "afk": "treo máy",
    "acc": "tài khoản",
    "kc": "kim cương",
    "tks": "cảm ơn",
    "thx": "cảm ơn",
    "tlt": "tỉ lệ thắng",
    "dmg": "sát thương",
    "cd": "hồi chiêu",
    "def": "thủ",
}

# --- 2. BAD-WORD BLACKLIST (Whole-word match, case-insensitive) ---
BAD_WORDS = [
    # Vietnamese profanity & teencode
    "đm", "dm", "đcm", "dcm", "đmm", "dmm", "vl", "vcl", "vkl",
    "cl", "clm", "cmm", "cc", "đéo", "deo", "địt", "dit", "đụ",
    "lồn", "cặc", "buồi", "đĩ", "phò", "óc chó", "oc cho",
    "súc vật", "suc vat", "mẹ mày", "me may", "bố mày", "bo may",

    # English profanity & slurs
    "fuck", "fck", "shit", "bitch", "stfu", "wtf", "kys",
    "retard", "nigga", "nigger",

    # TikTok spam / ban-risk phrases
    "tài xỉu", "cá độ", "link bio", "buff fl", "hack", "nhận kc miễn phí",
]

# --- 3. USER BLACKLIST (TikTok @handles in lowercase, without @) ---
USER_BLACKLIST = {
    # "kitkatgold7",  # Uncomment this to mute your own messages later
    # "troll_username_1",
}

# Precompile regex for fast whole-word bad-word checking
BAD_WORD_PATTERN = re.compile(
    r"\b(?:" + "|".join(re.escape(w) for w in BAD_WORDS) + r")\b",
    re.IGNORECASE,
)

VI_DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
VI_UNITS = ["", "nghìn", "triệu", "tỷ"]

# Live runtime state
current_engine = TTS_ENGINE
current_volume = max(0, min(100 if current_engine == "gtts" else 200, VOLUME_PERCENT))
current_speed = max(-50, min(100, SPEED_PERCENT))
is_paused = False
ffmpeg_warned = False
_syncing_sliders = False

# Shared references for GUI -> asyncio callbacks
backend_loop = None
clear_queue_callback = None
delete_item_callback = None
test_tts_callback = None
visible_queue_ids: list[int] = []

# Initialize audio player
if AUDIO_DEVICE:
    pygame.mixer.init(devicename=AUDIO_DEVICE)
else:
    pygame.mixer.init()


# --- GUI SETUP ---
root = tk.Tk()
root.title(f"TikTok Live TTS - {TIKTOK_USERNAME}")
root.geometry("650x610")
root.configure(bg="#18181b")

top_bar = tk.Frame(root, bg="#18181b")
top_bar.pack(fill=tk.X, padx=10, pady=(10, 5))

status_label = tk.Label(
    top_bar,
    text=f"Waiting for @{TIKTOK_USERNAME} to go live...",
    fg="#facc15",
    bg="#18181b",
    font=("Segoe UI", 10, "bold"),
)
status_label.pack(side=tk.LEFT)

# Now Playing bar
now_playing_label = tk.Label(
    root,
    text="Đang đọc: (trống)",
    fg="#38bdf8",
    bg="#27272a",
    anchor="w",
    padx=8,
    pady=4,
    font=("Segoe UI", 9, "bold"),
)
now_playing_label.pack(fill=tk.X, padx=10, pady=(0, 5))

# Queue Panel
queue_header = tk.Label(
    root,
    text=f"Hàng đợi (0/{MAX_QUEUE_SIZE}) — Double-click để xóa 1 tin:",
    fg="#a1a1aa",
    bg="#18181b",
    anchor="w",
    font=("Segoe UI", 9, "bold"),
)
queue_header.pack(fill=tk.X, padx=10)

queue_listbox = tk.Listbox(
    root,
    height=5,
    bg="#09090b",
    fg="#fde047",
    selectbackground="#3f3f46",
    font=("Consolas", 9),
    borderwidth=0,
    highlightthickness=0,
)
queue_listbox.pack(fill=tk.X, padx=10, pady=(2, 6))

# Log Panel
log_header = tk.Label(
    root,
    text="Log:",
    fg="#a1a1aa",
    bg="#18181b",
    anchor="w",
    font=("Segoe UI", 9, "bold"),
)
log_header.pack(fill=tk.X, padx=10)

log_box = scrolledtext.ScrolledText(
    root,
    bg="#09090b",
    fg="#f4f4f5",
    font=("Consolas", 9),
    state=tk.DISABLED,
    wrap=tk.WORD,
    borderwidth=0,
)
log_box.pack(fill=tk.BOTH, expand=True, padx=10, pady=(2, 6))

# --- SLIDERS PANEL (Volume & Speed) ---
sliders_frame = tk.Frame(root, bg="#27272a", padx=8, pady=6)
sliders_frame.pack(fill=tk.X, padx=10, pady=(0, 6))

# Volume row
vol_row = tk.Frame(sliders_frame, bg="#27272a")
vol_row.pack(fill=tk.X, pady=(0, 4))

tk.Label(
    vol_row, text="Âm lượng:", width=9, anchor="w",
    fg="#e4e4e7", bg="#27272a", font=("Segoe UI", 9, "bold")
).pack(side=tk.LEFT)

vol_minus_btn = tk.Button(
    vol_row, text="-", width=3, bg="#3f3f46", fg="#ffffff", relief=tk.FLAT
)
vol_minus_btn.pack(side=tk.LEFT, padx=(0, 4))

vol_slider = tk.Scale(
    vol_row,
    from_=0,
    to=100 if current_engine == "gtts" else 200,
    orient=tk.HORIZONTAL,
    showvalue=False,
    bg="#27272a",
    fg="#ffffff",
    troughcolor="#09090b",
    highlightthickness=0,
    activebackground="#38bdf8",
)
vol_slider.set(current_volume)
vol_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

vol_plus_btn = tk.Button(
    vol_row, text="+", width=3, bg="#3f3f46", fg="#ffffff", relief=tk.FLAT
)
vol_plus_btn.pack(side=tk.LEFT, padx=(4, 6))

vol_value_label = tk.Label(
    vol_row, text=f"{current_volume}%", width=6, anchor="e",
    fg="#38bdf8", bg="#27272a", font=("Consolas", 9, "bold")
)
vol_value_label.pack(side=tk.LEFT)

# Speed row
speed_row = tk.Frame(sliders_frame, bg="#27272a")
speed_row.pack(fill=tk.X)

tk.Label(
    speed_row, text="Tốc độ:", width=9, anchor="w",
    fg="#e4e4e7", bg="#27272a", font=("Segoe UI", 9, "bold")
).pack(side=tk.LEFT)

speed_minus_btn = tk.Button(
    speed_row, text="-", width=3, bg="#3f3f46", fg="#ffffff", relief=tk.FLAT
)
speed_minus_btn.pack(side=tk.LEFT, padx=(0, 4))

speed_slider = tk.Scale(
    speed_row,
    from_=-50,
    to=100,
    resolution=5,
    orient=tk.HORIZONTAL,
    showvalue=False,
    bg="#27272a",
    fg="#ffffff",
    troughcolor="#09090b",
    highlightthickness=0,
    activebackground="#4ade80",
)
speed_slider.set(current_speed)
speed_slider.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

speed_plus_btn = tk.Button(
    speed_row, text="+", width=3, bg="#3f3f46", fg="#ffffff", relief=tk.FLAT
)
speed_plus_btn.pack(side=tk.LEFT, padx=(4, 6))

speed_value_label = tk.Label(
    speed_row, text=f"{current_speed:+d}%", width=6, anchor="e",
    fg="#4ade80", bg="#27272a", font=("Consolas", 9, "bold")
)
speed_value_label.pack(side=tk.LEFT)

# Test TTS bar
test_bar = tk.Frame(root, bg="#18181b")
test_bar.pack(fill=tk.X, padx=10, pady=(0, 6))

test_entry = tk.Entry(
    test_bar,
    bg="#27272a",
    fg="#ffffff",
    insertbackground="#ffffff",
    relief=tk.FLAT,
    font=("Segoe UI", 9),
)
test_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 6))

# Control Buttons bar
btn_bar = tk.Frame(root, bg="#18181b")
btn_bar.pack(fill=tk.X, padx=10, pady=(0, 10))


def get_max_vol() -> int:
    return 100 if current_engine == "gtts" else 200


def log(msg: str):
    """Thread-safe log printer with line cap to prevent memory bloat."""
    def _append():
        log_box.configure(state=tk.NORMAL)
        log_box.insert(tk.END, msg + "\n")
        line_count = int(log_box.index("end-1c").split(".")[0])
        if line_count > MAX_LOG_LINES:
            log_box.delete("1.0", f"{line_count - MAX_LOG_LINES + 1}.0")
        log_box.see(tk.END)
        log_box.configure(state=tk.DISABLED)

    root.after(0, _append)


def set_status(text: str, color: str = "#4ade80"):
    root.after(0, lambda: status_label.configure(text=text, fg=color))


def update_queue_ui(now_playing: str, entries: list[tuple[int, str]]):
    """Updates Now Playing and the visible Queue list in the GUI."""
    def _refresh():
        global visible_queue_ids
        visible_queue_ids = [eid for eid, _ in entries]
        prefix = "[PAUSED] " if is_paused else ""
        now_playing_label.configure(
            text=f"{prefix}Đang đọc: {now_playing}" if now_playing else f"{prefix}Đang đọc: (trống)",
            fg="#f87171" if is_paused else "#38bdf8",
        )
        queue_header.configure(
            text=f"Hàng đợi ({len(entries)}/{MAX_QUEUE_SIZE}) — Double-click để xóa 1 tin:"
        )
        queue_listbox.delete(0, tk.END)
        for idx, (_, item) in enumerate(entries, start=1):
            queue_listbox.insert(tk.END, f"{idx}. {item}")

    root.after(0, _refresh)


def set_volume(new_vol: int, log_change: bool = True):
    """Sets volume percentage and syncs slider + pygame."""
    global current_volume
    current_volume = max(0, min(get_max_vol(), int(new_vol)))
    if current_engine == "gtts":
        pygame.mixer.music.set_volume(current_volume / 100.0)

    def _sync():
        global _syncing_sliders
        _syncing_sliders = True
        vol_slider.set(current_volume)
        vol_value_label.configure(text=f"{current_volume}%")
        _syncing_sliders = False

    root.after(0, _sync)
    if log_change:
        log(f"[TTS] Volume set to {current_volume}%")


def change_volume(delta: int):
    set_volume(current_volume + delta, log_change=True)


def on_vol_slider(val: str):
    if _syncing_sliders:
        return
    set_volume(int(float(val)), log_change=False)


def set_speed(new_speed: int, log_change: bool = True):
    """Sets pitch-preserved speed percentage (-50% to +100%) and syncs slider."""
    global current_speed
    current_speed = max(-50, min(100, int(new_speed)))

    def _sync():
        global _syncing_sliders
        _syncing_sliders = True
        speed_slider.set(current_speed)
        speed_value_label.configure(text=f"{current_speed:+d}%")
        _syncing_sliders = False

    root.after(0, _sync)
    if log_change:
        log(f"[TTS] Speed set to {current_speed:+d}%")


def change_speed(delta: int):
    set_speed(current_speed + delta, log_change=True)


def on_speed_slider(val: str):
    if _syncing_sliders:
        return
    set_speed(int(float(val)), log_change=False)


def skip_current():
    """Stops the currently playing TTS message immediately."""
    if pygame.mixer.music.get_busy():
        pygame.mixer.music.stop()
        log("[TTS] Skipped current message.")


def toggle_pause():
    """Pauses/resumes TTS reading (stops current audio and ignores new chat while paused)."""
    global is_paused
    is_paused = not is_paused
    if is_paused and pygame.mixer.music.get_busy():
        pygame.mixer.music.stop()

    def _update_btn():
        pause_btn.configure(
            text="Resume (F8)" if is_paused else "Pause (F8)",
            bg="#16a34a" if is_paused else "#3f3f46",
        )
        if is_paused:
            now_playing_label.configure(text="[PAUSED] Đang tạm dừng TTS", fg="#f87171")
        else:
            now_playing_label.configure(text="Đang đọc: (trống)", fg="#38bdf8")

    root.after(0, _update_btn)
    log("[TTS] Paused." if is_paused else "[TTS] Resumed.")


def toggle_engine():
    """Switches between gTTS (Chị Google) and Edge TTS live."""
    global current_engine, current_volume
    current_engine = "edge" if current_engine == "gtts" else "gtts"
    max_v = get_max_vol()
    current_volume = min(current_volume, max_v)

    def _update_btn():
        global _syncing_sliders
        _syncing_sliders = True
        engine_btn.configure(text=f"Engine: {current_engine.upper()}")
        vol_slider.configure(to=max_v)
        vol_slider.set(current_volume)
        vol_value_label.configure(text=f"{current_volume}%")
        _syncing_sliders = False

    root.after(0, _update_btn)
    log(f"[TTS] Switched engine to {current_engine.upper()} (Vol: {current_volume}%)")


def clear_queue_action():
    """Clears all waiting messages in the queue."""
    if backend_loop and clear_queue_callback:
        backend_loop.call_soon_threadsafe(clear_queue_callback)


def on_queue_double_click(event):
    """Deletes a single clicked item from the queue."""
    selection = queue_listbox.curselection()
    if not selection:
        return
    idx = selection[0]
    if 0 <= idx < len(visible_queue_ids):
        msg_id = visible_queue_ids[idx]
        if backend_loop and delete_item_callback:
            backend_loop.call_soon_threadsafe(delete_item_callback, msg_id)


def submit_test_tts(event=None):
    """Sends text from the Test box through the TTS pipeline."""
    text = test_entry.get().strip()
    if not text:
        return
    test_entry.delete(0, tk.END)
    if backend_loop and test_tts_callback:
        backend_loop.call_soon_threadsafe(test_tts_callback, text)


# Wire up slider & button events
vol_minus_btn.configure(command=lambda: change_volume(-VOLUME_STEP))
vol_plus_btn.configure(command=lambda: change_volume(VOLUME_STEP))
vol_slider.configure(command=on_vol_slider)

speed_minus_btn.configure(command=lambda: change_speed(-SPEED_STEP))
speed_plus_btn.configure(command=lambda: change_speed(SPEED_STEP))
speed_slider.configure(command=on_speed_slider)

queue_listbox.bind("<Double-Button-1>", on_queue_double_click)
test_entry.bind("<Return>", submit_test_tts)

tk.Button(
    test_bar, text="Test TTS", command=submit_test_tts,
    bg="#2563eb", fg="#ffffff", relief=tk.FLAT, padx=12, pady=4
).pack(side=tk.RIGHT)

pause_btn = tk.Button(
    btn_bar, text="Pause (F8)", command=toggle_pause,
    bg="#3f3f46", fg="#ffffff", relief=tk.FLAT, padx=10, pady=4
)
pause_btn.pack(side=tk.LEFT, padx=(0, 6))

engine_btn = tk.Button(
    btn_bar, text=f"Engine: {current_engine.upper()}", command=toggle_engine,
    bg="#4f46e5", fg="#ffffff", relief=tk.FLAT, padx=10, pady=4
)
engine_btn.pack(side=tk.LEFT, padx=(0, 6))

tk.Button(
    btn_bar, text="Clear Queue", command=clear_queue_action,
    bg="#b45309", fg="#ffffff", relief=tk.FLAT, padx=10, pady=4
).pack(side=tk.LEFT, padx=(0, 6))

tk.Button(
    btn_bar, text="Skip (F12)", command=skip_current,
    bg="#dc2626", fg="#ffffff", relief=tk.FLAT, padx=12, pady=4
).pack(side=tk.RIGHT)


# --- TTS & TEXT PROCESSING LOGIC ---
class MentionStripper:
    """Caches compiled regex for known viewer nicknames to strip multi-word @mentions safely."""
    def __init__(self, max_size: int = 2000):
        self.nicknames: set[str] = set()
        self.max_size = max_size
        self._dirty = False
        self._pattern: re.Pattern | None = None

    def add(self, nick: str):
        nick = nick.strip()
        if nick and nick not in self.nicknames and len(self.nicknames) < self.max_size:
            self.nicknames.add(nick)
            self._dirty = True

    def clear(self):
        self.nicknames.clear()
        self._pattern = None
        self._dirty = False

    def strip(self, text: str) -> str:
        if "@" not in text or not self.nicknames:
            return text
        if self._dirty:
            ordered = sorted(self.nicknames, key=len, reverse=True)
            joined = "|".join(re.escape(n) for n in ordered)
            self._pattern = re.compile(
                rf"@(?:{joined})(?=$|\s|[.,!?;:])",
                re.IGNORECASE,
            )
            self._dirty = False
        return self._pattern.sub("", text) if self._pattern else text


def _num_under_1000_to_vi(n: int, full_hundreds: bool = False) -> str:
    """Converts integers 0..999 into natural Vietnamese words."""
    if n < 10:
        if full_hundreds:
            return f"không trăm lẻ {VI_DIGITS[n]}"
        return VI_DIGITS[n]
    if n < 20:
        u = n % 10
        if u == 0:
            res = "mười"
        elif u == 5:
            res = "mười lăm"
        else:
            res = f"mười {VI_DIGITS[u]}"
        return f"không trăm {res}" if full_hundreds else res
    if n < 100:
        t, u = divmod(n, 10)
        if u == 0:
            res = f"{VI_DIGITS[t]} mươi"
        elif u == 1:
            res = f"{VI_DIGITS[t]} mươi mốt"
        elif u == 5:
            res = f"{VI_DIGITS[t]} mươi lăm"
        else:
            res = f"{VI_DIGITS[t]} mươi {VI_DIGITS[u]}"
        return f"không trăm {res}" if full_hundreds else res

    h, rem = divmod(n, 100)
    if rem == 0:
        return f"{VI_DIGITS[h]} trăm"
    if rem < 10:
        return f"{VI_DIGITS[h]} trăm lẻ {VI_DIGITS[rem]}"
    return f"{VI_DIGITS[h]} trăm {_num_under_1000_to_vi(rem)}"


def _num_to_vi(n: int) -> str:
    """Converts non-negative integers up to billions into Vietnamese words."""
    if n == 0:
        return "không"

    groups = []
    while n > 0:
        groups.append(n % 1000)
        n //= 1000

    parts = []
    top_idx = len(groups) - 1
    for i in range(top_idx, -1, -1):
        g = groups[i]
        if g == 0:
            continue
        text = _num_under_1000_to_vi(g, full_hundreds=(i < top_idx))
        unit = VI_UNITS[i] if i < len(VI_UNITS) else ""
        parts.append(f"{text} {unit}".strip())

    return " ".join(parts)


def expand_numbers(text: str) -> str:
    """
    Normalizes thousand separators (1.000 / 50,000), common suffixes (50k, 2h),
    and converts standalone numbers to Vietnamese words:
    - 1-3 digits or round numbers (ending in '00'): normal reading
    - Other 4+ digits or leading zero: digit by digit left-to-right
    - > MAX_NUMBER_DIGITS: dropped to prevent spam
    """
    text = re.sub(
        r"\b\d{1,3}(?:[.,]\d{3})+\b",
        lambda m: m.group(0).replace(".", "").replace(",", ""),
        text,
    )
    text = re.sub(r"\b(\d+)k\b", r"\1 nghìn", text, flags=re.IGNORECASE)
    text = re.sub(r"\b(\d+)h\b", r"\1 giờ", text, flags=re.IGNORECASE)

    def replace_num(match):
        num_str = match.group(0)
        if len(num_str) > MAX_NUMBER_DIGITS:
            return ""
        if len(num_str) > 1 and num_str.startswith("0"):
            return " ".join(VI_DIGITS[int(ch)] for ch in num_str)
        if len(num_str) <= 3 or num_str.endswith("00"):
            return _num_to_vi(int(num_str))
        return " ".join(VI_DIGITS[int(ch)] for ch in num_str)

    return re.sub(r"\b\d+\b", replace_num, text)


def expand_shorthand(text: str) -> str:
    """Expands Vietnamese shorthand using whole-word matching."""
    def replace_match(match):
        word = match.group(0)
        return SHORTHAND_MAP.get(word.lower(), word)

    return re.sub(r"\b\w+\b", replace_match, text)


def process_comment_text(raw_comment: str, mention_stripper: MentionStripper) -> str:
    """Full text cleaning and Vietnamese normalization pipeline."""
    cleaned = mention_stripper.strip(raw_comment)
    cleaned = re.sub(r"#(\d+)", r"số \1", cleaned)

    words = [
        w for w in cleaned.split()
        if not w.startswith(("@", "#")) and any(c.isalnum() for c in w)
    ]
    comment = " ".join(words)
    if not comment:
        return ""

    comment = expand_numbers(comment)
    comment = expand_shorthand(comment)
    return " ".join(comment.split())


def _apply_ffmpeg_atempo(mp3_bytes: bytes, speed_percent: int) -> bytes:
    """Changes MP3 playback speed without altering pitch using ffmpeg atempo in RAM."""
    global ffmpeg_warned
    tempo = max(0.5, min(2.0, 1.0 + speed_percent / 100.0))
    creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-hide_banner", "-loglevel", "error",
                "-i", "pipe:0",
                "-filter:a", f"atempo={tempo:.2f}",
                "-f", "mp3", "pipe:1",
            ],
            input=mp3_bytes,
            capture_output=True,
            timeout=TTS_TIMEOUT,
            creationflags=creationflags,
        )
        if proc.returncode == 0 and proc.stdout:
            return proc.stdout
    except FileNotFoundError:
        if not ffmpeg_warned:
            ffmpeg_warned = True
            log("[TTS] Chưa cài ffmpeg -> gTTS đọc tốc độ gốc (đổi sang EDGE hoặc cài ffmpeg để chỉnh tốc độ).")
    except Exception as e:
        log(f"[TTS Speed Error] {e}")
    return mp3_bytes


def _generate_gtts_bytes(text: str, speed_percent: int) -> io.BytesIO:
    """Generates Chị Google MP3 audio directly into RAM with optional pitch-safe speed."""
    buf = io.BytesIO()
    gTTS(text=text, lang="vi", timeout=TTS_TIMEOUT).write_to_fp(buf)
    raw_bytes = buf.getvalue()
    if speed_percent != 0:
        raw_bytes = _apply_ffmpeg_atempo(raw_bytes, speed_percent)
    out = io.BytesIO(raw_bytes)
    out.seek(0)
    return out


async def _generate_edge_bytes(text: str, speed_percent: int) -> io.BytesIO:
    """Streams Edge TTS MP3 audio directly into RAM with native pitch-safe rate."""
    buf = io.BytesIO()
    edge_volume = f"{current_volume - 100:+d}%"
    edge_rate = f"{speed_percent:+d}%"
    communicate = edge_tts.Communicate(
        text, EDGE_VOICE, rate=edge_rate, volume=edge_volume
    )
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            buf.write(chunk["data"])
    buf.seek(0)
    return buf


async def generate_audio_with_retry(text: str, engine: str, speed_percent: int) -> io.BytesIO:
    """Generates audio with a hard timeout and automatic retry to prevent hangs."""
    last_error = None
    for attempt in range(1, TTS_RETRIES + 1):
        try:
            if engine == "gtts":
                coro = asyncio.to_thread(_generate_gtts_bytes, text, speed_percent)
            else:
                coro = _generate_edge_bytes(text, speed_percent)

            audio_buf = await asyncio.wait_for(coro, timeout=TTS_TIMEOUT + 2)
            if audio_buf.getbuffer().nbytes == 0:
                raise ValueError("Empty audio received")
            return audio_buf
        except Exception as e:
            last_error = e
            if attempt < TTS_RETRIES:
                log(f"[TTS Retry {attempt}/{TTS_RETRIES - 1}] {text[:30]}... ({e})")
                await asyncio.sleep(0.3)

    raise last_error


async def run_tts_backend():
    """Runs TTS workers and auto-detects whenever the TikTok stream goes live."""
    global backend_loop, clear_queue_callback, delete_item_callback, test_tts_callback
    backend_loop = asyncio.get_running_loop()

    text_queue = asyncio.Queue()
    audio_queue = asyncio.Queue(maxsize=3)
    mention_stripper = MentionStripper(max_size=2000)

    queue_entries: list[tuple[int, str]] = []
    cancelled_ids: set[int] = set()
    recent_comments: dict[str, float] = {}
    now_playing_text = ""
    msg_counter = 0
    queue_epoch = 0

    def refresh_ui():
        update_queue_ui(now_playing_text, list(queue_entries))

    def remove_entry(msg_id: int):
        for i, (eid, _) in enumerate(queue_entries):
            if eid == msg_id:
                queue_entries.pop(i)
                break
        refresh_ui()

    def clear_all_queues(silent: bool = False):
        nonlocal queue_epoch
        queue_epoch += 1
        cancelled_ids.clear()

        while not text_queue.empty():
            try:
                text_queue.get_nowait()
                text_queue.task_done()
            except asyncio.QueueEmpty:
                break
        while not audio_queue.empty():
            try:
                _, _, _, _, buf = audio_queue.get_nowait()
                buf.close()
                audio_queue.task_done()
            except asyncio.QueueEmpty:
                break
        queue_entries.clear()
        refresh_ui()
        if not silent:
            log("[TTS] Cleared queue.")

    def delete_single_item(msg_id: int):
        cancelled_ids.add(msg_id)
        for i, (eid, label) in enumerate(queue_entries):
            if eid == msg_id:
                queue_entries.pop(i)
                log(f"[Queue] Removed: {label}")
                break
        refresh_ui()

    def enqueue_message(user: str, comment: str, bypass_pause: bool = False):
        nonlocal msg_counter
        if is_paused and not bypass_pause:
            return

        display_text = f"{user}: {comment}"
        if len(queue_entries) >= MAX_QUEUE_SIZE:
            log(f"[Queue Full] Đầy {MAX_QUEUE_SIZE} tin -> Xóa hàng đợi cũ, nhận tin mới!")
            clear_all_queues(silent=True)

        msg_counter += 1
        queue_entries.append((msg_counter, display_text))
        refresh_ui()
        log(display_text)
        text_queue.put_nowait((msg_counter, display_text, comment, queue_epoch))

    def handle_test_tts(raw_text: str):
        comment = process_comment_text(raw_text, mention_stripper)
        if not comment:
            log("[Test] Tin nhắn trống sau khi lọc.")
            return
        enqueue_message("TEST", comment, bypass_pause=True)

    clear_queue_callback = clear_all_queues
    delete_item_callback = delete_single_item
    test_tts_callback = handle_test_tts

    async def generator_worker():
        while True:
            msg_id, display_text, text, item_epoch = await text_queue.get()
            try:
                if item_epoch != queue_epoch or msg_id in cancelled_ids:
                    cancelled_ids.discard(msg_id)
                    continue

                engine_used = current_engine
                speed_used = current_speed
                audio_buf = await generate_audio_with_retry(text, engine_used, speed_used)

                if item_epoch != queue_epoch or msg_id in cancelled_ids:
                    audio_buf.close()
                    cancelled_ids.discard(msg_id)
                    continue

                await audio_queue.put((msg_id, display_text, item_epoch, engine_used, audio_buf))
            except Exception as e:
                if item_epoch == queue_epoch and msg_id not in cancelled_ids:
                    log(f"[TTS Drop] Failed after {TTS_RETRIES} tries: {display_text} ({e})")
                    remove_entry(msg_id)
            finally:
                text_queue.task_done()

    async def player_worker():
        nonlocal now_playing_text
        while True:
            msg_id, display_text, item_epoch, engine_used, audio_buf = await audio_queue.get()
            try:
                if item_epoch != queue_epoch or msg_id in cancelled_ids:
                    audio_buf.close()
                    cancelled_ids.discard(msg_id)
                    continue

                now_playing_text = display_text
                remove_entry(msg_id)

                pygame.mixer.music.load(audio_buf, "mp3")
                if engine_used == "gtts":
                    pygame.mixer.music.set_volume(min(1.0, current_volume / 100.0))
                else:
                    pygame.mixer.music.set_volume(1.0)

                pygame.mixer.music.play()
                while pygame.mixer.music.get_busy():
                    await asyncio.sleep(0.05)

                pygame.mixer.music.unload()
                audio_buf.close()
            except Exception as e:
                log(f"[TTS Play Error] {display_text} ({e})")
            finally:
                now_playing_text = ""
                refresh_ui()
                audio_queue.task_done()

    asyncio.create_task(generator_worker())
    asyncio.create_task(player_worker())

    waiting_logged = False

    while True:
        client = TikTokLiveClient(unique_id=TIKTOK_USERNAME)

        @client.on(ConnectEvent)
        async def on_connect(event: ConnectEvent):
            set_status(f"Connected: @{event.unique_id}", "#4ade80")
            log(f"Connected to @{event.unique_id}'s Live! Listening for chat...")

        @client.on(DisconnectEvent)
        async def on_disconnect(event: DisconnectEvent):
            mention_stripper.clear()
            recent_comments.clear()
            set_status(f"Disconnected. Waiting for @{TIKTOK_USERNAME}...", "#facc15")
            log("[Live] Stream ended or disconnected. Waiting for next live...")

        @client.on(JoinEvent)
        async def on_join(event: JoinEvent):
            mention_stripper.add(event.user.nickname or "")

        @client.on(CommentEvent)
        async def on_comment(event: CommentEvent):
            try:
                user = (event.user.nickname or "").strip()
                mention_stripper.add(user)

                if is_paused:
                    return

                username_id = (event.user.unique_id or "").lower()
                if username_id in USER_BLACKLIST:
                    return

                raw_comment = event.comment.strip()
                if not raw_comment or len(raw_comment) > MAX_CHARS or "http" in raw_comment.lower():
                    return

                if BAD_WORD_PATTERN.search(raw_comment):
                    log(f"[Blocked] {user}: {raw_comment}")
                    return

                comment = process_comment_text(raw_comment, mention_stripper)
                if not comment:
                    return

                # Anti-spam: skip identical normalized comments within DUPLICATE_WINDOW_SEC
                now = time.monotonic()
                norm_key = comment.lower()
                last_seen = recent_comments.get(norm_key)
                if last_seen is not None and (now - last_seen) < DUPLICATE_WINDOW_SEC:
                    return
                recent_comments[norm_key] = now
                if len(recent_comments) > 200:
                    cutoff = now - DUPLICATE_WINDOW_SEC
                    for k in [k for k, ts in recent_comments.items() if ts < cutoff]:
                        del recent_comments[k]

                enqueue_message(user, comment)
            except Exception:
                log(f"[Comment Error]\n{traceback.format_exc()}")

        try:
            is_live = await client.is_live()
            if not is_live:
                set_status(f"Waiting for @{TIKTOK_USERNAME} to go live...", "#facc15")
                if not waiting_logged:
                    log(f"@{TIKTOK_USERNAME} is offline. Auto-checking every {CHECK_INTERVAL}s...")
                    waiting_logged = True
                await asyncio.sleep(CHECK_INTERVAL)
                continue

            waiting_logged = False
            set_status(f"Live detected! Connecting to @{TIKTOK_USERNAME}...", "#38bdf8")
            log(f"Live detected! Connecting to @{TIKTOK_USERNAME}...")

            task = await client.connect()
            if isinstance(task, asyncio.Task):
                await task
            else:
                while client.connected:
                    await asyncio.sleep(1)

        except Exception as e:
            set_status(f"Retrying in {CHECK_INTERVAL}s...", "#f87171")
            log(f"[Connection Error] {e}")

        await asyncio.sleep(CHECK_INTERVAL)


def start_backend_thread():
    asyncio.run(run_tts_backend())


def on_close():
    try:
        keyboard.unhook_all()
        pygame.mixer.music.stop()
    except Exception:
        pass
    root.destroy()


if __name__ == "__main__":
    keyboard.add_hotkey(PAUSE_HOTKEY, toggle_pause)
    keyboard.add_hotkey(VOL_DOWN_HOTKEY, lambda: change_volume(-VOLUME_STEP))
    keyboard.add_hotkey(VOL_UP_HOTKEY, lambda: change_volume(VOLUME_STEP))
    keyboard.add_hotkey(SKIP_HOTKEY, skip_current)

    root.protocol("WM_DELETE_WINDOW", on_close)
    threading.Thread(target=start_backend_thread, daemon=True).start()
    root.mainloop()
