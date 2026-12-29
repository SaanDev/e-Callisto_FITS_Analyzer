PATH=/usr/sbin:/usr/bin:/sbin:/bin
export PATH
umask 022
dir=$(mktemp -d /var/tmp/e-callisto-update.XXXXXX) || exit 3
trap 'rm -rf "$dir"' EXIT
file="$dir/update.$4"
cp -- "$2" "$file" || exit 3
echo "$3  $file" | sha256sum -c - >&2 || exit 3
echo READY
exec 1>&2
n=0
while kill -0 "$1" 2>/dev/null; do
  n=$((n + 1))
  [ "$n" -gt 600 ] && exit 4
  sleep 0.5
done
if [ "$4" = deb ]; then
  if command -v apt-get >/dev/null 2>&1; then
    DEBIAN_FRONTEND=noninteractive apt-get -o DPkg::Lock::Timeout=120 install -y "$file"
  else
    dpkg -i "$file"
  fi
elif command -v dnf >/dev/null 2>&1; then
  dnf install -y "$file"
elif command -v zypper >/dev/null 2>&1; then
  zypper --non-interactive install --allow-unsigned-rpm "$file"
elif command -v yum >/dev/null 2>&1; then
  yum install -y "$file"
else
  rpm -U "$file"
fi
