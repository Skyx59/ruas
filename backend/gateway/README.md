# Gateway RUAS

Nginx Alpine menerima HTTP pada port 80. Compose mengikat port host ke `127.0.0.1` untuk origin Cloudflare Tunnel yang sudah berjalan. TLS publik ditangani oleh Cloudflare. Request di bawah `/api/` diteruskan ke `core-service:8000` dengan path dan query utuh. Request ke root mendapat 404 dari gateway. DNS Docker memungkinkan Nginx menemukan alamat baru core service saat container dibuat ulang. [Dokumentasi Nginx untuk proxy](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_pass) dan [resolusi upstream](https://nginx.org/en/docs/http/ngx_http_upstream_module.html#resolve).

Gateway meneruskan `Host` yang diproses Nginx. Alamat pengunjung diambil dengan modul realip: untuk koneksi dari loopback atau jaringan privat (cloudflared di host, lewat port loopback atau bridge Docker), Nginx memakai header `CF-Connecting-IP` dari Cloudflare sebagai alamat klien. Koneksi dari alamat lain tetap memakai alamat koneksi langsung. Nginx lalu **selalu menulis ulang** `X-Real-IP` dan `X-Forwarded-For` dengan alamat itu, serta mengosongkan `CF-Connecting-IP` dan `Forwarded` sebelum meneruskan ke core.

Core memakai `X-Real-IP` hanya bila koneksi langsung berasal dari loopback atau jaringan privat (yaitu gateway ini), dan memakainya untuk pembatas login per IP. Alamat IPv6 dikelompokkan per prefiks /64. Rantai ini aman hanya selama port host tetap terikat ke `127.0.0.1` dan core hanya terhubung ke network internal Compose. Jangan membuka port gateway ke LAN atau internet dan jangan menambah proxy lain di depan Nginx tanpa menyesuaikan `set_real_ip_from`. Bila tidak, pihak lain dapat mengirim `CF-Connecting-IP` palsu dan memilih jatah login sendiri.

`X-Forwarded-Proto` ditetapkan ke `https` untuk host publik `antislop.stei.fun` dan memakai skema koneksi Nginx untuk host lain. Uvicorn berjalan dengan `--no-proxy-headers`; satu-satunya header proxy yang dibaca aplikasi adalah `X-Real-IP` di atas.

Timeout koneksi upstream adalah 3 detik dan timeout kirim serta baca upstream 10 detik antaroperasi. Ukuran body dibatasi 16 KiB. Health check gateway menguji `/api/health` melalui Nginx sampai ke FastAPI dan SQLite.

Ikuti [runbook STB](../../docs/deployment/README.md) untuk staging dan cutover.
