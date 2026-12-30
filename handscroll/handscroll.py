"""Hand Scroll: scroll and trigger shortcuts with hand gestures in front of the Mac camera.

Settings + preview: the app window or http://127.0.0.1:8801 (saved to config.json)  ·  --selftest  ·  --dry-run (sends nothing)
"""
import importlib.util
import json
import math
import os
import signal
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import AVFoundation as AV
import CoreMedia
import libdispatch
import objc
import Quartz
import Vision
from AppKit import (NSApplication, NSImage, NSMenu, NSMenuItem, NSStatusBar, NSTimer, NSWindow,
                    NSVariableStatusItemLength, NSWorkspace)
from Foundation import NSURL, NSBundle, NSObject, NSURLRequest
from PyObjCTools import AppHelper
from WebKit import WKWebView

PORT = 8801
URL = f"http://127.0.0.1:{PORT}"
HERE = os.path.dirname(os.path.abspath(__file__))
DRY_RUN = "--dry-run" in sys.argv
SNAP_DIR = os.path.dirname(HERE)  # snap-mic/: phần búng tay (Swift) chạy làm tiến trình con

PINCH_ON, PINCH_OFF = 0.10, 0.70  # khoảng cách 2 đầu ngón / cỡ bàn tay; lệch nhau để không chập chờn
# Bản 4 ngón (đã thử, bỏ): EXTENDED = 1.25
GAIN = 2500          # pixel cuộn khi tay đi hết chiều cao khung hình
SMOOTH = 0.6         # 0..1, càng nhỏ càng mượt nhưng càng trễ
DEADZONE = 0.002     # rung tay nhỏ hơn mức này (theo chiều cao khung) thì bỏ qua
FPS_HAND, FPS_IDLE = 30, 5
FULL_POWER = True    # luôn 30 khung/giây, hình lớn hơn, preview vẽ 30 lần/giây (để soi chất lượng; tắt cho nhẹ)
FULL_SIZE = (960, 720)
GLIDE = 0.25         # mỗi 1/60 giây trả ra phần này của quãng còn lại: nhỏ hơn thì mượt hơn, trễ hơn
IDLE_LIMIT = 180     # không đụng phím/chuột và không cuộn ngần này giây thì tắt camera
FRICTION = 0.95      # quán tính: mỗi 1/60 giây giữ lại phần này của tốc độ; gần 1 hơn thì trôi xa hơn
FLING_MIN, FLING_MAX = 600, 6000  # px/giây: kéo chậm hơn MIN thì thả là dừng; MAX chặn cú vẩy quá tay
FLING_WINDOW = 0.15  # tính tốc độ từ ngần này giây cuối trước khi thả
MODE = "point"       # "point": chỉ ngón trỏ lên/xuống; "pinch": kẹp 2 ngón rồi kéo (bản trước)
POINT_SPEED = 1100   # px/giây khi đang chỉ
EASE = 0.12          # tốc độ tiến dần tới đích mỗi 1/60 giây: nhỏ hơn thì khởi động êm hơn
POINT_FRAMES = 3     # phải thấy cùng một hướng ngần này khung liên tiếp mới bắt đầu
POINT_HOLD = 0.2     # mất dấu ngón tay ngắn hơn ngần này giây thì vẫn cuộn tiếp
W, H = 640, 480      # cỡ khung xin từ camera; cỡ thật đọc lại từ từng khung
ENGINE = "vision"    # "vision" (nhẹ) hoặc "mediapipe" (có 3D, tốn CPU ~4 lần)
MODEL = os.path.join(HERE, "models", "hand_landmarker.task")
CONFIG = os.path.join(HERE, "config.json")
# chỉnh được trong UI: tên -> danh sách lựa chọn, (nhỏ nhất, lớn nhất), hoặc bool
SETTINGS = {"target": ["cursor", "focused"], "hand": ["right", "left", "both"], "engine": ["vision", "mediapipe"], "mode": ["point", "pinch"], "point_speed": (200, 4000),
            "gain": (500, 8000), "pinch_on": (0.05, 0.8), "pinch_off": (0.2, 1.5), "friction": (0.8, 0.99),
            "scroll_on": bool, "snap_on": bool, "full_power": bool}
# cử chỉ: (trỏ, giữa, áp út, út) cái nào duỗi
SHAPES = {"peace": (1, 1, 0, 0), "three": (1, 1, 1, 0), "rock": (1, 0, 0, 1), "palm": (1, 1, 1, 1), "thumbs_up": (0, 0, 0, 0)}
# phím gửi đi cho từng hành động: (mã phím, phím bổ trợ)
ARROW = Quartz.kCGEventFlagMaskControl | Quartz.kCGEventFlagMaskSecondaryFn | Quartz.kCGEventFlagMaskNumericPad
CMD = Quartz.kCGEventFlagMaskCommand
KEYS = {"enter": (36, 0), "escape": (53, 0), "space": (49, 0), "copy": (8, CMD), "paste": (9, CMD), "undo": (6, CMD),
        "mission_control": (126, ARROW), "desktop_left": (123, ARROW), "desktop_right": (124, ARROW)}
SLOTS = [(side, shape_name) for side in ("left", "right") for shape_name in SHAPES]
for side, shape_name in SLOTS:  # cài đặt left_peace … right_thumbs_up
    SETTINGS[f"{side}_{shape_name}"] = ["none", "mic", *KEYS]
    globals()[f"{side}_{shape_name}".upper()] = "none"
RIGHT_PEACE = "mic"
THUMB_OUT = 0.45     # ngón cái phải đưa ngang xa gốc ngón trỏ ít nhất ngần này lần chiều dài ngón trỏ
# Bản cũ, đã bỏ: kẹp cái + trỏ để bật/tắt (gần như không ăn), rồi chụm-mở 5 ngón (TAP_ON = 0.35)
HOLD_ON, HOLD_OFF = 0.3, 0.5  # giây: giơ ngần này mới tính; phải hạ ngần này mới tính lần kế
HAND = "right"       # tay được điều khiển: "right", "left" hoặc "both" (tay nào cũng được)
TARGET = "cursor"    # "cursor": cuộn chỗ con trỏ đang đứng; "focused": giữa cửa sổ đang focus (con trỏ bị kéo theo)
MIN_Y = 0.2          # bỏ qua tay ở 20% đáy khung: thường là tay đang đặt trên bàn phím
TYPING_GRACE = 1.0   # vừa gõ phím / chạm trackpad trong ngần này giây thì không cuộn


