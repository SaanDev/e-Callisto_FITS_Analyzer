n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
rm -rf "$4"
if mv "$3" "$4"; then
  if mv "$2" "$3"; then
    rm -rf "$4"
  else
    mv "$4" "$3"
  fi
fi
rm -rf "$2"
shift 4
exec "$@" </dev/null >/dev/null 2>&1
