# Hand Scroll

App macOS: cuộn trang và bật/tắt mic Claude Desktop bằng tay. Xử lý hoàn toàn trên máy, hình camera không rời khỏi máy.

| Cử chỉ | Việc xảy ra |
|---|---|
| Chữ L: ngón cái đưa ngang, trỏ chỉ lên / xuống, 3 ngón còn lại gập | Cuộn chỗ con trỏ đang đứng |
| Giơ 2 ngón (số 2) | Bật / tắt mic |
| Búng tay | Bật / tắt mic (xem [Snap Mic](../README.md)) |
| Nói "submit" ở cuối câu | Gửi |

## Cài đặt

Cần: macOS, app Claude Desktop, Command Line Tools (`xcode-select --install`) và Python 3.
Mới thử trên MacBook M2, macOS 27, Python 3.13.

```bash
git clone https://github.com/nguyenkhang-gif/snap-mic.git
cd snap-mic/handscroll
./run.sh start
```

Lần đầu script tạo `.venv`, cài thư viện và build `Hand Scroll.app`. Sau đó cấp quyền cho **Hand Scroll**:

1. **Camera** và **Microphone**: bấm Allow khi macOS hỏi.
2. **Accessibility**: System Settings → Privacy & Security → Accessibility, bật Hand Scroll.
3. `./run.sh stop && ./run.sh start`

App được ký tạm (ad-hoc), nên **build lại** hoặc chuyển thư mục thì phải cấp lại quyền:
`tccutil reset Accessibility local.khang.handscroll` rồi bật lại.

## Dùng

- Cửa sổ cài đặt + preview: menu bar hoặc Dock (cũng mở được ở http://127.0.0.1:8801). Lưu ở `config.json`.
- Thoát app (⌘Q) là tắt cả camera lẫn búng tay. Đóng cửa sổ thì app vẫn chạy.
- Lệnh: `./run.sh start | stop | build | log | selftest | mediapipe`

## Bộ nhận diện

Mặc định là Vision của macOS. MediaPipe là tuỳ chọn (`./run.sh mediapipe`).
Thử ngày 30/12/2026: phân biệt "kẹp thật" với "hai ngón che nhau" được 68% (Vision) và 62% (MediaPipe),
MediaPipe tốn CPU gấp khoảng 4,6 lần. Script đo: `compare.py`.
