# Checklist Uji Rilis — Web Jelajah

Checklist manual untuk rilis PR #1 (`feat/frontend-v2` → `main`). Rilis ini mencakup:

- **Backend**: alur lupa password, perbaikan akses anggota/statistik/summary, dan fitur v2 (AI planner, bookmark, duplikasi, review, buddies, pesan).
- **Frontend v1** (produksi, `jelajah.raya.bio`): halaman lupa password dan reset password.
- **Frontend v2** (situs baru `jelajah-frontend-v2` di Render): seluruh aplikasi.

Tes otomatis backend (`python manage.py test`, 214 tes) sudah menguji aturan izin per peran. Checklist ini fokus pada hal yang tidak bisa dijangkau tes backend: UI, alur end-to-end di browser, email, cookie lintas domain, dan konfigurasi deploy.

> Cara pakai: kerjakan berurutan dari atas. Bagian **P0** wajib lolos semua sebelum rilis. Bagian **P1** boleh menyisakan bug kecil kalau sudah dicatat sebagai issue. Isi kolom catatan di akhir file.

---

## 0. Persiapan

### Akun uji

Siapkan akun-akun ini di lingkungan yang dites (staging atau produksi setelah deploy), dengan **email yang bisa kamu buka** supaya email-emailnya bisa dicek:

| Peran | Keterangan |
|---|---|
| **Owner** | pembuat trip uji |
| **Co-organizer** | anggota ACCEPTED dengan peran CO_ORGANIZER |
| **Member** | anggota ACCEPTED dengan peran MEMBER |
| **Pending** | sudah minta join, belum diterima |
| **Stranger** | punya akun, bukan anggota trip |
| **Anonim** | tidak login (pakai jendela incognito) |

Buat dua trip: **Trip Privat** (`is_public` mati) dan **Trip Publik** (`is_public` aktif, `is_joinable` aktif).

### Browser dan perangkat

- [ ] Chrome desktop (terbaru)
- [ ] Safari desktop (penting untuk cookie lintas domain, lihat §1.3)
- [ ] Firefox desktop
- [ ] Safari iOS (iPhone)
- [ ] Chrome Android

---

## 1. Konfigurasi deploy — P0

### 1.1 Render dashboard

- [ ] Service `jelajah-frontend-v2` terbentuk dari blueprint `render.yaml`.
- [ ] `VITE_BACKEND_URL` di v2 diisi dengan URL API lengkap, termasuk `/api` (contoh `https://<backend>/api`).
- [ ] `VITE_GOOGLE_CLIENT_ID` di v2 sama dengan `GOOGLE_OAUTH_CLIENT_ID` di backend (atau dikosongkan kalau Google sign-in belum mau diaktifkan di v2).
- [ ] Origin v2 (contoh `https://jelajah-frontend-v2.onrender.com` atau domain custom) **sudah ditambahkan** ke `CORS_ALLOWED_ORIGINS` dan `CSRF_TRUSTED_ORIGINS` di backend.
- [ ] `FRONTEND_URL` di backend tetap menunjuk ke v1 (`https://jelajah.raya.bio`). Semua link di email akan menuju ke sini.
- [ ] Google Cloud Console: origin v2 sudah ada di **Authorized JavaScript origins** milik OAuth client.
- [ ] Kredensial email (SES dan/atau SendGrid) terisi. Tanpa ini, email reset password tidak pernah terkirim.

### 1.2 Build dan deploy

- [ ] Deploy backend sukses (log `build.sh`: install, collectstatic, migrate tanpa error). Rilis ini tidak membawa migrasi baru.
- [ ] Deploy v1 sukses dan `https://jelajah.raya.bio` terbuka.
- [ ] Deploy v2 sukses, halaman utama terbuka, favicon tampil.
- [ ] v2: buka langsung URL dalam (mis. `/trips`, `/explore`, `/login`) lalu refresh. Harus tetap terbuka, **bukan 404** (rewrite SPA).
- [ ] v2: DevTools → Network. Request API menuju domain backend yang benar, bukan `undefined/...`.
- [ ] v2: DevTools → Console. Tidak ada error CORS.

### 1.3 Cookie lintas domain

Backend dan frontend berada di domain berbeda, dan auth memakai cookie HttpOnly dengan `SameSite=None; Secure`.

