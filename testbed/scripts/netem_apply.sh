#!/usr/bin/env bash
# Apply / clear netem impairment on a container's egress interface.
# Affects egress only: attaching to pub:eth0 emulates the "UAV uplink".
set -euo pipefail

usage() {
  cat <<'EOF'
Usage:
  netem_apply.sh apply <container> <iface> <rate> <delay> <jitter> <loss> <gem_p> <gem_r> <gem_1h> <gem_1k>
  netem_apply.sh clear <container> <iface>

Arguments (apply):
  rate     bandwidth, e.g. 5mbit / 2mbit
  delay    base delay, e.g. 100ms
  jitter   jitter, e.g. 20ms
  loss     legacy random loss percentage; mutually exclusive with gemodel (0 means no loss)
  gem_p    Gilbert-Elliott bad-state loss rate % (burst loss, recommended)
  gem_r    probability of entering the bad state %
  gem_1h   good->bad transition probability %
  gem_1k   bad->good transition probability %

Example:
  netem_apply.sh apply moq-pub eth0 5mbit 100ms 20ms 0 10 30 70 0.1
  netem_apply.sh clear moq-pub eth0
EOF
}

[[ $# -ge 1 ]] || { usage; exit 2; }
cmd=$1; shift

case "$cmd" in
  apply)
    [[ $# -eq 10 ]] || { usage; exit 2; }
    c=$1; iface=$2; rate=$3; delay=$4; jitter=$5; loss=$6
    gp=$7; gr=$8; h=$9; k=${10}

    docker exec "$c" tc qdisc del dev "$iface" root 2>/dev/null || true

    if [[ "$loss" == "0" && "$gp" == "0" ]]; then
      docker exec "$c" tc qdisc add dev "$iface" root netem \
        rate "$rate" delay "$delay" "$jitter"
    else
      docker exec "$c" tc qdisc add dev "$iface" root netem \
        rate "$rate" delay "$delay" "$jitter" \
        loss gemodel "${gp}%" "${gr}%" "${h}%" "${k}%"
    fi

    docker exec "$c" tc qdisc show dev "$iface"
    ;;

  clear)
    [[ $# -eq 2 ]] || { usage; exit 2; }
    c=$1; iface=$2
    docker exec "$c" tc qdisc del dev "$iface" root 2>/dev/null || true
    echo "cleared $c:$iface"
    ;;

  *)
    usage; exit 2
    ;;
esac
