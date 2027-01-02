# TikTok Live TTS Bot (Vietnamese)

Bot đọc bình luận **TikTok Live** tự động bằng giọng **Chị Google (`gTTS`)** hoặc **Microsoft Edge TTS (`HoaiMyNeural`)**, thiết kế riêng cho streamer Việt Nam trên **Windows** với độ trễ thấp, giao diện quản lý riêng và bộ lọc tiếng Việt thông minh.

> **Phạm vi hỗ trợ:** Chỉ dành riêng cho **TikTok Live** trên **Windows (Windows 10 / 11)**. Không hỗ trợ macOS, Linux hay các nền tảng livestream khác.

---

## Tính năng nổi bật

- **Độ trễ thấp & không tạo file rác:** Kiến trúc 2 luồng (`generator` + `player`) bất đồng bộ, tạo sẵn âm thanh trực tiếp trên RAM (`io.BytesIO`) trong lúc câu trước đang phát.
- **2 giọng đọc, đổi trực tiếp trên GUI:** Chuyển nhanh giữa `gTTS` (Chị Google) và `Edge TTS` (`vi-VN-HoaiMyNeural`) mà không cần tắt app.
- **Tự động phát hiện khi lên Live:** Mở sẵn trước khi stream, bot tự kiểm tra định kỳ và tự kết nối lại nếu rớt mạng hoặc mở phiên live mới.
- **Giao diện GUI (`tkinter`) dễ bắt âm thanh:**
  - Hiển thị câu **Đang đọc**, **Hàng đợi** (tối đa 20 tin) và **Log** (giới hạn 300 dòng chống lag khi live lâu).
  - **Double-click** vào bất kỳ dòng nào trong Hàng đợi để xóa riêng tin đó.
  - Tự động xả hàng đợi cũ khi chạm mốc 20 tin (vẫn đọc hết câu hiện tại) để luôn bắt kịp chat mới nhất.
  - **Thanh trượt Âm lượng & Tốc độ trực tiếp trên GUI:**
    - **Âm lượng:** Kéo slider hoặc bấm `-` / `+` (`0–100%` cho `gTTS`, `0–200%` cho `Edge TTS`, tự cập nhật giới hạn khi đổi giọng).
    - **Tốc độ đọc (không méo giọng):** Kéo slider hoặc bấm `-` / `+` từ `-50%` đến `+100%` (mỗi nấc `5%`). `Edge TTS` hỗ trợ trực tiếp; `gTTS` dùng `ffmpeg` (`atempo`) nếu máy đã cài sẵn.
  - Có sẵn ô **Test TTS** để kiểm tra giọng, âm lượng và tốc độ trước khi lên live.
- **Chuẩn hóa tiếng Việt thông minh:**
  - Mở rộng từ viết tắt & teencode chat/game (`ko`, `đc`, `nma`, `jg`, `ulti`, `tlt`...).
  - Tự nhận diện `#3` → `số ba`, `50k` → `năm mươi nghìn`, `2h` → `hai giờ`, số có dấu ngăn cách (`50.000`, `1,000`).
  - Đọc số 1–3 chữ số và số tròn (`1000`, `50000`...) bình thường; số 4+ chữ số lẻ (`2026`, `1234`...) đọc từng chữ số từ trái sang phải.
- **Lọc chat & chống spam:**
  - Tự động ghi nhớ nickname người xem (qua `JoinEvent` & `CommentEvent`) để loại bỏ chính xác các `@mention` nhiều từ có dấu cách.
  - Chặn link, từ khóa nhạy cảm (`BAD_WORDS`), tài khoản bị chặn (`USER_BLACKLIST`), số spam quá dài và bình luận trùng lặp trong 12 giây.
- **Phím tắt toàn cục (Global Hotkeys):** Điều chỉnh âm lượng, tạm dừng hoặc bỏ qua câu đang đọc ngay cả khi đang ở trong game.

---

## Yêu cầu hệ thống

- **Hệ điều hành:** Windows 10 / 11 *(chỉ hỗ trợ Windows)*
- **Python:** 3.10 trở lên *(nhớ tích chọn **Add Python to PATH** khi cài)*
- **Phần mềm livestream:** TikTok LIVE Studio trên Windows
- **FFmpeg *(tùy chọn)*:** Chỉ cần cài (và thêm vào `PATH`) nếu muốn chỉnh **tốc độ đọc** cho giọng **Chị Google (`gTTS`)**. Giọng **Edge TTS** chỉnh tốc độ trực tiếp không cần `ffmpeg`.