- [ ] Login di v1 dengan **Chrome**: sesudah refresh halaman, user tetap login.
- [ ] Login di v2 dengan **Chrome**: sesudah refresh halaman, user tetap login.
- [ ] Login di v1 dan v2 dengan **Safari desktop dan iOS**: sesudah refresh, user tetap login. Kalau terlempar keluar, Safari memblokir cookie pihak ketiga. Catat sebagai blocker. Solusinya, backend dan frontend harus berada di domain induk yang sama (mis. `api.raya.bio`), lalu atur `AUTH_COOKIE_DOMAIN`.
- [ ] DevTools → Application → Cookies: cookie `access` dan `refresh` bertanda **HttpOnly** dan **Secure**, dan tidak ada token di Local Storage.

---

## 2. Keamanan — P0

Perbaikan keamanan di rilis ini harus dicek ulang di lingkungan yang sudah ter-deploy. Login sebagai **Stranger**, lalu panggil API dari DevTools Console di tab v2 (cookie terkirim otomatis):

```js
const api = "<VITE_BACKEND_URL>";        // contoh: https://<backend>/api
const trip = "<ID Trip Privat>";
const opt = { credentials: "include" };
```

- [ ] `fetch(`${api}/trips/${trip}/`, opt)` → **403/404** (Stranger tidak bisa membaca trip privat).
- [ ] `fetch(`${api}/trips/${trip}/members/items/`, opt)` → **403** (sebelum perbaikan: 200 dengan email dan kontak darurat).
- [ ] `fetch(`${api}/trips/${trip}/members/statistics/`, opt)` → **403**.
- [ ] `fetch(`${api}/trips/${trip}/itineraries/summary/`, opt)` → **403**. Ulangi di jendela incognito (anonim) → **401/403**.
- [ ] Upaya menambahkan diri sebagai organizer harus **403**, dan Stranger tidak muncul di tab Travelers milik Owner:
  ```js
  fetch(`${api}/trips/${trip}/members/items/`, { ...opt, method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ user_id: "<ID user Stranger>", status: "ACCEPTED", role: "ORGANIZER" }) })
  ```
- [ ] `fetch(`${api}/trips/00000000-0000-0000-0000-000000000000/itineraries/summary/`, opt)` → **404**, bukan 500.
- [ ] Endpoint lupa password tidak membocorkan email terdaftar: kirim `POST /auth/password-reset/` untuk email terdaftar dan tidak terdaftar. Kedua respons harus **identik**.

---

## 3. Autentikasi — P0 (v1 dan v2)

Kerjakan di **v1 dan v2**, kecuali ada tanda [v2].

### 3.1 Register dan login

- [ ] Register dengan data valid → berhasil, lalu email **Welcome** masuk.
- [ ] Register dengan password lemah (tanpa huruf besar, angka, atau simbol, atau kurang dari 8 karakter) → pesan error jelas, akun tidak dibuat.
- [ ] Register dengan email yang sudah terdaftar → pesan error.
- [ ] Login benar → masuk ke halaman tujuan. Kalau ada `?redirect=`, harus kembali ke halaman itu.
- [ ] Login dengan password salah → pesan error, tetap di halaman login.
- [ ] Pastikan akun `demo@example.com` ada di produksi, lalu cek tombol login **demo** berfungsi.
- [ ] Logout → kembali ke kondisi anonim. Tombol Back di browser tidak menampilkan data privat.
- [ ] Biarkan sesi berjalan lebih dari 1 hari (atau hapus cookie `access` saja), lalu lakukan aksi → token di-refresh diam-diam dan aksi tetap berhasil.
- [ ] Halaman yang dilindungi (v1 `/trips/my`, v2 `/trips`, `/buddies`, `/messages`, `/profile`) saat belum login → diarahkan ke login.

### 3.2 Lupa password (fitur baru)

- [ ] Halaman login menampilkan link **"Forgot password?"** yang membuka `/forgot-password`.
- [ ] Kirim email terdaftar → muncul pesan "If an account exists…", dan email **Reset Your Jelajah Password** masuk.
- [ ] Kirim email tidak terdaftar → muncul pesan yang sama, tanpa email terkirim.
- [ ] Link di email membuka `https://jelajah.raya.bio/reset-password/<id>/<token>` (v1) dengan judul **"Choose a New Password"**.
- [ ] Password lemah → ditolak dengan pesan jelas.
- [ ] Password valid → diarahkan ke `/login?reset=1` dengan pesan "Your password has been reset". Login dengan password baru berhasil, password lama gagal.
- [ ] Buka link yang sama sekali lagi → pesan "invalid or has expired", lalu otomatis pindah ke `/forgot-password` dalam ±3 detik.
- [ ] Sebelum reset, login dulu di browser lain. Setelah reset, sesi di browser lain itu ikut keluar (paling lambat setelah token access habis atau saat refresh).
- [ ] Minta reset lebih dari 5 kali dalam satu jam → permintaan berikutnya ditolak (throttle), dan UI menampilkan pesan error.
- [ ] [v2] Ulangi alur ini dengan membuka `/forgot-password` dan `/reset-password/...` langsung di domain v2.

