#!/bin/sh
# Data laporan uji untuk memeriksa tampilan kejadian, status, dan bobot di aplikasi.
#
# Membuat 4 akun uji baru (tingkat Baru, bobot 1) lalu:
#   1. Banjir sedang: dilaporkan akun A dan B, dikonfirmasi "masih terjadi" oleh C dan "sudah selesai"
#      oleh D. Hasil: Terkonfirmasi, "Masih terjadi: 3 warga, bobot 3", "Sudah selesai: 1 warga, bobot 1".
#   2. Kemacetan ringan: dilaporkan akun A saja. Hasil: Belum terkonfirmasi, bobot 1.
#   3. Hambatan berat (jalan tertutup) sekitar 250 m ke timur: dilaporkan akun B. Hasil: Belum terkonfirmasi.
#
# Pemakaian (isi LAT dan LON dengan titik di dekat Anda agar muncul di Home dan Peta):
#   BASE=https://antislop.stei.fun/api LAT=-6.8915 LON=107.6107 sh backend/scripts/seed-laporan-uji.sh
#
# Data ini masuk ke server BASE. Kejadian berakhir sendiri: kemacetan 2 jam, banjir 6 jam, hambatan 24 jam.
# Akun uji tetap ada; admin bisa memblokirnya bila perlu. Butuh: curl, python3.

set -eu
BASE="${BASE:-https://antislop.stei.fun/api}"
LAT="${LAT:?isi LAT, mis. LAT=-6.8915}"
LON="${LON:?isi LON, mis. LON=107.6107}"
RUN="$(date +%s)"
PASSWORD="UjiRuas-${RUN}-pass"

json() { python3 -c "import json,sys; d=json.load(sys.stdin); print(d$1)"; }

post() { # post <path> <token|-> <json>  -> mencetak body, kode HTTP di $CODE_FILE
  _auth=""
  [ "$2" != "-" ] && _auth="Authorization: Bearer $2"
  curl -sS -m 20 -o "$TMP/body" -w '%{http_code}' -X POST -H "Content-Type: application/json" ${_auth:+-H "$_auth"} -d "$3" "$BASE$1" > "$TMP/code"
  cat "$TMP/body"
}

# Kirim dengan "position" (server v1.0.0 terbaru). Server lama menolak field itu (422), maka dikirim ulang tanpa.
post_witness() { # post_witness <path> <token> <json-tanpa-position> <lat> <lon>
  _with=$(printf '%s' "$3" | python3 -c "import json,sys; d=json.load(sys.stdin); d['position']={'latitude':$4,'longitude':$5,'accuracy_meters':10}; print(json.dumps(d))")
  _body=$(post "$1" "$2" "$_with")
  if [ "$(cat "$TMP/code")" = "422" ] && printf '%s' "$_body" | grep -q '"position"'; then
    _body=$(post "$1" "$2" "$3")
  fi
  printf '%s' "$_body"
}

account() { # account <huruf> -> token
  _email="uji-${RUN}-$1@example.com"
  post /auth/register - "{\"email\":\"$_email\",\"password\":\"$PASSWORD\",\"display_name\":\"Uji $1\"}" > /dev/null
  [ "$(cat "$TMP/code")" = "201" ] || { echo "Registrasi $1 gagal: $(cat "$TMP/code") $(cat "$TMP/body")" >&2; exit 1; }
  curl -sS -m 20 -X POST --data-urlencode "username=$_email" --data-urlencode "password=$PASSWORD" "$BASE/auth/token" | json "['access_token']"
}

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

echo "Server: $BASE"
A=$(account A); B=$(account B); C=$(account C); D=$(account D)
echo "4 akun uji dibuat (uji-${RUN}-A..D@example.com, password: $PASSWORD)"

EAST=$(python3 -c "print(round($LON + 0.00225, 6))")   # sekitar 250 m ke timur

FLOOD=$(post_witness /road-reports "$A" "{\"latitude\":$LAT,\"longitude\":$LON,\"incident_type\":\"flood\",\"severity\":\"medium\",\"description\":\"Uji: air setinggi betis di lajur kiri.\",\"location_label\":\"Titik uji banjir\"}" "$LAT" "$LON" | json "['incident_id']")
echo "Banjir: laporan A -> HTTP $(cat "$TMP/code"), kejadian $FLOOD"
post_witness /road-reports "$B" "{\"latitude\":$LAT,\"longitude\":$LON,\"incident_type\":\"flood\",\"severity\":\"medium\",\"description\":\"Uji: genangan masih ada, motor lewat pelan.\",\"location_label\":\"Titik uji banjir\"}" "$LAT" "$LON" > /dev/null
echo "Banjir: laporan B -> HTTP $(cat "$TMP/code")"
post_witness "/incidents/$FLOOD/confirmations" "$C" '{"state":"ongoing"}' "$LAT" "$LON" > /dev/null
echo "Banjir: C masih terjadi -> HTTP $(cat "$TMP/code")"
post_witness "/incidents/$FLOOD/confirmations" "$D" '{"state":"cleared"}' "$LAT" "$LON" > /dev/null
echo "Banjir: D sudah selesai -> HTTP $(cat "$TMP/code")"

post_witness /road-reports "$A" "{\"latitude\":$LAT,\"longitude\":$LON,\"incident_type\":\"traffic\",\"severity\":\"low\",\"description\":\"Uji: arus kendaraan melambat.\",\"location_label\":\"Titik uji macet\"}" "$LAT" "$LON" > /dev/null
echo "Kemacetan: laporan A -> HTTP $(cat "$TMP/code")"
post_witness /road-reports "$B" "{\"latitude\":$LAT,\"longitude\":$EAST,\"incident_type\":\"obstacle\",\"severity\":\"high\",\"description\":\"Uji: pohon tumbang menutup jalan.\",\"location_label\":\"Titik uji hambatan\"}" "$LAT" "$EAST" > /dev/null
echo "Hambatan: laporan B -> HTTP $(cat "$TMP/code")"

echo
echo "Ringkasan kejadian banjir:"
curl -sS -m 20 "$BASE/incidents/$FLOOD" | python3 -c "
import json,sys; d=json.load(sys.stdin)
print(f\"  status {d['status']}, laporan {d['report_count']}\")
print(f\"  masih terjadi: {d['ongoing_accounts']} warga, bobot {d['ongoing_weight']}\")
print(f\"  sudah selesai: {d['cleared_accounts']} warga, bobot {d['cleared_weight']}\")"
