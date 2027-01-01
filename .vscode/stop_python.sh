#!/bin/sh
# Stop every Python process started from this workspace and close the
# VS Code terminal it was running in (by ending that terminal's shell).
# Usage: stop_python.sh <workspaceFolder>

WS="${1:-$(pwd)}"
pids=""

for pid in $(ps -axo pid=,comm= | awk '{n=$2; sub(/.*\//,"",n)} n ~ /^[Pp]ython/ {print $1}'); do
    # skip helper processes that VS Code extensions run
    case "$(ps -o args= -p "$pid")" in *"/.vscode/extensions/"*) continue ;; esac
    # only processes whose working directory is inside this workspace
    cwd=$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')
    case "$cwd" in "$WS"|"$WS"/*) ;; *) continue ;; esac
    pids="$pids $pid"
done

[ -z "$pids" ] && { echo "No Python processes to stop."; exit 0; }

shells=""
for pid in $pids; do
    ppid=$(ps -o ppid= -p "$pid" | tr -d ' ')
    pname=$(basename -- "$(ps -o comm= -p "$ppid" 2>/dev/null | sed 's/^-//')")
    case "$pname" in zsh|bash|sh|fish) shells="$shells $ppid" ;; esac
done

kill $pids 2>/dev/null
sleep 0.5
kill -9 $pids 2>/dev/null          # anything that ignored SIGTERM
[ -n "$shells" ] && kill -HUP $shells 2>/dev/null   # closes those terminals
echo "Stopped Python:$pids"