### 3.3 Undangan (set password)

- [ ] Owner mengundang email yang belum punya akun → email "You've Been Added to Trip" berisi link **set password**.
- [ ] Link membuka halaman **"Create Password"** (bukan "Choose a New Password"). Setelah diisi, user bisa login dan langsung melihat trip-nya.
- [ ] Link kedaluwarsa → diarahkan ke `/resend-set-password-email`, dan kirim ulang berhasil.

### 3.4 Google sign-in [v2]

- [ ] Tombol "Sign in with Google" tampil (kalau `VITE_GOOGLE_CLIENT_ID` diisi) dan popup terbuka.
- [ ] Akun Google baru → akun dibuat, user login, email Welcome masuk.
- [ ] Akun Google dengan email yang sudah terdaftar pakai password → masuk ke akun lama yang sama, tanpa duplikat.
- [ ] Popup ditutup tanpa memilih akun → tidak ada error yang membuat aplikasi macet.

---

## 4. Trip — P0

### 4.1 CRUD trip (v1 dan v2)

- [ ] Buat trip: judul, destinasi, tanggal, budget, tag (pilih tag yang sudah ada dan buat tag baru) → tersimpan, user menjadi Organizer.
- [ ] Validasi tanggal: tanggal mulai di masa lalu, atau tanggal selesai sebelum/sama dengan tanggal mulai → ditolak dengan pesan jelas.
- [ ] Edit trip sebagai Owner dan Co-organizer → berhasil.
- [ ] Sebagai Member: tombol edit dan hapus **tidak tampil**.
- [ ] Hapus trip (hanya Owner) → ada dialog konfirmasi, trip hilang dari daftar, dan URL trip-nya tidak bisa dibuka lagi.
- [ ] Jumlah slot anggota tidak bisa diturunkan di bawah jumlah anggota yang sudah ACCEPTED.
- [ ] [v2] Upload cover (JPEG/PNG/WebP) → tampil. Ganti cover lalu hapus cover → kembali ke gambar default sesuai destinasi.
- [ ] [v2] Upload file bukan gambar, atau gambar yang terlalu besar → pesan error.

### 4.2 Visibilitas (cek per peran)

| Halaman | Owner | Co-org | Member | Pending | Stranger | Anonim |
|---|---|---|---|---|---|---|
| Detail **Trip Privat** | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |
| Detail **Trip Publik** | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| Tab Budget/Expenses Trip Publik | ✅ | ✅ | ✅ | ❌ | ❌ | ❌ |

- [ ] Semua sel tabel di atas sudah dicek. Tanda ❌ artinya halaman menampilkan pesan "tidak ditemukan / tidak punya akses" yang rapi, bukan layar kosong atau error mentah.
- [ ] Trip Privat tidak muncul di Explore maupun di daftar trip milik Stranger.
- [ ] [v2] Daftar `/trips` hanya berisi trip milik user atau trip di mana user sudah ACCEPTED.

### 4.3 Join dan manajemen anggota

- [ ] Stranger membuka Trip Publik lalu menekan **Join** → toast "Join request sent", dan Owner menerima email "New Join Request".
- [ ] Menekan Join lagi → pesan "already requested".
- [ ] Trip penuh atau `is_joinable` mati → tombol Join tidak ada atau ditolak dengan pesan jelas.
- [ ] Owner menerima anggota Pending → status menjadi ACCEPTED, anggota menerima email "Accepted", dan sekarang bisa membuka Trip Privat.
- [ ] Owner menolak (Declined) dan memblokir (Blocked) anggota → masing-masing mengirim email yang sesuai. Anggota yang diblokir kehilangan akses dan tidak bisa join lagi.
- [ ] Owner menambah anggota memakai email user yang sudah terdaftar → langsung ACCEPTED, dan email "Added" masuk.
- [ ] Membership milik Owner tidak bisa diubah atau dihapus (tombolnya tidak ada atau ditolak).
- [ ] Hanya Owner dan ORGANIZER yang bisa mengundang dan mengelola anggota. Login sebagai **Co-organizer**: tombol **Invite traveler** dan aksi edit/hapus anggota **tidak tampil** di v2 (tab Travelers) maupun v1 (tab Members), padahal tombol edit trip tetap ada. Sejak rilis ini, backend menolak Co-organizer yang mencoba menambah anggota.
- [ ] Member dan Pending: tidak ada tombol Invite maupun aksi anggota.
- [ ] Tab Travelers pada Trip Publik tetap bisa dibuka oleh Stranger yang sudah login.