---

## Cài đặt

1. Tải file `.zip` ở mục [Releases](https://github.com/Katbruh/tiktok-live-tts-vi-free/releases) và giải nén, hoặc clone repository về máy:

```cmd
git clone https://github.com/Katbruh/tiktok-live-tts-vi-free.git
cd tiktok-live-tts-vi-free
```

2. Mở Command Prompt (CMD) trong thư mục vừa giải nén và cài các thư viện cần thiết:

```cmd
pip install TikTokLive gTTS edge-tts pygame keyboard
```

---

## Cấu hình nhanh

Mở file `tiktok_tts.py` và chỉnh phần `# --- CONFIGURATION ---` ở đầu file:

```python
TIKTOK_USERNAME = "kitkatgold7"    # Thay bằng @handle TikTok của bạn (không có @)
CHECK_INTERVAL = 5                 # Thời gian kiểm tra live (giây)
TTS_ENGINE = "gtts"                # "gtts" (Chị Google) hoặc "edge" (HoaiMy)
VOLUME_PERCENT = 100               # Âm lượng mặc định (gtts: 0-100%, edge: 0-200%)
SPEED_PERCENT = 0                  # Tốc độ đọc mặc định (-50% đến +100%, giữ nguyên cao độ)
MAX_QUEUE_SIZE = 20                # Giới hạn hàng đợi trước khi tự xả
```

Bạn cũng có thể tùy chỉnh thêm ngay trong file:
- `SHORTHAND_MAP`: Thêm/sửa từ viết tắt tiếng Việt.
- `BAD_WORDS`: Danh sách từ cấm (chặn toàn bộ bình luận nếu khớp).
- `USER_BLACKLIST`: Danh sách `@username` bị tắt tiếng (viết thường, không có `@`).

---

## Cách chạy

- **Cách dễ nhất (khuyên dùng):** Bấm đúp (double-click) vào file **`run_tts.bat`** có sẵn trong thư mục để mở bot ngay.
  - Nếu chơi game ở chế độ Administrator mà phím tắt không ăn, hãy **chuột phải** vào `run_tts.bat` → chọn **Run as administrator**.
- **Hoặc chạy bằng dòng lệnh:** Mở Command Prompt (CMD) trong thư mục này và chạy:

```cmd
python tiktok_tts.py
```

---

## Đưa âm thanh vào TikTok LIVE Studio

### Cách 1: Window Capture (Nhanh nhất)
1. Mở bot để hiện cửa sổ **`TikTok Live TTS - <username>`**.
2. Trong **TikTok LIVE Studio**, chọn **Add Source** → **Window Capture**.
3. Chọn đúng cửa sổ **`TikTok Live TTS`** và bật **Capture Audio**.
4. Kéo layer xuống dưới cùng nếu không muốn hiện khung giao diện lên màn hình live.
> **Lưu ý:** Không thu nhỏ (minimize) cửa sổ xuống thanh taskbar để tránh Windows tạm dừng bắt âm thanh.

### Cách 2: VB-Audio Virtual Cable (Khóa 100% âm lượng trên Live)
1. Cài đặt **VB-Audio Virtual Cable** cho Windows và khởi động lại máy.
2. Đổi cấu hình trong `tiktok_tts.py`:
   ```python
   AUDIO_DEVICE = "CABLE Input (VB-Audio Virtual Cable)"
   ```
3. Trong **TikTok LIVE Studio**, thêm nguồn **Audio Input** là **`CABLE Output (VB-Audio Virtual Cable)`**.

---

## Phím tắt (Hotkeys)

| Phím | Chức năng |
| :--- | :--- |
| `F8` | Tạm dừng / Tiếp tục đọc TTS (Pause / Resume) |
| `F9` | Giảm âm lượng (-10%) |
| `F10` | Tăng âm lượng (+10%) |
| `F12` | Bỏ qua câu đang đọc ngay lập tức (Skip) |

> **Mẹo:** Nếu đang chơi game chạy bằng quyền Administrator mà phím tắt không ăn, hãy chạy file `.bat` / terminal bằng quyền **Run as Administrator**.

---

## Giấy phép

Dự án phục vụ mục đích học tập và sử dụng cá nhân cho livestream.
