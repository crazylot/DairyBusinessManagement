# 🥛 Dairy Bill: Billing & Customer Khata

A mobile-first, installable (PWA) billing app for a small dairy business. Type a bill in Hinglish, check it, save it, and share the PDF on WhatsApp in about 30 seconds.

```
XYZ
Mava 20kg 250 rate
Paneer 10kg 100 rate
Dahi 30kg 100 rate
Ghee 5kg 800 rate
9000 Jama
```
→ Bill ₹13,000 · Jama ₹9,000 · **Baaki ₹4,000** → bilingual PDF → WhatsApp.

---

## Contents
1. [Features](#features)
2. [Architecture](#architecture)
3. [Database design & accounting rules](#database-design--accounting-rules)
4. [Business decisions (defaults)](#business-decisions-defaults)
5. [Local setup](#local-setup)
6. [Running tests](#running-tests)
7. [Deployment (Supabase + Render + Vercel)](#deployment)
8. [Daily use guide for the owner](#daily-use-guide-for-the-owner)
9. [Backups & security](#backups--security)
10. [Extending the app](#extending-the-app)

---

## Features

| Module | What it does |
|---|---|
| **Home** | Today's sales, today's Jama, total baaki, monthly sales, pending customers, recent bills. Big **New Bill** and **Jama** buttons. |
| **Smart billing** | Hindi/English/Hinglish text → parsed bill → **confirmation screen where every field is editable** → save. Never auto-saves. |
| **Customers** | Add / edit / search / deactivate, opening balance (old udhaar), special rates, full khata with running balance, call & WhatsApp reminder. |
| **Products** | Catalogue with English + Hindi names, aliases (mava/mawa/khoya/खोया), unit, default rate, on/off. Add products without touching code. |
| **Jama** | Record payments independently of bills; partial, multiple and advance payments; cancel wrong entries (a reversal entry is added). |
| **Invoices** | A5 PDF in English + Hindi (Noto Sans Devanagari, correctly shaped), logo, previous balance, Jama, balance due. Cancelling a bill voids it and keeps the record. |
| **WhatsApp** | Native Android share sheet with the PDF attached and a pre-filled message; falls back to download + `wa.me` link. |
| **Reports** | Daily / weekly / monthly sales, customer-wise sales, customer-wise baaki, product-wise sales, Jama collection. Excel & CSV export. |
| **Settings** | Business name/address/logo/bill prefix, products, change password, staff logins. |

### What the parser understands

| You type | Understood as |
|---|---|
| `Mava 20kg 250 rate` · `Mava 20 kilo @250` · `mava 20 x 250` · `mava 20kg 250/kg` · `mava 20kg ₹250` · `mava rate 250 20 kg` · `mava 20 250` | Mava, 20 kg, ₹250 |
| `खोया २० किलो २५० रेट` | Mava, 20 kg, ₹250 (Devanagari digits and words) |
| `mava 20kg = 5000` | rate worked out as ₹250 |
| `mawa 500 gram` · `doodh 750 ml` | 0.5 kg · 0.75 L (converted to the product's unit) |
| `panner 2kg` | Paneer (typo match, **flagged for you to check**) |
| `9000 Jama` · `jama 9,000` · `जमा 9000` · `payment received 9000` · `9000 upi se mila` | Jama ₹9,000 (mode UPI where mentioned) |
| `XYZ - Mava 20 kilo @250 / Paneer 10 kilo @100 / 9000 Jama` | everything on one line |
| `Customer: Sharma ji` / `ग्राहक: शर्मा जी` | customer "Sharma" (fuzzy-matched to your customer list) |

Rate priority: **typed rate → customer's special rate → product default rate.** Anything not understood is listed as a warning on the confirmation screen.

---

## Architecture

```
┌──────────────────────────┐   HTTPS + JWT    ┌────────────────────────────┐   SQL   ┌──────────────────────┐
│ Next.js 15 PWA (Vercel)  │ ───────────────▶ │ FastAPI (Render, Docker)   │ ──────▶ │ PostgreSQL (Supabase)│
│ React · TS · Tailwind    │                  │ Pydantic · SQLAlchemy 2    │         │ NUMERIC money        │
│ shadcn-style components  │ ◀─────────────── │ Alembic · fpdf2+HarfBuzz   │         │ Alembic migrations   │
│ Service worker, manifest │   JSON / PDF     │ Rule-based Hinglish parser │         └──────────────────────┘
└──────────────────────────┘                  └────────────────────────────┘
```

```
backend/
  app/
    main.py            FastAPI app, CORS, error handlers, /api/health
    config.py          settings from env (.env)
    models.py          SQLAlchemy models (all money NUMERIC)
    schemas.py         Pydantic request/response models
    money.py           Decimal helpers, ₹ Indian formatting, financial year
    security.py        bcrypt + JWT          deps.py   auth dependencies
    audit.py           audit log helper      seed.py   first-run data      cli.py  admin CLI
    services/
      parser.py        deterministic Hinglish parser (pure, no DB)
      billing.py       preview, rate resolution, create/cancel invoice, numbering, WhatsApp text
      ledger.py        balances, payments, voids, running ledger
      pdf.py           bilingual A5 invoice PDF
      reports.py       reports + CSV/XLSX export
    routers/           auth, settings, products, customers, invoices, payments, reports
    assets/fonts/      Noto Sans + Noto Sans Devanagari (SIL OFL)
  alembic/             migrations
  tests/               pytest suite (57 tests)
frontend/
  src/app/(app)/       page.tsx (home), bill/new, invoices, customers, payments, reports, settings
  src/app/login/
  src/components/      AppShell (nav), CustomerPicker, PaymentSheet, ShareButtons, ui/ primitives
  src/lib/             api client, exact paise math (BigInt), hooks (share/PDF)
  public/              manifest, service worker, icons
```

### Where I changed the suggested stack

| Suggested | Used | Why |
|---|---|---|
| ReportLab | **fpdf2 + uharfbuzz** | ReportLab does not shape Devanagari: conjuncts (क्ख in मक्खन) and pre-base matras (ि in बिल) render broken. fpdf2's HarfBuzz shaping renders Hindi correctly and needs no system libraries. |
| Supabase Auth | **Built-in JWT auth (bcrypt)** | One owner login plus optional staff. Fewer moving parts, works with any PostgreSQL, no second dashboard. Supabase is still used as the database. Switching to Supabase Auth later only changes `deps.get_current_user`. |
| shadcn CLI | **shadcn-style components written in `components/ui`** | Same cva + tailwind-merge pattern, no interactive CLI step, fewer dependencies. |

Local development and the test suite can run on **SQLite** (no install needed). Production uses **PostgreSQL**. CI runs the migrations and the full test suite against PostgreSQL 16.

---

## Database design & accounting rules

```
users ─┐ (created_by, audit)
       │
business_settings (1 row: profile, logo, invoice counter)

customers 1───* customer_product_rates *───1 products
    │
    ├──* invoices 1───* invoice_items *───(0..1) products
    │        │
    ├──* payments ──(0..1)── invoices      (Jama taken with a bill)
    │
    └──* ledger_entries ──(0..1) invoices / payments
audit_logs (who did what, when, with details)
```

* Money is `NUMERIC(14,2)`, quantities `NUMERIC(12,3)`. **No floats anywhere**: Python `Decimal` on the server, integer paise (`BigInt`) for the live preview in the browser. The server always recomputes every amount and never trusts client totals.
* Rounding: line amount = qty × rate, **half-up to the paisa**.

**Ledger rules (append-only)**

| Event | Ledger entry |
|---|---|
| Bill saved | `invoice` **debit** = bill total |
| Jama (with a bill or separately) | `payment` **credit** |
| Bill cancelled | invoice row kept (`status=cancelled`) + `invoice_reversal` **credit** |
| Jama cancelled | payment row kept (`status=void`) + `payment_reversal` **debit** |
| New customer with old udhaar | `opening_balance` debit (or credit for an advance) |

`Outstanding = Σ debit − Σ credit`. A negative value is shown as **Advance**. A DB check constraint forces each row to be exactly one of debit or credit. Bills store a snapshot (previous balance, Jama, balance after) for printing, but the ledger is always the source of truth.

**Consistency & duplicates**
* Each bill or Jama is one DB transaction. The customer row is locked (`SELECT … FOR UPDATE`) so two phones can't corrupt a balance.
* Invoice numbers come from a locked counter: `INV/26-27/0001`, gapless and reset every financial year (April).
* Every save carries a client-generated **idempotency key** (unique in DB). A double tap or network retry returns the original record instead of creating a second one.
* Before saving, the app warns if the same customer got a bill with the same total in the last 10 minutes.

---

## Business decisions (defaults)

These were chosen as sensible defaults and are easy to change:

1. **Running account (khata)**: Jama reduces the customer's total baaki; it is not tied to a specific bill.
2. **Typed rates are remembered** as the customer's special rate (checkbox on the confirm screen, on by default).
3. **Cancelling a bill does not cancel the Jama taken with it**: the cash was really received, so it stays as advance until you cancel that Jama separately.
4. **Bill dates** can be today or earlier, not in the future.
5. **Indian financial-year numbering**, prefix editable in Settings.
6. **Staff users** can bill, take Jama and view reports. Only the **owner** can edit business details and create logins.
7. **Starting product rates** (Mava ₹280/kg, Paneer ₹320/kg, Dahi ₹70/kg, Ghee ₹600/kg, Milk ₹60/L, Cream ₹300/kg, Butter ₹500/kg) are placeholders. Set your real rates in Settings → Products.

---

## Local setup

### Option A: without Docker (Windows / Mac / Linux)

Requires Python 3.11+ and Node 20+.

**Backend**
```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate            # Mac/Linux: source .venv/bin/activate
pip install -r requirements-dev.txt
copy .env.example .env            # Mac/Linux: cp .env.example .env
# edit .env: set ADMIN_PASSWORD (and DATABASE_URL if you use PostgreSQL)
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```
API docs: http://localhost:8000/docs

**Frontend** (new terminal)
```powershell
cd frontend
npm install
copy .env.example .env.local
npm run dev
```
Open http://localhost:3000 and log in with `ADMIN_USERNAME` / `ADMIN_PASSWORD`.

### Option B: Docker (PostgreSQL included)
```powershell
docker compose up --build
```
App on http://localhost:3000, API on http://localhost:8000. Default login is `admin` / `admin123`; override with `ADMIN_PASSWORD` in your shell or a `.env` next to `docker-compose.yml`, and change it after the first login.

### Admin CLI
```powershell
python -m app.cli create-user ramesh --role staff --name "Ramesh"
python -m app.cli reset-password admin
```

---

## Running tests

```powershell
cd backend
pytest -q                                   # SQLite, ~20s
$env:TEST_DATABASE_URL="postgresql+psycopg://dairy:dairy@localhost:5432/dairy_test"; pytest -q   # PostgreSQL
```

Coverage of the required scenarios:

| # | Requirement | Test |
|---|---|---|
| 1 | Create customer | `test_create_customer`, `test_customer_opening_balance_and_deactivate` |
| 2 | Add product | `test_add_product` (and the parser picks it up immediately) |
| 3, 4 | Generate invoice, item totals | `test_xyz_scenario`, `test_server_recomputes_amounts_with_decimals` |
| 5, 6 | Partial and multiple Jama | `test_partial_and_multiple_payments` |
| 7 | Outstanding balance | `test_xyz_scenario` (13,000 − 9,000 = **4,000**, then − 2,000 = **2,000**) |
| 8 | Customer-specific rates | `test_customer_specific_rates`, `test_remember_rates_from_bill` |
| 9 | Overpayment | `test_overpayment_becomes_advance` |
| 10 | Cancellation | `test_invoice_cancellation`, `test_void_payment` |
| 11 | Hinglish parsing | `tests/test_parser.py` (40+ cases incl. Devanagari, typos, units, one-line input) |
| 12 | Hindi + English PDF | `test_pdf_has_english_and_hindi`, `test_cancelled_pdf_and_long_bill` |
| + | Duplicates, numbering, auth, reports/exports, dashboard, audit log | see `tests/test_billing_flow.py` |

---

## Deployment

### 1. Database: Supabase
1. Create a project at supabase.com and pick the **Mumbai (ap-south-1)** region.
2. Go to *Project Settings → Database → Connection string → URI* and use the **Session pooler** string (port 5432).
3. Paste it as `DATABASE_URL` in step 2. You don't need to convert it: `postgres://` and `postgresql://` URLs are converted to the psycopg driver automatically.

Tables are created by Alembic on every backend start (`alembic upgrade head` in the Dockerfile). The migration is idempotent.

### 2. Backend: Render
1. Push this repo to GitHub.
2. In Render, choose **New → Blueprint** and select the repo. It reads `render.yaml`, which builds `backend/Dockerfile`.
3. Set the environment variables:
   * `DATABASE_URL`: the Supabase string
   * `CORS_ORIGINS`: your Vercel URL, e.g. `https://dairy-bill.vercel.app`
   * `ADMIN_PASSWORD`: first owner password (change it in the app afterwards)
   * `SECRET_KEY` is generated by Render automatically
4. Check `https://<service>.onrender.com/api/health` returns `{"status":"ok"}`.

> Render's free plan sleeps after inactivity (the first request then takes about 30–50 s). For a business tool, use the **Starter** plan.

### 3. Frontend: Vercel
1. In Vercel, choose **New Project** and import the repo with **Root Directory = `frontend`**.
2. Add the environment variable `NEXT_PUBLIC_API_URL=https://<service>.onrender.com`.
3. Deploy, then put the Vercel URL into the backend's `CORS_ORIGINS`.

### 4. Install on the Android phone
Open the Vercel URL in **Chrome**, tap **⋮ → Add to Home screen / Install app**. It opens full-screen like a normal app, with shortcuts for *New Bill* and *Jama* on a long-press of the icon.

---

## Daily use guide for the owner

**Make a bill (≈30 seconds)**
1. Tap the big **+ New Bill** button.
2. Type the customer name on the first line, then one item per line, e.g. `Paneer 10kg 320`. Add `5000 jama` if money was received.
3. Tap **Check Bill**. Check the customer, quantities and rates (yellow means please check). Change anything by tapping it.
4. Tap **Save Bill**, then **Share on WhatsApp** and choose the customer's chat.

**Money received later**: tap **Jama**, search the customer, type the amount, then **Save Jama**.

**See someone's hisaab**: go to **Customers**, tap the name. The big number is their baaki, and the list below is every bill and Jama with the running balance.

**A mistake?**
* Wrong bill: open the bill, tap **Cancel this bill**, then make a new one.
* Wrong Jama: open the customer, tap that Jama entry, then **Cancel Jama**.

Nothing is ever deleted; every change is recorded.

---

## Backups & security

* **Backups**: Supabase takes automatic daily backups (Pro plan adds point-in-time recovery). For an extra copy you control, run `scripts/backup.sh` (uses `pg_dump`) from any machine or a scheduled job. You can also export any report to Excel from the Reports screen.
* **Passwords**: bcrypt (cost 12). Logins are blocked for 15 minutes after 10 wrong tries from the same IP.
* **API**: every endpoint except login and health requires a JWT. Owner-only actions are checked on the server.
* **Secrets** come only from environment variables. The app refuses to start in production with the default `SECRET_KEY`.
* **Validation**: Pydantic on every input. DB constraints (positive quantities and amounts, one-sided ledger rows, unique idempotency keys, foreign keys) back it up.
* **Audit log**: logins, creates, updates, cancellations, voids and rate changes are written to `audit_logs` with user, time and details, in the same transaction as the change.
* **Financial data is never cached** by the service worker; only static assets and page shells are.

---

## Extending the app

* **AI parser (optional)**: `services/billing.preview()` calls `parse_bill()`. Add an LLM-based parser that returns the same `ParseResult` and fall back to it only when the rule-based parser leaves warnings. The confirmation screen stays mandatory either way.
* **WhatsApp Business Cloud API**: add `services/whatsapp.py` that uploads the PDF from `render_invoice_pdf()` and sends a template message; trigger it from `create_invoice`.
* **Inventory / suppliers / stock**: add `suppliers`, `purchases` and `stock_movements` tables. `invoice_items.product_id` already links sales to products for stock deduction.
* **Automatic reminders**: `ledger.customer_totals()` gives every balance; a daily cron can message customers whose baaki is older than N days.
* **Multiple employees**: `users.role` and `created_by_id` on bills, payments and ledger rows already exist.