### 4.4 Duplikat, bookmark, review [v2]

- [ ] Duplicate trip (dari `/trips` atau dari template di Explore) → trip baru bersifat privat dengan tanggal bergeser, itinerary/packing/checklist ikut tersalin, sedangkan anggota dan expense tidak.
- [ ] Bookmark trip publik di Explore → ikon berubah dan jumlah simpan bertambah. Setelah refresh, status bookmark tetap. Hapus bookmark → jumlah berkurang. (v2 belum punya halaman daftar trip tersimpan.)
- [ ] Bookmark saat tidak login → diarahkan ke login, bukan error.
- [ ] Salin link share → toast "Share link copied", dan link-nya bisa dibuka di incognito (untuk Trip Publik).
- [ ] Review: pilih bintang dan tulis komentar → tersimpan, rata-rata rating ter-update. Edit lalu hapus review berfungsi.
- [ ] Kirim review tanpa bintang → toast "Pick a star rating first".
- [ ] Owner tidak bisa me-review trip miliknya sendiri.

---

## 5. Isi trip — P0

Kerjakan di **v2** (tab trip detail) dan **v1** (halaman `/trips/:id/manage`).

### 5.1 Itinerary

- [ ] Owner dan Co-organizer: tambah, edit, dan hapus stop (nama, tipe, alamat, waktu kunjungan, biaya, URL booking).
- [ ] Waktu kunjungan di luar rentang tanggal trip → ditolak.
- [ ] Biaya negatif atau URL booking tidak valid → ditolak.
- [ ] Ubah status stop (Planned/Visited/…) → statistik dan summary per hari di overview ter-update.
- [ ] Member: bisa melihat, tapi tidak ada tombol tambah/edit/hapus.
- [ ] Trip Publik dibuka anonim → itinerary terlihat (read-only).

### 5.2 Budget dan expenses (paling kritis: menyangkut uang)

- [ ] Tambah expense dengan pembagian rata ke beberapa anggota → total split sama dengan jumlah expense, dan pembayar otomatis bertanda "paid".
- [ ] Pembagian manual dengan total split ≠ jumlah expense → ditolak, dan **tidak ada** expense setengah jadi yang tersimpan.
- [ ] Edit expense: ubah jumlah dan pembagiannya → angka per anggota di tab Budget/Travelers benar.
- [ ] Hapus expense → total terpakai dan sisa budget ter-update.
- [ ] Format mata uang IDR benar (pemisah ribuan, tanpa desimal aneh).
- [ ] Member hanya bisa melihat, tidak bisa menambah, mengedit, atau menghapus.
- [ ] Anggota Pending tidak muncul sebagai pilihan pembayar atau anggota split.

### 5.3 Checklist

- [ ] Owner/Co-organizer: tambah tugas dengan due date sebelum, selama, dan sesudah trip → kategori otomatis Pre-trip / During / Post-trip.
- [ ] Tandai selesai → progres ter-update.
- [ ] **Member** membuat tugas untuk dirinya sendiri → **berhasil** (sebelum rilis ini selalu ditolak).
- [ ] Member mencoba membuat tugas untuk orang lain, atau mengedit tugas orang lain → ditolak atau tombolnya tidak ada.
- [ ] Member bisa mencentang dan mengedit tugas yang di-assign ke dirinya.

### 5.4 Packing

- [ ] Owner/Co-organizer: tambah item (kategori, jumlah, di-assign ke anggota), tandai packed, hapus.
- [ ] **Member** menambah item untuk dirinya sendiri → **berhasil** (baru di rilis ini).
- [ ] Member tidak bisa menambah item untuk orang lain atau tanpa assignee.
- [ ] Trip Publik: daftar packing terlihat oleh anonim, tapi tidak bisa diubah.

---

## 6. Fitur v2 lainnya — P1

### 6.1 AI planner (`/` dan `/ai-builder`)