class Grab:
    """Logic thuần: nhận (độ chụm, y) từng khung, trả số pixel cần cuộn (âm = xuống cuối trang).
    Nắm khi chụm dưới PINCH_ON, chỉ thả khi mở quá PINCH_OFF."""

    def __init__(self):
        self.on, self.y, self.anchor = False, None, None
        self.trail, self.fling = [], 0  # fling: tốc độ (px/giây) tại đúng khung vừa thả

    def update(self, ratio, y, now=0.0):
        self.fling = 0
        # Bản 4 ngón: if fingers is None or fingers < (3 if self.on else 4):
        if ratio is None or ratio > (PINCH_OFF if self.on else PINCH_ON):
            if self.on and len(self.trail) > 1:
                (t0, y0), (t1, y1) = self.trail[0], self.trail[-1]
                speed = -(y1 - y0) * GAIN / (t1 - t0) if t1 > t0 else 0
                if abs(speed) >= FLING_MIN:
                    self.fling = max(-FLING_MAX, min(FLING_MAX, speed))
            self.on, self.y, self.anchor, self.trail = False, None, None, []
            return 0
        self.trail = [p for p in self.trail if now - p[0] <= FLING_WINDOW] + [(now, y)]
        if not self.on:
            self.on, self.y, self.anchor = True, y, y
            return 0
        self.y += SMOOTH * (y - self.y)
        move = self.y - self.anchor
        if abs(move) < DEADZONE:
            return 0
        pixels = round(move * GAIN)
        self.anchor += pixels / GAIN
        return -pixels  # y của Vision hướng lên; nội dung đi theo tay như màn cảm ứng


def clean(changes):
    """Chỉ giữ khoá biết, đúng kiểu; số bị ép vào khoảng cho phép."""
    good = {}
    for key, value in changes.items() if isinstance(changes, dict) else ():
        rule = SETTINGS.get(key)
        if rule is bool and type(value) is bool:
            good[key] = value
        elif isinstance(rule, list) and value in rule:
            good[key] = value
        elif isinstance(rule, tuple) and type(value) in (int, float) and math.isfinite(value):
            good[key] = min(rule[1], max(rule[0], value))
    return good


def current():
    return {key: globals()[key.upper()] for key in SETTINGS}


def apply(changes):
    globals().update({key.upper(): value for key, value in clean(changes).items()})
    globals()["PINCH_OFF"] = max(PINCH_OFF, PINCH_ON)


SCROLL_ON = SNAP_ON = True


def load_config():
    try:
        with open(CONFIG) as f:
            saved = json.load(f)
        apply(saved)
        if saved.get("peace_mic") is False:  # khoá của bản cũ
            apply({"right_peace": "none"})
    except FileNotFoundError:
        pass
    except ValueError as e:
        print("config.json is broken, using defaults:", e)


def save_config():
    with open(CONFIG + ".tmp", "w") as f:
        json.dump(current(), f, indent=2)
    os.replace(CONFIG + ".tmp", CONFIG)


def pick(sides):
    """sides: "left" / "right" / None của từng tay camera thấy. Trả vị trí tay được dùng, hoặc None."""
    return next((i for i, side in enumerate(sides) if HAND == "both" or side == HAND), None)


def pointing(mcp, pip, tip, others, wrist, thumb):
    """+1 ngón trỏ chỉ lên, -1 chỉ xuống, 0 không phải cử chỉ. Toạ độ pixel, y hướng lên.
    others: (tip, pip) hoặc None cho ngón giữa, áp út, út; cả ba phải đang gập (che mất tối đa 1 ngón).
    thumb: đầu ngón cái, phải đưa ngang ra (hình chữ L) thì mới tính là muốn cuộn."""
    length = math.dist(mcp, tip)
    if length <= 1.6 * math.dist(mcp, pip):  # ngón trỏ chưa duỗi thẳng
        return 0
    known = [o for o in others if o]
    if wrist is None or len(known) < 2 or any(math.dist(wrist, t) > 1.05 * math.dist(wrist, m) for t, m in known):
        return 0  # không chắc là đã gập thì không cuộn
    if thumb is None or abs(thumb[0] - mcp[0]) < THUMB_OUT * length:
        return 0
    up = (tip[1] - mcp[1]) / length
    return 1 if up > 0.8 else -1 if up < -0.8 else 0  # lệch quá ~35° so với phương dọc thì thôi


def shape(points):
    """Tên cử chỉ của một bàn tay (toạ độ pixel, y hướng lên), hoặc None."""
    wrist, base, index_base = (points.get(n) for n in ("Wrist", "MiddleMCP", "IndexMCP"))
    if wrist is None:
        return None
    states = []
    for finger in FINGERS[1:]:
        tip, pip = points.get(finger + "Tip"), points.get(finger + "PIP")
        if not tip or not pip:
            states.append(None)
            continue
        ratio = math.dist(wrist, tip) / (math.dist(wrist, pip) or 1)
        states.append("up" if tip[1] > pip[1] and ratio > 1.25 else "down" if ratio <= 1.05 else "?")
    for name, wanted in SHAPES.items():
        if any(state != "up" for state, up in zip(states, wanted) if up):
            continue
        folded = [state for state, up in zip(states, wanted) if not up]
        if folded.count(None) > 1 or any(state not in ("down", None) for state in folded):
            continue
        if name in ("palm", "thumbs_up"):  # hai cử chỉ này xét thêm ngón cái
            tip, joint = points.get("ThumbTip"), points.get("ThumbIP")
            if not (tip and base and index_base):
                return None
            size = math.dist(wrist, base)
            if name == "palm" and math.dist(tip, index_base) <= 0.6 * size:
                return None
            if name == "thumbs_up" and not (joint and tip[1] > joint[1] and tip[1] - index_base[1] > 0.6 * size):
                return None
        return name
    return None


def press(action):
    print("gesture →", action, flush=True)
    if action == "mic":  # snapmic lo phần đưa Claude lên và bấm Cmd+D
        return Snap.mic()
    if DRY_RUN:
        return
    code, flags = KEYS[action]
    for down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, code, down)
        Quartz.CGEventSetFlags(event, flags)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


class Hold:
    """Giữ cử chỉ: trả "on" khi đã giơ đủ lâu, "off" khi đã bỏ đủ lâu, còn lại None."""

    def __init__(self):
        self.active, self.since, self.seen = False, None, 0.0

    def update(self, present, now):
        if present:
            self.seen = now
            self.since = now if self.since is None else self.since
            if not self.active and now - self.since >= HOLD_ON:
                self.active = True
                return "on"
        else:
            self.since = None
            if self.active and now - self.seen >= HOLD_OFF:
                self.active = False
                return "off"
        return None


class Point:
    """Lọc nhiễu: trả hướng đang cuộn (+1 lên đầu trang, -1 xuống cuối, 0 dừng)."""

    def __init__(self):
        self.active, self.candidate, self.count, self.seen = 0, 0, 0, 0.0

    def update(self, direction, now):
        self.count = self.count + 1 if direction and direction == self.candidate else int(bool(direction))
        self.candidate = direction
        if direction and self.count >= POINT_FRAMES:
            self.active = direction
        if self.active and direction == self.active:
            self.seen = now
        elif now - self.seen > POINT_HOLD:
            self.active = 0
        return self.active


def glide(pending):
    """Chia quãng cuộn thành nhiều bước nhỏ: trả (bước lần này, phần còn lại)."""
    step = round(pending * GLIDE) or (pending > 0) - (pending < 0)
    return step, pending - step


