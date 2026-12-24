#!/bin/sh
# ./snapmic.sh [start | stop | dry-run | status]
cd "$(dirname "$0")" || exit 1
cmd=${1:-start}

if [ "$cmd" = stop ]; then
    pkill -x snapmic && echo "Đã tắt Snap Mic" || echo "Snap Mic không chạy"
    exit 0
fi

[ snapmic -nt snapmic.swift ] || { echo "Đang biên dịch…"; swiftc -O snapmic.swift -o snapmic || exit 1; }

case $cmd in
start)
    # hai bản cùng chạy sẽ bấm Cmd+D hai lần, thành ra mic không đổi
    if pgrep -x snapmic >/dev/null || pgrep -f 'interpret .*snapmic\.swift' >/dev/null; then
        echo "Đang có một bản chạy. Tắt nó trước (./snapmic.sh stop, hoặc Ctrl+C ở tab đang chạy)."
        exit 1
    fi
    nohup ./snapmic >snapmic.log 2>&1 &
    sleep 2
    cat snapmic.log
    kill -0 $! 2>/dev/null && echo "Đang chạy ngầm (PID $!). Đóng cửa sổ này được." ;;
dry-run) exec ./snapmic --dry-run ;;
status) exec ./snapmic --status ;;
*) echo "Lệnh: start | stop | dry-run | status"; exit 1 ;;
esac
