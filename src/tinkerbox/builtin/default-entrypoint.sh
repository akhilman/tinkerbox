#!/bin/sh

[ -n "$CONTAINER_DEBUG" ] && set -x

if [ $(id -u) -ne 0 ]; then
	if [ -n "$XDG_RUNTIME_DIR" ]; then
		sudo chown $(id -u):$(id -g) $XDG_RUNTIME_DIR
	fi
	exec sudo --preserve-env=CONTAINER_DEBUG $0
	exit $?
fi

echo Starting container

if command -v systemd-tmpfiles > /dev/null; then
	command systemd-tmpfiles --create
fi

INIT_USERS="root $(awk -F: '$3 >= 1000 && $3 < 65534 {print $1}' /etc/passwd)"
INIT_SCRIPT=init

for user in $INIT_USERS; do
	home=$(getent passwd $(id -u $user) | cut -d: -f6)
	init=$home/$INIT_SCRIPT
	if [ -x $init ]; then
		sudo -u $user $init &
	fi
done

sleep infinity & sleep_pid=$!

on_sigterm() {
	echo Caught SIGTERM, exiting...
	kill -TERM $sleep_pid
	jobs -p | xargs -r kill -TERM
	wait
}

trap "on_sigterm" TERM
wait

