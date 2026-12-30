# Snap Mic

[English](README.md)

> Muốn cuộn và bật mic bằng cử chỉ tay qua camera (kèm giao diện cài đặt): xem [Hand Scroll](handscroll/README.vi.md).

Điều khiển mic của Claude Desktop (tab Code) bằng tiếng tay. Chỉ chạy trên macOS, xử lý hoàn toàn trên máy.

| Động tác | Việc xảy ra |
|---|---|
| Búng 1 cái | Bật / tắt mic (Cmd+D) |
| Đọc "submit" ở cuối câu (được thêm okay / ok / nha / nhé / đi / ạ), rồi ngừng khoảng 1 giây | Tắt mic nếu đang thu, rồi Enter |
| Vỗ tay (chưa nhận chắc) | Như trên |
| Cử chỉ tay trước camera (app `handscroll/`, mặc định giơ 2 ngón) | Bật / tắt mic |

## Cài đặt

Cần: macOS 14.2 trở lên (mới thử trên macOS 27 máy Apple Silicon), app Claude Desktop, và công cụ dòng lệnh của Apple.

```bash
xcode-select --install   # bỏ qua nếu đã có Xcode
```

Tải thư mục này về, rồi trong thư mục đó:

```bash
sh snapmic.sh start
```

Lần đầu macOS hỏi quyền **Microphone** và **Accessibility** cho app terminal bạn đang dùng. Bật cả hai trong
System Settings → Privacy & Security, rồi chạy lại lệnh trên. Phím đọc chính tả của Claude phải để mặc định (Cmd+D).

Tool này tự bấm phím vào app Claude, nên hãy đọc qua `snapmic.swift` trước khi chạy.

## Lệnh

```bash
./snapmic.sh start     # biên dịch nếu cần, rồi chạy ngầm (không icon Dock)
./snapmic.sh stop
./snapmic.sh dry-run   # chỉ in ra những gì nghe được
./snapmic.sh status    # quyền, trạng thái mic của Claude, con trỏ
```

Log chạy ngầm: `snapmic.log` (không chứa nội dung ô nhập). Chấm cam báo mic trên menu bar là của macOS, không tắt được.

Cần cấp cho app terminal: quyền **Microphone** và **Accessibility** (System Settings → Privacy & Security).

Búng 1 cái khi đang ở app khác: đưa Claude lên trước rồi bật mic (đổi app đích ở `focusBundle`).

Mic mở khi bạn có đụng phím/chuột trong 3 phút gần đây, kể cả lúc Claude khuất. Sau khi rời máy,
chạm chuột trước rồi mới búng.

Chốt an toàn: chỉ bấm phím khi Claude ở trên cùng (từ app khác thì chỉ gọi Claude lên); Enter chỉ được bấm nếu Claude vừa ghi âm trong 30 giây
và con trỏ đang ở ô nhập.

Không nhạy hoặc nhạy quá: chỉnh `minPeak`, `minConfidence`, `cooldown`, `submitPause` ở đầu `snapmic.swift`.
Đổi mic (AirPods…) thì tool tự khởi động lại.
