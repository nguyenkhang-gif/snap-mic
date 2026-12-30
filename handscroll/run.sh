#!/bin/sh
# ./run.sh [start | stop | build | log | selftest | mediapipe]
cd "$(dirname "$0")" || exit 1
DIR=$(pwd)
APP="$DIR/Hand Scroll.app"

build() {
    [ -d .venv ] || python3 -m venv .venv || exit 1
    .venv/bin/python -c 'import Vision, AVFoundation, libdispatch, WebKit' 2>/dev/null ||
        .venv/bin/pip install -q -r requirements.txt || exit 1
    [ ../snapmic -nt ../snapmic.swift ] || swiftc -O ../snapmic.swift -o ../snapmic || exit 1
    mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources" icon.iconset
    sips -s format png ../icons/b-skeleton.svg --out icon.png >/dev/null || exit 1
    for s in 16 32 128 256 512; do
        sips -z $s $s icon.png --out icon.iconset/icon_${s}x$s.png >/dev/null
        sips -z $((s * 2)) $((s * 2)) icon.png --out icon.iconset/icon_${s}x$s@2x.png >/dev/null
    done
    iconutil -c icns icon.iconset -o "$APP/Contents/Resources/icon.icns" && rm -rf icon.iconset
    cat >"$APP/Contents/Info.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<plist version="1.0"><dict>
<key>CFBundleName</key><string>Hand Scroll</string>
<key>CFBundleIdentifier</key><string>local.khang.handscroll</string>
<key>CFBundleExecutable</key><string>handscroll</string>
<key>CFBundleIconFile</key><string>icon</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>LSUIElement</key><true/>
<key>NSCameraUsageDescription</key><string>Hand tracking for scrolling and gestures. Video never leaves your Mac.</string>
<key>NSMicrophoneUsageDescription</key><string>Listens for finger snaps to toggle the mic. Audio never leaves your Mac.</string>
</dict></plist>
EOF
    cc -O2 -DDIR="\"$DIR\"" launcher.c -o "$APP/Contents/MacOS/handscroll" || exit 1
    codesign --force -s - "$APP"
}

case ${1:-start} in
start) [ -d "$APP" ] || build
    [ ../snapmic -nt ../snapmic.swift ] || swiftc -O ../snapmic.swift -o ../snapmic || exit 1
    open "$APP" ;;
build) build && echo "Built $APP" ;;
stop) pkill -x snapmic; pkill -f "$DIR/handscroll.py" && echo "Hand Scroll stopped" || echo "Hand Scroll is not running" ;;
log) tail -n 20 handscroll.log ;;
selftest) .venv/bin/python handscroll.py --selftest ;;
mediapipe) # optional, ~250 MB
    [ -d .venv ] || python3 -m venv .venv || exit 1
    .venv/bin/pip install -q -r requirements-mediapipe.txt && mkdir -p models &&
        curl -fsS -o models/hand_landmarker.task \
            https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task &&
        echo "MediaPipe installed. Restart the app, then pick it in the settings." ;;
*) echo "Commands: start | stop | build | log | selftest | mediapipe"; exit 1 ;;
esac
