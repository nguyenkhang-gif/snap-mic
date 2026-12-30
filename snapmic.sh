#!/bin/sh
# ./snapmic.sh [start | stop | dry-run | status]
cd "$(dirname "$0")" || exit 1
cmd=${1:-start}

if [ "$cmd" = stop ]; then
    pkill -x snapmic && echo "Snap Mic stopped" || echo "Snap Mic is not running"
    exit 0
fi

[ snapmic -nt snapmic.swift ] || { echo "Compiling…"; swiftc -O snapmic.swift -o snapmic || exit 1; }

case $cmd in
start)
    # hai bản cùng chạy sẽ bấm Cmd+D hai lần, thành ra mic không đổi
    if pgrep -x snapmic >/dev/null || pgrep -f 'interpret .*snapmic\.swift' >/dev/null; then
        echo "A copy is already running. Stop it first (./snapmic.sh stop, or Ctrl+C in its tab)."
        exit 1
    fi
    nohup ./snapmic >snapmic.log 2>&1 &
    sleep 2
    cat snapmic.log
    kill -0 $! 2>/dev/null && echo "Running in the background (PID $!). You can close this window." ;;
dry-run) exec ./snapmic --dry-run ;;
status) exec ./snapmic --status ;;
*) echo "Commands: start | stop | dry-run | status"; exit 1 ;;
esac
