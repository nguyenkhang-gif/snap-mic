# Hand Scroll

[English](README.md)

App macOS: cuộn trang, gửi phím tắt và bật/tắt mic Claude Desktop bằng cử chỉ tay. Xử lý hoàn toàn trên máy.

## Cử chỉ

| Cử chỉ | Việc xảy ra |
|---|---|
| Chữ L: ngón cái đưa ngang, trỏ chỉ lên / xuống, 3 ngón còn lại gập | Cuộn chỗ con trỏ đang đứng (tay dùng để cuộn) |
| ✌️ Hai ngón | Hành động bạn gán (mặc định tay phải: bật / tắt mic) |
| Ba ngón · 🖐 Xoè bàn tay · 🤘 Trỏ + út · 👍 Like | Hành động bạn gán |
| Búng tay | Bật / tắt mic (xem [Snap Mic](../README.vi.md)) |
| Nói "submit" ở cuối câu | Gửi |

Mỗi tay gán riêng, tổng cộng 10 ô. Giữ cử chỉ 0,3 giây thì chạy một lần; hạ 0,5 giây mới chạy lại được.
Hành động: bật/tắt mic, Enter, Escape, Space, Copy, Paste, Undo, Mission Control, sang desktop trái/phải.
Trừ bật/tắt mic, phím được gửi vào app đang ở trên cùng.

## Cài đặt

Cần macOS, Command Line Tools (`xcode-select --install`), Python 3, và Claude Desktop nếu dùng mic.
Mới thử trên MacBook M2, macOS 27, Python 3.13. Giao diện app bằng tiếng Anh.

```bash
git clone https://github.com/nguyenkhang-gif/snap-mic.git
cd snap-mic/handscroll
./run.sh start
```

Cấp cho **Hand Scroll**: Camera, Microphone (bấm Allow), Accessibility (System Settings → Privacy & Security),
rồi `./run.sh stop && ./run.sh start`. Build lại hoặc chuyển thư mục thì phải cấp lại:
`tccutil reset Accessibility local.khang.handscroll`.

Lệnh: `./run.sh start | stop | build | log | selftest | mediapipe`. MediaPipe là tuỳ chọn, mặc định dùng Vision.