def selftest():
    g = Grab()
    assert g.update(0.6, 0.5) == 0 and not g.on, "chưa đủ chụm"
    assert g.update(0.05, 0.5) == 0 and g.on, "nắm"
    assert g.update(0.6, 0.6) < 0, "giữ (hysteresis), tay lên thì cuộn xuống cuối"
    assert g.update(0.05, 0.3) > 0, "tay xuống thì cuộn lên đầu"
    assert g.update(None, 0) == 0 and not g.on, "mất tay thì thả"
    g.update(0.05, 0.5)
    assert g.update(0.05, 0.5005) == 0, "rung nhỏ"
    for step_y, expected in ((0.05, -1), (-0.05, 1), (0.001, 0)):  # kéo nhanh lên, nhanh xuống, chậm
        g = Grab()
        for i in range(5):
            g.update(0.05, 0.5 + step_y * i, i / 30)
        g.update(0.9, 0.5, 5 / 30)
        assert (g.fling > 0) - (g.fling < 0) == expected, ("quán tính", step_y, g.fling)
        g.update(0.9, 0.5, 6 / 30)
        assert g.fling == 0, "chỉ đẩy một lần"
    fold, out, w = [((10, 20), (10, 30))] * 3, (60, 90), (0, 0)  # out: ngón cái đưa ngang
    up, down = ((0, 100), (0, 140), (0, 190)), ((0, 100), (0, 60), (0, 10))
    assert pointing(*up, fold, w, out) == 1, "chỉ lên"
    assert pointing(*down, [((10, 190), (10, 180))] * 3, (0, 200), out) == -1, "chỉ xuống"
    assert pointing(*up, fold, w, (10, 90)) == 0, "ngón cái gập vào"
    assert pointing(*up, fold, w, None) == 0, "không thấy ngón cái"
    assert pointing((0, 100), (40, 100), (90, 100), fold, w, out) == 0, "chỉ ngang"
    assert pointing((0, 100), (0, 140), (0, 150), fold, w, out) == 0, "ngón gập"
    assert pointing(*up, fold[:2] + [((0, 190), (0, 130))], w, out) == 0, "ngón út còn duỗi"
    assert pointing(*up, fold[:2] + [None], w, out) == 1, "che mất 1 ngón vẫn được"
    assert pointing(*up, fold[:1] + [None, None], w, out) == 0, "không thấy đủ ngón thì thôi"
    def hand(states, thumb=(5, 80)):
        points = {"Wrist": (0, 0), "IndexMCP": (10, 100), "MiddleMCP": (0, 100), "ThumbTip": thumb, "ThumbIP": (thumb[0], thumb[1] - 20)}
        for finger, up in zip(FINGERS[1:], states):
            if up is not None:
                points[finger + "Tip"], points[finger + "PIP"] = ((0, 200), (0, 120)) if up else ((0, 90), (0, 100))
        return points
    assert shape(hand((1, 1, 0, 0))) == "peace"
    assert shape(hand((1, 1, 0, None))) == "peace", "one hidden folded finger is fine"
    assert shape(hand((1, 1, None, None))) is None, "two hidden fingers"
    assert shape(hand((1, 1, 1, 0))) == "three"
    assert shape(hand((1, 0, 0, 1))) == "rock"
    assert shape(hand((1, 1, 1, 1), thumb=(90, 90))) == "palm"
    assert shape(hand((1, 1, 1, 1))) is None, "four fingers, thumb tucked in"
    assert shape(hand((0, 0, 0, 0), thumb=(10, 190))) == "thumbs_up"
    assert shape(hand((0, 0, 0, 0))) is None, "fist"
    assert shape(hand((1, 0, 0, 0))) is None, "one finger"
    assert len(SLOTS) == 10 and all(current()[f"{a}_{b}"] in ["none", "mic", *KEYS] for a, b in SLOTS)
    assert clean({"left_palm": "escape", "right_rock": "rm -rf"}) == {"left_palm": "escape"}
    h = Hold()
    seen = [(True, 0), (True, 0.2), (True, 0.4), (True, 0.5), (False, 0.8), (True, 1.0), (False, 1.3), (False, 1.6)]
    assert [h.update(v, t) for v, t in seen] == [None, None, "on", None, None, None, None, "off"], "giữ 2 ngón"
    before = HAND
    for hand, expected in (("right", 1), ("left", 0), ("both", 0)):
        apply({"hand": hand})
        assert pick(["left", "right"]) == expected, ("chọn tay", hand)
    apply({"hand": "left"})
    assert pick(["right", None]) is None, "tay kia thì bỏ qua"
    apply({"hand": before})
    q = Point()
    assert [q.update(1, i / 30) for i in range(3)] == [0, 0, 1], "đủ khung mới cuộn"
    assert q.update(None, 0.15) == 1, "mất dấu thoáng qua vẫn giữ"
    assert q.update(None, 0.5) == 0, "mất lâu thì dừng"
    assert clean({"mode": "pinch", "gain": 99999, "snap_on": False}) == {"mode": "pinch", "gain": 8000, "snap_on": False}
    assert clean({"mode": "x", "gain": "1", "friction": float("nan"), "scroll_on": 1, "la": 1}) == {}
    assert clean([1]) == {}
    for total in (100, -37, 1):
        left, sent = total, 0
        while left:
            step, left = glide(left)
            sent += step
        assert sent == total, "cuộn mượt không làm mất pixel"
    assert usable(0.5, 5, False) and not usable(0.1, 5, False) and not usable(0.5, 0.2, False), "tay trên bàn phím / đang gõ"
    assert usable(0.1, 0.2, True), "đang cuộn thì không cắt ngang"
    print("selftest OK")


def focused_window_center():
    app = NSWorkspace.sharedWorkspace().frontmostApplication()
    if app is None:
        return None
    windows = Quartz.CGWindowListCopyWindowInfo(
        Quartz.kCGWindowListOptionOnScreenOnly | Quartz.kCGWindowListExcludeDesktopElements,
        Quartz.kCGNullWindowID)
    for w in windows:  # thứ tự trước → sau
        b = w["kCGWindowBounds"]
        if w["kCGWindowOwnerPID"] == app.processIdentifier() and w["kCGWindowLayer"] == 0 and b["Height"] > 100:
            return (b["X"] + b["Width"] / 2, b["Y"] + b["Height"] / 2)
    return None


def post_scroll(pixels, point):
    event = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitPixel, 1, pixels)
    if point:  # gán toạ độ thì macOS kéo luôn con trỏ tới đó; không gán = cuộn ngay tại con trỏ
        Quartz.CGEventSetLocation(event, point)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