- [ ] Ketik prompt di home (mis. "5 days Osaka, food, 4 friends") lalu tekan **Plan it** → masuk ke AI builder dan draft itinerary muncul.
- [ ] Lanjutkan percakapan (mis. "tambahkan 1 hari di Kyoto") → draft ter-update tanpa menghapus isi sebelumnya.
- [ ] Edit langsung nama stop, jam, dan biaya per orang → tersimpan di draft.
- [ ] Simpan draft → trip baru dibuat dengan itinerary lengkap dan langsung terbuka di halaman detail.
- [ ] Belum login lalu menekan Plan it → diarahkan ke login, dan setelah login prompt tetap ada (`?q=`).
- [ ] Kirim banyak permintaan beruntun (lebih dari 20 per jam) → pesan error yang ramah, bukan layar macet.
- [ ] Kalau API key AI tidak diset → pesan bahwa planner belum tersedia (503), bukan error mentah.

### 6.2 Explore

- [ ] Pencarian "Search trips…" berdasarkan judul, destinasi, dan tag berfungsi.
- [ ] Hanya trip publik yang tidak dihapus atau dibatalkan yang tampil.
- [ ] "Template copied" (duplikat dari Explore) berfungsi.

### 6.3 Buddies dan pesan

- [ ] `/buddies` menampilkan user yang pernah satu trip (sama-sama ACCEPTED), lengkap dengan status online/terakhir aktif.
- [ ] Mulai percakapan dengan buddy → pesan terkirim dan muncul di sisi penerima dalam ±5 detik (polling).
- [ ] Badge jumlah pesan belum dibaca di navigasi bertambah, lalu berkurang setelah percakapan dibuka.
- [ ] Tidak bisa memulai percakapan dengan user yang bukan buddy.
- [ ] Pesan panjang dan emoji tampil rapi. Kirim pesan kosong → tidak terkirim.

### 6.4 Profil dan onboarding

- [ ] Edit nama, lokasi, bio, dan minat (maksimal 6, duplikat diabaikan) → toast "Profile updated".
- [ ] Ganti foto profil → tampil di navigasi dan avatar di seluruh aplikasi.
- [ ] Onboarding (`/onboarding`) bisa diselesaikan dan berakhir di home.

---

## 7. Lintas fitur — P1

### 7.1 Responsif / mobile

Cek di iPhone, Android, dan DevTools (lebar 375 px, 768 px, 1280 px).

- [ ] v2: navigasi mobile, semua tab trip detail (budget, packing, checklist, travelers, reviews), AI builder, dan pesan bisa dipakai tanpa scroll horizontal.
- [ ] Modal form (trip, expense, itinerary, checklist, packing, member) muat di layar kecil, dan tombol simpannya bisa dijangkau tanpa tertutup keyboard.
- [ ] v1: halaman manage trip tetap bisa dipakai di mobile (regresi).

### 7.2 Umum

- [ ] Halaman tidak dikenal → halaman 404 yang rapi (v1 dan v2).
- [ ] Koneksi lambat (DevTools → Slow 3G): ada indikator loading, dan tombol submit tidak bisa ditekan dua kali sampai membuat data ganda.
- [ ] Semua aksi hapus menampilkan dialog konfirmasi.
- [ ] Toast sukses/gagal muncul di setiap aksi utama, dan tidak menumpuk berlebihan.
- [ ] Console browser bersih dari error merah di alur utama.
- [ ] Teks UI konsisten (tidak tersisa teks placeholder dari Figma).

### 7.3 Email

Untuk setiap email di bawah: diterima (cek juga folder spam), nama penerima benar, **link mengarah ke `https://jelajah.raya.bio/...` dan berfungsi**, dan tampilan HTML-nya rapi di Gmail web dan mobile.

- [ ] Welcome (register biasa dan Google)
- [ ] Reset password
- [ ] Set password (undangan user baru) dan kirim ulang set password
- [ ] Added to trip (user lama)
- [ ] Join request (ke Owner)
- [ ] Membership accepted / declined / blocked

---

## 8. Setelah rilis — P0

- [ ] Smoke test cepat di produksi: login, buka trip, tambah satu expense, logout (v1 dan v2).
- [ ] Pantau log Render backend selama 30 menit pertama: tidak ada lonjakan 500 atau 403 yang tidak wajar. Kalau 403 di route members naik tajam, bisa jadi ada UI v1 yang masih memanggil route itu tanpa hak akses.
- [ ] Rencana rollback siap: revert merge commit di `main` lalu redeploy. Rilis ini tidak membawa migrasi database, jadi revert aman. Untuk v2 cukup suspend service `jelajah-frontend-v2`.

---

## Catatan hasil uji

| Tanggal | Penguji | Lingkungan | Bagian | Hasil | Issue/Catatan |
|---|---|---|---|---|---|
| | | | | | |

**Keputusan rilis:** ☐ Go  ☐ No-go — alasan:
