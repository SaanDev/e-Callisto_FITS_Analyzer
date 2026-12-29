n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
shift
exec "$@" </dev/null >/dev/null 2>&1
