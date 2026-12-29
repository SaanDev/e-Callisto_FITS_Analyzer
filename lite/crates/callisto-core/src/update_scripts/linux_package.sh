pkexec /bin/sh -c "$1" sh "$2" "$3" "$4" "$5" 2>"$6"
status=$?
kill -0 "$2" 2>/dev/null && exit "$status"
[ "$status" -eq 0 ] && rm -f -- "$3"
shift 6
exec "$@" </dev/null >/dev/null 2>&1
