#!/usr/bin/env bash
# Apply netem to a container from a scratch image (no tc): use host nsenter to enter the container netns.
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  netem_apply_ns.sh apply <container> <iface> <rate> <delay> <jitter> <loss> <gem_p> <gem_r> <gem_1h> <gem_1k>
  netem_apply_ns.sh clear <container> <iface>
EOF
}

[[ $# -ge 1 ]] || { usage; exit 2; }
cmd=$1; shift

case "$cmd" in
  apply)
    [[ $# -eq 10 ]] || { usage; exit 2; }
    c=$1; iface=$2; rate=$3; delay=$4; jitter=$5; loss=$6
    gp=$7; gr=$8; h=$9; k=${10}
    pid=$(docker inspect -f '{{.State.Pid}}' "$c")

    nsenter -t "$pid" -n tc qdisc del dev "$iface" root 2>/dev/null || true

    if [[ "$loss" == "0" && "$gp" == "0" ]]; then
      nsenter -t "$pid" -n tc qdisc add dev "$iface" root netem \
        rate "$rate" delay "$delay" "$jitter"
    else
      nsenter -t "$pid" -n tc qdisc add dev "$iface" root netem \
        rate "$rate" delay "$delay" "$jitter" \
        loss gemodel "${gp}%" "${gr}%" "${h}%" "${k}%"
    fi

    nsenter -t "$pid" -n tc qdisc show dev "$iface"
    ;;

  clear)
    [[ $# -eq 2 ]] || { usage; exit 2; }
    c=$1; iface=$2
    pid=$(docker inspect -f '{{.State.Pid}}' "$c" 2>/dev/null || true)
    if [[ -n "$pid" && "$pid" != "0" ]]; then
      nsenter -t "$pid" -n tc qdisc del dev "$iface" root 2>/dev/null || true
    fi
    echo "cleared $c:$iface"
    ;;

  *) usage; exit 2 ;;
esac