class Scroller:
    pending, center, checked, speed = 0, None, 0.0, 0.0  # speed: px mỗi nhịp
    target, aimed, rest = 0.0, 0.0, 0.0  # target: tốc độ muốn đạt khi đang chỉ tay

    @classmethod
    def aim(cls, pixels_per_second):
        cls.target, cls.aimed = pixels_per_second / 60, time.monotonic()

    @classmethod
    def fling(cls, pixels_per_second):
        cls.speed = pixels_per_second / 60

    @classmethod
    def stop(cls):
        cls.pending, cls.speed, cls.target, cls.rest = 0, 0.0, 0.0, 0.0

    @classmethod
    def add(cls, pixels):
        cls.pending += pixels

    @classmethod
    def tick(cls):  # 60 lần/giây trên main thread
        if time.monotonic() - cls.aimed > 0.5:
            cls.target = 0.0  # camera ngừng gửi khung thì không được cuộn mãi
        if cls.speed or cls.target:
            if typing_idle() < 0.1:  # gõ phím, bấm hay rê chuột thì dừng ngay
                cls.speed = cls.target = 0.0
            elif cls.target:
                cls.speed += (cls.target - cls.speed) * EASE
            else:
                cls.speed = cls.speed * FRICTION if abs(cls.speed) > 1 else 0.0
            cls.rest += cls.speed
            cls.pending += int(cls.rest)
            cls.rest -= int(cls.rest)
        if not cls.pending:
            return
        focused = TARGET == "focused"
        if focused and time.monotonic() - cls.checked > 0.5:  # hỏi danh sách cửa sổ tốn công, không hỏi mỗi bước
            cls.center, cls.checked = focused_window_center(), time.monotonic()
        step, cls.pending = glide(cls.pending)
        if (cls.center or not focused) and not DRY_RUN:
            post_scroll(step, cls.center if focused else None)


def input_idle():
    return Quartz.CGEventSourceSecondsSinceLastEventType(
        Quartz.kCGEventSourceStateHIDSystemState, Quartz.kCGAnyInputEventType)


def typing_idle():
    # Không tính sự kiện cuộn: lệnh cuộn do chính app gửi ra cũng làm "idle" về 0, khiến app tự thả.
    return min(Quartz.CGEventSourceSecondsSinceLastEventType(Quartz.kCGEventSourceStateHIDSystemState, kind)
               for kind in (Quartz.kCGEventKeyDown, Quartz.kCGEventMouseMoved, Quartz.kCGEventLeftMouseDown))


def usable(y, idle, grabbing):
    # hai chốt chỉ chặn lúc BẮT ĐẦU kẹp, không cắt ngang khi đang cuộn
    return grabbing or (y >= MIN_Y and idle >= TYPING_GRACE)


# tên điểm (theo Vision) -> chỉ số của MediaPipe
FINGERS = ("Thumb", "Index", "Middle", "Ring", "Little")
# đúng thứ tự 0..20 của MediaPipe; ngón cái có CMC/MP/IP, bốn ngón kia MCP/PIP/DIP
NAMES = ["Wrist"] + [f + j for f in FINGERS for j in (("CMC", "MP", "IP", "Tip") if f == "Thumb" else ("MCP", "PIP", "DIP", "Tip"))]
JOINTS = {name: i for i, name in enumerate(NAMES)}


