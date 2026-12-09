# Menjalankan Jelajah secara lokal

Panduan ini menjalankan backend dan frontend aktif Jelajah V2. Frontend V1 tidak diperlukan.

## Prasyarat

- Python 3.10 atau lebih baru
- Node.js 22 atau lebih baru dan npm

SQLite digunakan secara default untuk pengembangan lokal, jadi PostgreSQL dan Docker tidak wajib.

## 1. Siapkan backend

Dari root repository, buat virtual environment dan pasang dependensi:

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Buat `backend/.env` jika belum ada, lalu isi konfigurasi lokal berikut. Jangan mengganti file yang sudah berisi konfigurasi pribadi tanpa menyimpan nilainya terlebih dahulu.

```dotenv
DEBUG=True
SECRET_KEY=local-development-key
ALLOWED_HOSTS=localhost,127.0.0.1
CORS_ALLOWED_ORIGINS=http://localhost:5174
CSRF_TRUSTED_ORIGINS=http://localhost:5174
FRONTEND_URL=http://localhost:5174
DEFAULT_FROM_EMAIL=noreply@example.com
```

AI planner memerlukan API key provider. Tambahkan provider yang tersedia jika ingin memakai fitur AI:

```dotenv
AI_PROVIDER=gemini
GEMINI_API_KEY=your-api-key
```

Provider alternatif dan modelnya dapat diatur melalui `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, dan variabel model terkait. Tanpa API key, aplikasi tetap dapat dijalankan, tetapi endpoint AI planner tidak tersedia.

Jalankan migrasi dan server dari direktori `backend/`, dengan virtual environment masih aktif:

```bash
python manage.py migrate
python manage.py runserver
```

Backend tersedia di `http://127.0.0.1:8000`.

## 2. Siapkan frontend V2

Buka terminal kedua dari root repository. Buat `frontend-v2/.env` jika belum ada:

```dotenv
VITE_BACKEND_URL=http://127.0.0.1:8000/api
```

`VITE_GOOGLE_CLIENT_ID` bersifat opsional; isi jika ingin mengaktifkan Google sign-in lokal.

Pasang dependensi dan jalankan Vite:

```bash
cd frontend-v2
npm ci
npm run dev -- --host 0.0.0.0 --port 5174
```

Buka `http://localhost:5174`.

## Menghentikan aplikasi

Tekan `Ctrl+C` pada kedua terminal. Untuk menonaktifkan virtual environment backend, jalankan `deactivate`.