class MediaPipe:
    def __init__(self):
        import mediapipe as mp  # nạp muộn: nặng, chỉ khi được chọn
        import numpy as np
        from mediapipe.tasks.python import BaseOptions, vision

        self.mp, self.np = mp, np
        self.landmarker = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=MODEL), running_mode=vision.RunningMode.VIDEO, num_hands=2))

    def detect(self, buffer, now):
        """Mỗi bàn tay: (điểm chuẩn hoá, y hướng lên như Vision; độ chụm 3D; tay nào)."""
        width, height = Quartz.CVPixelBufferGetWidth(buffer), Quartz.CVPixelBufferGetHeight(buffer)
        Quartz.CVPixelBufferLockBaseAddress(buffer, 1)
        try:
            stride = Quartz.CVPixelBufferGetBytesPerRow(buffer)
            raw = Quartz.CVPixelBufferGetBaseAddress(buffer).as_buffer(stride * height)
            pixels = self.np.frombuffer(raw, self.np.uint8).reshape(height, stride // 4, 4)
            rgb = self.np.ascontiguousarray(pixels[:, :width, 2::-1])  # BGRA -> RGB (bản sao)
        finally:
            Quartz.CVPixelBufferUnlockBaseAddress(buffer, 1)
        image = self.mp.Image(image_format=self.mp.ImageFormat.SRGB, data=rgb)
        result = self.landmarker.detect_for_video(image, int(now * 1000))
        return [self.hand(result, i) for i in range(len(result.handedness))]

    def hand(self, result, i):
        flat, world = result.hand_landmarks[i], result.hand_world_landmarks[i]
        xyz = [(world[i].x, world[i].y, world[i].z) for i in (4, 8, 0, 9)]
        size = math.dist(xyz[2], xyz[3])
        ratio = math.dist(xyz[0], xyz[1]) / size if size else None
        side = result.handedness[i][0].category_name.lower()
        return {name: (flat[n].x, 1 - flat[n].y) for name, n in JOINTS.items()}, ratio, side


class State:
    info = {"camera": False, "hand": False, "grab": False, "tips": [], "ratio": None, "scrolled": 0}
    jpeg = None
    frame_id = 0
    viewers = 0
    new_frame = threading.Condition()
    last_scroll = time.monotonic()
    last_action = {"count": 0}


class Camera(NSObject, protocols=[objc.protocolNamed("AVCaptureVideoDataOutputSampleBufferDelegate")]):
    def init(self):
        self = objc.super(Camera, self).init()
        self.grab, self.point, self.last, self.seen = Grab(), Point(), 0.0, 0.0
        self.holds = {slot: Hold() for slot in SLOTS}
        self.request = Vision.VNDetectHumanHandPoseRequest.alloc().init()
        self.request.setMaximumHandCount_(2)
        self.vision = Vision.VNSequenceRequestHandler.alloc().init()
        self.ci = Quartz.CIContext.context()
        self.rgb = Quartz.CGColorSpaceCreateDeviceRGB()
        self.session = None
        self.mediapipe, self.mode = None, MODE
        return self

    @objc.python_method
    def configure(self):
        width, height = FULL_SIZE if FULL_POWER else (W, H)
        self.out.setVideoSettings_({Quartz.kCVPixelBufferPixelFormatTypeKey: Quartz.kCVPixelFormatType_32BGRA,
                                    Quartz.kCVPixelBufferWidthKey: width, Quartz.kCVPixelBufferHeightKey: height})

    def open(self):
        device = AV.AVCaptureDevice.defaultDeviceWithMediaType_(AV.AVMediaTypeVideo)
        source, error = AV.AVCaptureDeviceInput.deviceInputWithDevice_error_(device, None)
        if source is None:
            raise RuntimeError(f"Cannot open the camera: {error}")
        self.session = AV.AVCaptureSession.alloc().init()
        self.session.addInput_(source)
        out = AV.AVCaptureVideoDataOutput.alloc().init()
        out.setAlwaysDiscardsLateVideoFrames_(True)
        self.out = out
        self.configure()
        self.queue = libdispatch.dispatch_queue_create(b"handscroll.camera", None)
        out.setSampleBufferDelegate_queue_(self, self.queue)
        self.session.addOutput_(out)
        if device.lockForConfiguration_(None)[0]:  # camera chỉ cần chạy 15 khung/giây
            try:
                device.setActiveVideoMinFrameDuration_(CoreMedia.CMTimeMake(1, FPS_HAND))
            except objc.error as e:
                print("Camera rejected the frame rate:", e)
            device.unlockForConfiguration()

    def setRunning_(self, on):
        if self.session is None or bool(self.session.isRunning()) == on:
            return
        self.session.startRunning() if on else self.session.stopRunning()
        self.holds = {slot: Hold() for slot in SLOTS}
        State.info = dict(State.info, camera=on, hand=False, grab=False, tips=[], hands=[], ratio=None, dir=0)
        AppHelper.callAfter(Scroller.stop)
        print("[camera on]" if on else "[idle: camera off]", flush=True)

    @objc.python_method
    def vision_hands(self, buffer):
        self.vision.performRequests_onCVPixelBuffer_error_([self.request], buffer, None)
        hands = []
        for result in self.request.results() or []:
            points, _ = result.recognizedPointsForJointsGroupName_error_(
                Vision.VNHumanHandPoseObservationJointsGroupNameAll, None)
            found = {}
            for name in JOINTS:
                p = points.get(getattr(Vision, "VNHumanHandPoseObservationJointName" + name)) if points else None
                if p and p.confidence() > 0.3:
                    found[name] = (p.location().x, p.location().y)
            hands.append((found, None, {-1: "left", 1: "right"}.get(result.chirality())))
        return hands

    @objc.python_method
    def detect(self, buffer, now):
        if ENGINE == "mediapipe":
            try:
                self.mediapipe = self.mediapipe or MediaPipe()
                return self.mediapipe.detect(buffer, now)
            except Exception as e:  # thiếu thư viện/model: báo rồi quay về Vision, đừng làm chết camera
                print("MediaPipe failed, using Vision:", e, flush=True)
                apply({"engine": "vision"})
        return self.vision_hands(buffer)

    def captureOutput_didOutputSampleBuffer_fromConnection_(self, output, sample, connection):
        with objc.autorelease_pool():
            now = time.monotonic()
            fps = FPS_HAND if FULL_POWER or now - self.seen < 2 else FPS_IDLE
            if now - self.last < 1 / fps - 0.01:
                return
            self.last = now
            buffer = CoreMedia.CMSampleBufferGetImageBuffer(sample)
            if self.mode != MODE:  # đổi cử chỉ giữa chừng: bỏ trạng thái cũ
                self.mode, self.grab, self.point = MODE, Grab(), Point()
                AppHelper.callAfter(Scroller.stop)
            hands = self.detect(buffer, now)
            chosen = pick([side for _, _, side in hands])  # tay dùng để cuộn
            found, ratio3d, _ = hands[chosen] if chosen is not None else ({}, None, None)
            point = found.get
            ratio, tips, y, direction = None, [], 0, 0
            width, height = Quartz.CVPixelBufferGetWidth(buffer), Quartz.CVPixelBufferGetHeight(buffer)
            if found:
                def dist(a, b):
                    return math.hypot((a[0] - b[0]) * width, (a[1] - b[1]) * height)

                wrist, knuckle = point("Wrist"), point("MiddleMCP")
                mcp, pip, tip = point("IndexMCP"), point("IndexPIP"), point("IndexTip")
                if MODE == "point" and mcp and pip and tip:
                    px = lambda q: (q[0] * width, q[1] * height)
                    others = [(px(t), px(m)) if t and m else None for t, m in (
                        (point(f + "Tip"), point(f + "PIP")) for f in ("Middle", "Ring", "Little"))]
                    thumb_tip = point("ThumbTip")
                    direction = pointing(px(mcp), px(pip), px(tip), others, wrist and px(wrist), thumb_tip and px(thumb_tip))
                    tips, y = [mcp, tip], mcp[1]
                thumb, index = point("ThumbTip"), point("IndexTip")
                if MODE == "pinch" and wrist and knuckle and thumb and index and dist(wrist, knuckle) > 1:
                    ratio = dist(thumb, index) / dist(wrist, knuckle) if ratio3d is None else ratio3d
                    tips, y = [thumb, index], (thumb[1] + index[1]) / 2
                # Bản 4 ngón (theo dõi khớp gốc ngón giữa, đếm ngón duỗi hướng lên):
                # if wrist and knuckle:
                # fingers, y = 0, knuckle[1]  # theo dõi khớp gốc ngón giữa: đứng yên dù ngón co duỗi
                # for tip_name, mid_name in (("IndexTip", "IndexPIP"), ("MiddleTip", "MiddlePIP"),
                # ("RingTip", "RingPIP"), ("LittleTip", "LittlePIP")):
                # tip, mid = point(tip_name), point(mid_name)
                # # chỉ tính ngón duỗi hướng lên; ngón cái không xét
                # if tip and mid and tip[1] > wrist[1] and dist(wrist, tip) > EXTENDED * dist(wrist, mid):
                # fingers += 1
                # tips.append(tip)
            seen_hand = any(points for points, _, _ in hands)
            if seen_hand:
                self.seen = now
            made, shown = {}, []  # tay -> (cử chỉ, độ cao bàn tay)
            for points, _, side in hands:
                pixels_of = {name: (p[0] * width, p[1] * height) for name, p in points.items()}
                gesture = shape(pixels_of)
                shown.append({"side": side, "joints": points, "gesture": gesture})
                if side and gesture:
                    made.setdefault(side, (gesture, points.get("MiddleMCP", (0, 0))[1]))
            for (side, name), hold in self.holds.items():
                action = globals()[f"{side}_{name}".upper()]
                gesture, height_of_hand = made.get(side, (None, 0))
                present = gesture == name and action != "none"
                # chốt chống nhầm chỉ chặn lúc bắt đầu giơ
                present = present and (hold.active or usable(height_of_hand, typing_idle(), False))
                if hold.update(present, now) == "on":  # "off" chỉ để sẵn sàng cho lần giơ sau
                    AppHelper.callAfter(press, action)
                    State.last_action = {"side": side, "gesture": name, "action": action, "count": State.last_action["count"] + 1}
                if hold.active:
                    State.last_scroll = now
            if MODE == "point":
                if direction and not usable(y, typing_idle(), self.point.active):
                    direction = 0
                active = self.point.update(direction, now)
                # +1 (chỉ lên) = cuộn về đầu trang = giá trị cuộn dương
                AppHelper.callAfter(Scroller.aim, active * POINT_SPEED)
                if active:
                    State.last_scroll = now
            was_on = self.grab.on
            pixels = self.grab.update(ratio if MODE == "pinch" and usable(y, typing_idle(), was_on) else None, y, now)
            if self.grab.on and not was_on:
                AppHelper.callAfter(Scroller.stop)  # kẹp lại là "giữ" trang đang trôi
            if self.grab.fling:
                AppHelper.callAfter(Scroller.fling, self.grab.fling)
            if self.grab.on:
                State.last_scroll = now
            if pixels:
                AppHelper.callAfter(Scroller.add, pixels)
            State.info = {"camera": True, "hand": seen_hand, "grab": self.grab.on or bool(self.point.active),
                          "tips": tips, "dir": self.point.active,
                          "hands": shown, "last": State.last_action, "full": FULL_POWER,
                          "ratio": ratio and round(ratio, 2), "scrolled": State.info["scrolled"] + pixels}
            if State.viewers:  # chỉ nén JPEG khi có người xem
                image = Quartz.CIImage.imageWithCVPixelBuffer_(buffer)
                data = self.ci.JPEGRepresentationOfImage_colorSpace_options_(image, self.rgb, {})
                with State.new_frame:
                    State.jpeg, State.frame_id = bytes(data), State.frame_id + 1
                    State.new_frame.notify_all()


PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Hand Scroll</title>
<link rel="icon" href="/icon.png">
<style>
:root{--bg:#161514;--card:#211f1d;--line:#34312d;--ink:#f4efe6;--dim:#a8a197;--accent:#e8733d;color-scheme:dark}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.45 -apple-system,sans-serif}
main{max-width:640px;margin:0 auto;padding:20px 20px 32px;display:grid;gap:14px}
header{display:flex;align-items:center;gap:12px} header img{width:44px;height:44px} h1{font-size:19px;margin:0;flex:1}
#s{padding:5px 12px;border-radius:99px;border:1px solid var(--line);color:var(--dim)} #s.on{background:var(--accent);border-color:var(--accent);color:#1c1008;font-weight:600}
.view{position:relative;aspect-ratio:4/3;background:#000;border-radius:14px;overflow:hidden;transform:scaleX(-1)}
.view img,.view canvas{position:absolute;inset:0;width:100%;height:100%}
#d{margin:-6px 2px 0;color:var(--dim);font-size:12px;font-variant-numeric:tabular-nums;min-height:1.45em}
.map{display:grid;grid-template-columns:150px 1fr 1fr;gap:8px 12px;align-items:center;border-top:1px solid var(--line);padding:8px 0}
.map.head{border:0;color:var(--dim);font-size:12px;padding:0} .map select{grid-column:auto;min-width:0}
.guide{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:0;padding:0;list-style:none}
.guide li{background:var(--card);border-radius:12px;padding:10px 12px;color:var(--dim);font-size:12px}
.guide b{display:block;color:var(--ink);font-size:13px}
form{display:grid;gap:14px} fieldset{margin:0;border:0;background:var(--card);border-radius:14px;padding:4px 16px}
legend{float:left;width:100%;padding:10px 0 4px;color:var(--dim);font-size:12px;font-weight:600} legend+*{clear:both}
label{display:grid;grid-template-columns:150px 1fr 44px;gap:12px;align-items:center;min-height:44px;border-top:1px solid var(--line)}
legend+label{border-top:0} label.check{grid-template-columns:1fr auto}
select{grid-column:2/4;background:var(--bg);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:5px 8px;font:inherit}
input[type=range]{accent-color:var(--accent);width:100%} output{text-align:right;color:var(--dim);font-variant-numeric:tabular-nums}
input[type=checkbox]{appearance:none;width:38px;height:22px;border-radius:99px;background:var(--line);position:relative;margin:0;cursor:pointer}
input[type=checkbox]::after{content:"";position:absolute;top:2px;left:2px;width:18px;height:18px;border-radius:50%;background:var(--ink);transition:translate .15s}
input[type=checkbox]:checked{background:var(--accent)} input[type=checkbox]:checked::after{translate:16px 0}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px} small{display:block;color:var(--dim);padding:6px 0 10px}
[hidden]{display:none!important}
@media (prefers-reduced-motion:reduce){*{transition:none!important}}
</style>
<main>
<header><img src="/icon.png" alt=""><h1>Hand Scroll</h1><span id="s" role="status">…</span></header>
<div class="view"><img src="/stream" alt="Camera preview"><canvas width="640" height="480"></canvas></div>
<p id="d"></p>
<ul class="guide">
<li data-mode="point"><b>L shape</b>Thumb sideways, index up or down to scroll</li>
<li data-mode="pinch"><b>Pinch and drag</b>Thumb touches index, drag to scroll</li>
<li><b>Hold a gesture</b>Runs the action you mapped below, once</li>
<li><b>Snap fingers</b>Toggles the mic; say "submit" to send</li>
</ul>
<form>
<fieldset><legend>Features</legend>
<label class="check">Camera gestures<input type="checkbox" role="switch" name="scroll_on"></label>
<label class="check">Snap Mic (finger snap, "submit", mic action)<input type="checkbox" role="switch" name="snap_on"></label>
</fieldset>
<fieldset><legend>Gesture actions</legend>
<div class="map head"><span></span><span>Left hand</span><span>Right hand</span></div>
<div class="map" data-gesture="peace"><span>✌️ Two fingers</span><select name="left_peace" aria-label="Left hand, ✌️ Two fingers"></select><select name="right_peace" aria-label="Right hand, ✌️ Two fingers"></select></div>
<div class="map" data-gesture="three"><span>Three fingers</span><select name="left_three" aria-label="Left hand, Three fingers"></select><select name="right_three" aria-label="Right hand, Three fingers"></select></div>
<div class="map" data-gesture="palm"><span>🖐 Open palm</span><select name="left_palm" aria-label="Left hand, 🖐 Open palm"></select><select name="right_palm" aria-label="Right hand, 🖐 Open palm"></select></div>
<div class="map" data-gesture="rock"><span>🤘 Index + little</span><select name="left_rock" aria-label="Left hand, 🤘 Index + little"></select><select name="right_rock" aria-label="Right hand, 🤘 Index + little"></select></div>
<div class="map" data-gesture="thumbs_up"><span>👍 Thumbs up</span><select name="left_thumbs_up" aria-label="Left hand, 👍 Thumbs up"></select><select name="right_thumbs_up" aria-label="Right hand, 👍 Thumbs up"></select></div>
<small>Fingers point up. Enter and shortcuts go to whichever app is in front.</small>
</fieldset>
<fieldset><legend>Scrolling</legend>
<label>Scrolling hand<select name="hand"><option value="right">Right hand</option><option value="left">Left hand</option><option value="both">Either hand</option></select></label>
<label>Gesture<select name="mode"><option value="point">L shape: point up / down</option><option value="pinch">Pinch and drag</option></select></label>
<label>Scroll where<select name="target"><option value="cursor">Under the mouse pointer</option><option value="focused">Focused window (moves the pointer)</option></select></label>
<label data-mode="point">Speed<input type="range" name="point_speed" min="200" max="4000" step="100"><output></output></label>
<label data-mode="pinch">Drag distance<input type="range" name="gain" min="500" max="8000" step="100"><output></output></label>
<label data-mode="pinch">Pinch below<input type="range" name="pinch_on" min="0.05" max="0.8" step="0.05"><output></output></label>
<label data-mode="pinch">Release above<input type="range" name="pinch_off" min="0.2" max="1.5" step="0.05"><output></output></label>
<label data-mode="pinch">Glide<input type="range" name="friction" min="0.8" max="0.99" step="0.01"><output></output></label>
</fieldset>
<fieldset><legend>Detection</legend>
<label>Engine<select name="engine"><option value="vision">Apple Vision (light)</option><option value="mediapipe">MediaPipe (more CPU)</option></select></label>
<label class="check">Full power: sharper video, 30 fps<input type="checkbox" role="switch" name="full_power"></label>
<small id="mp" hidden>To use MediaPipe, run <code>./run.sh mediapipe</code> and restart the app.</small>
</fieldset>
</form>
</main>
<script>
const c = document.querySelector('canvas').getContext('2d')
const FINGERS = {Thumb: ['CMC', 'MP', 'IP', 'Tip'], Index: 0, Middle: 0, Ring: 0, Little: 0}
const COLORS = ['#ff6b6b', '#e8b23d', '#7bd88f', '#5ac8fa', '#c49bff']
const img = document.querySelector('.view img')
async function frame() {
  let i
  try { i = await (await fetch('/state')).json() } catch { s.textContent = 'App closed'; s.className = ''; return setTimeout(frame, 1000) }
  const H = img.naturalWidth ? 640 * img.naturalHeight / img.naturalWidth : 480
  if (c.canvas.height !== H) { c.canvas.height = H; img.parentElement.style.aspectRatio = 640 / H }
  c.clearRect(0, 0, 640, H)
  const hands = i.hands || []
  for (const hand of hands) {
    const at = name => hand.joints[name] && [hand.joints[name][0] * 640, (1 - hand.joints[name][1]) * H]
    Object.entries(FINGERS).forEach(([finger, joints], n) => {
      const chain = ['Wrist', ...(joints || ['MCP', 'PIP', 'DIP', 'Tip']).map(j => finger + j)].map(at)
      c.strokeStyle = c.fillStyle = COLORS[n]; c.lineWidth = 3
      chain.forEach((p, k) => {
        if (!p) return
        if (chain[k - 1]) { c.beginPath(); c.moveTo(...chain[k - 1]); c.lineTo(...p); c.stroke() }
        c.beginPath(); c.arc(...p, 5, 0, 7); c.fill()
      })
    })
  }
  c.strokeStyle = i.grab ? '#e8733d' : '#f4efe6'
  for (const [x, y] of i.tips) { c.beginPath(); c.arc(x * 640, (1 - y) * H, 11, 0, 7); c.stroke() }
  const label = !i.camera ? 'Camera off' : i.dir ? (i.dir > 0 ? '▲ Scrolling up' : '▼ Scrolling down') : i.grab ? 'Pinching' : i.hand ? 'Hand detected' : 'No hand'
  if (s.textContent !== label) s.textContent = label
  s.className = i.grab ? 'on' : ''
  const names = {left: 'Left', right: 'Right'}
  d.textContent = [...hands.map(h => (names[h.side] || 'Hand') + ': ' + (h.gesture ? h.gesture.replace('_', ' ') : Object.keys(h.joints).length + '/21 joints')),
    i.ratio != null && 'pinch ' + i.ratio, i.last && i.last.count && 'last: ' + i.last.action.replace('_', ' ')].filter(Boolean).join(' · ')
  setTimeout(frame, i.full ? 33 : 100)
}
frame()
const form = document.querySelector('form')
const ACTIONS = {none: '—', mic: 'Toggle mic', enter: 'Enter', escape: 'Escape', space: 'Space (play / pause)', copy: 'Copy', paste: 'Paste',
  undo: 'Undo', mission_control: 'Mission Control', desktop_left: 'Desktop left', desktop_right: 'Desktop right'}
for (const el of form.querySelectorAll('.map select'))
  el.append(...Object.entries(ACTIONS).map(([value, text]) => new Option(text, value)))
function show({has_mediapipe, ...cfg}) {
  form.querySelector('[value=mediapipe]').disabled = !has_mediapipe
  mp.hidden = has_mediapipe
  for (const el of form.querySelectorAll('[name]')) {
    if (el.type === 'checkbox') el.checked = cfg[el.name]; else el.value = cfg[el.name]
    if (el.type === 'range') el.nextElementSibling.value = cfg[el.name]
  }
  for (const el of document.querySelectorAll('[data-mode]')) el.hidden = el.dataset.mode !== cfg.mode
}
const load = () => fetch('/config').then(r => r.json()).then(show)
form.addEventListener('input', e => { if (e.target.type === 'range') e.target.nextElementSibling.value = e.target.value })
form.addEventListener('change', async e => {
  const el = e.target, value = el.type === 'checkbox' ? el.checked : el.type === 'range' ? Number(el.value) : el.value
  const r = await fetch('/config', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({[el.name]: value})})
  if (r.ok) show(await r.json())
})
form.addEventListener('submit', e => e.preventDefault())
load(); addEventListener('focus', load)
</script>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def local(self):
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def config(self):
        has = bool(importlib.util.find_spec("mediapipe")) and os.path.exists(MODEL)
        return self.reply(json.dumps(dict(current(), has_mediapipe=has)).encode(), "application/json")

    def do_POST(self):
        # Chỉ trang của chính app được đổi cài đặt (trang web lạ không gửi được JSON kèm đúng Origin).
        if not self.local() or self.headers.get("Origin") != f"http://{self.headers.get('Host')}" \
                or self.headers.get("Content-Type") != "application/json" or self.path != "/config":
            return self.send_error(403)
        try:
            length = int(self.headers.get("Content-Length", 0))
            changes = clean(json.loads(self.rfile.read(length))) if 0 < length <= 4096 else {}
        except ValueError:
            return self.send_error(400)
        done = threading.Event()
        AppHelper.callAfter(State.controller.change, changes, done)  # AppKit chỉ đụng từ main thread
        done.wait(5)
        return self.config()

    def do_GET(self):
        # Hình camera: chỉ trả cho chính máy này (chặn DNS rebinding và trang web lạ nhúng vào).
        if not self.local() \
                or self.headers.get("Sec-Fetch-Site") == "cross-site" and self.path != "/":
            return self.send_error(403)
        if self.path == "/":
            return self.reply(PAGE.encode(), "text/html; charset=utf-8")
        if self.path == "/config":
            return self.config()
        if self.path == "/state":
            return self.reply(json.dumps(State.info).encode(), "application/json")
        if self.path == "/icon.png":
            with open(os.path.join(HERE, "icon.png"), "rb") as f:
                return self.reply(f.read(), "image/png")
        if self.path != "/stream":
            return self.send_error(404)
        self.send_response(200)
        self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=f")
        self.end_headers()
        with State.new_frame:
            State.viewers += 1
        try:
            seen = State.frame_id
            while True:
                with State.new_frame:
                    State.new_frame.wait_for(lambda: State.frame_id != seen, timeout=5)
                    seen, jpeg = State.frame_id, State.jpeg
                if jpeg:
                    self.wfile.write(b"--f\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n%s\r\n" % (len(jpeg), jpeg))
        except (BrokenPipeError, ConnectionResetError):
            pass
        finally:
            with State.new_frame:
                State.viewers -= 1


class Snap:
    process = None

    @classmethod
    def start(cls):
        subprocess.run(["pkill", "-x", "snapmic"])  # hai bản cùng chạy sẽ bấm Cmd+D hai lần
        with open(os.path.join(SNAP_DIR, "snapmic.log"), "w") as log:
            cls.process = subprocess.Popen([os.path.join(SNAP_DIR, "snapmic"), "--exit-with-parent"] + (["--dry-run"] if DRY_RUN else []),
                                           stdout=log, stderr=log)

    @classmethod
    def mic(cls):  # snapmic lo phần đưa Claude lên và bấm Cmd+D
        if cls.process and cls.process.poll() is None:
            cls.process.send_signal(signal.SIGUSR1)

    @classmethod
    def stop(cls):
        if cls.process:
            cls.process.terminate()
            cls.process.wait(timeout=5)
            cls.process = None


class Menu(NSObject):
    camera = window = web = None
    items = {}

    @objc.python_method
    def change(self, changes, done=None):
        before = current()
        apply(changes)
        after = current()
        if after != before:
            save_config()
        if after["snap_on"] != (Snap.process is not None):
            Snap.start() if after["snap_on"] else Snap.stop()
        if after["scroll_on"] != before["scroll_on"] and self.camera:
            Scroller.stop()
            State.last_scroll = time.monotonic()
            self.camera.setRunning_(after["scroll_on"])
        if after["full_power"] != before["full_power"] and self.camera and self.camera.session:
            self.camera.configure()
        for key, item in self.items.items():
            item.setState_(after[key])
        if done:
            done.set()

    def toggleScroll_(self, item):
        self.change({"scroll_on": not SCROLL_ON})

    def toggleSnap_(self, item):
        self.change({"snap_on": not SNAP_ON})

    def openWindow_(self, sender):
        if self.window is None:
            frame = ((0, 0), (720, 860))
            self.window = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(frame, 1 | 2 | 4 | 8, 2, False)
            self.window.setTitle_("Hand Scroll")
            self.window.setReleasedWhenClosed_(False)
            self.window.setDelegate_(self)
            self.web = WKWebView.alloc().initWithFrame_(frame)
            self.window.setContentView_(self.web)
            self.window.center()
        self.web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_(URL)))
        self.window.makeKeyAndOrderFront_(None)
        NSApplication.sharedApplication().activateIgnoringOtherApps_(True)

    def windowWillClose_(self, notification):
        # đóng cửa sổ thì ngừng tải hình camera, đỡ tốn CPU
        self.web.loadRequest_(NSURLRequest.requestWithURL_(NSURL.URLWithString_("about:blank")))

    def quit_(self, sender):
        NSApplication.sharedApplication().terminate_(None)

    def applicationWillTerminate_(self, notification):  # ⌘Q, menu Dock, menu bar: đều đi qua đây
        Snap.stop()
        if self.camera and self.camera.session:
            self.camera.session.stopRunning()
        print("quit: camera and snap detection stopped", flush=True)

    def applicationShouldHandleReopen_hasVisibleWindows_(self, app, visible):  # bấm icon trên Dock
        self.openWindow_(None)
        return True

    def glide_(self, timer):
        Scroller.tick()

    def tick_(self, timer):
        self.camera.setRunning_(SCROLL_ON and min(input_idle(), time.monotonic() - State.last_scroll) < IDLE_LIMIT)


def main():
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print(f"Already running (port {PORT} is busy).")
        return webbrowser.open(URL)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()

    NSBundle.mainBundle().infoDictionary()["CFBundleName"] = "Hand Scroll"  # tên trên thanh menu, thay cho "python"
    app = NSApplication.sharedApplication()
    app.setActivationPolicy_(0)  # app thường: có icon trên Dock và menu trên cùng
    icon = NSImage.alloc().initWithContentsOfFile_(os.path.join(HERE, "icon.png"))
    app.setApplicationIconImage_(icon)
    load_config()
    menu_target = State.controller = Menu.alloc().init()
    item = NSStatusBar.systemStatusBar().statusItemWithLength_(NSVariableStatusItemLength)
    small = icon.copy()
    small.setSize_((20, 20))
    item.button().setImage_(small)
    menu = NSMenu.alloc().init()
    for title, action, key in (("Open Hand Scroll…", "openWindow:", None), ("Camera gestures", "toggleScroll:", "scroll_on"),
                               ("Snap fingers for mic", "toggleSnap:", "snap_on"), ("Quit Hand Scroll", "quit:", None)):
        entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, "")
        entry.setTarget_(menu_target)
        if key:
            entry.setState_(current()[key])
            menu_target.items[key] = entry
        menu.addItem_(entry)
    item.setMenu_(menu)
    app.setDelegate_(menu_target)
    bar = NSMenu.alloc().init()
    for name, entries in (("Hand Scroll", (("Open window", "openWindow:", "o", menu_target),
                                            ("Quit Hand Scroll", "quit:", "q", menu_target))),
                          ("Window", (("Close window (app keeps running)", "performClose:", "w", None),))):
        sub = NSMenu.alloc().initWithTitle_(name)
        for title, action, key, target in entries:
            entry = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, action, key)
            entry.setTarget_(target)
            sub.addItem_(entry)
        holder = NSMenuItem.alloc().init()
        holder.setSubmenu_(sub)
        bar.addItem_(holder)
    app.setMainMenu_(bar)

    if not DRY_RUN and not Quartz.CGPreflightPostEventAccess():
        Quartz.CGRequestPostEventAccess()
        print("No Accessibility permission: enable Hand Scroll in System Settings → Privacy & Security.")

    camera = menu_target.camera = Camera.alloc().init()

    def granted(ok):
        def start():
            if not ok:
                return print("No Camera permission (System Settings → Privacy & Security → Camera).", flush=True)
            camera.open()
            State.last_scroll = time.monotonic()
            camera.setRunning_(SCROLL_ON)
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1, menu_target, "tick:", None, True)
            NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(
                1 / 60, menu_target, "glide:", None, True)
        AppHelper.callAfter(start)

    AV.AVCaptureDevice.requestAccessForMediaType_completionHandler_(AV.AVMediaTypeVideo, granted)
    if SNAP_ON:
        Snap.start()
    menu_target.openWindow_(None)
    print(f"Hand Scroll is running. Settings + preview: {URL}", flush=True)
    AppHelper.runEventLoop()


if __name__ == "__main__":
    selftest() if "--selftest" in sys.argv else main()
