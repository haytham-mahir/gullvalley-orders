# Gull Valley Greenhouses — Orders Portal

**Open the portal: https://orders.gullvalley.ca**

A login-protected, interactive dashboard of every order placed through the Gull Valley
Order Form on Jotform. New orders are pulled in automatically.

## Live sync

- Every 5 minutes, a GitHub Action (`.github/workflows/sync.yml` running `sync.py`) checks the Jotform
  order forms for new or edited orders and adds them to the portal.
- Orders are **kept permanently**, even if they are later deleted from Jotform (for example, to stay
  under the plan's submission limit).
- Forms synced: `263346774852266` (current form, live on gullvalley.ca) and `250756355108256` (previous form).
- To pull new orders right away, go to **Actions → Sync Jotform orders → Run workflow**.

Jotform API keys are stored as encrypted repository secrets (`JOTFORM_KEY_NEW`, `JOTFORM_KEY_OLD`).
They are never written to any file.

## Order status (team labels)

Every order can be marked **Pending**, **Done** or **Cancelled** (unmarked orders show as **New**), from the
status dropdown in the Orders table or the buttons in an order's detail panel, with an optional note.
Everyone who signs in sees the same labels, plus who changed each one and when. Labels refresh every minute.

- Labels are stored in `status.json`, encrypted to the portal's public key like the orders.
- Saving labels uses a GitHub fine-grained token (this repo only, Contents: read and write). An admin pastes it
  once under **Team settings**, and it is stored encrypted in `writer.json`. Replace it there when it expires.

## Security

The repository is public, but no readable customer data is ever stored in it.

- Each batch of orders (`c0000.json`, `data/*.json`) is encrypted with **AES-256-GCM**, using a key agreed
  with the portal's **public key (ECDH P-256 + HKDF-SHA256)**. The sync job only has the public key, so it
  can add orders but can never read them.
- The matching private key (`keys.json`) is itself encrypted with your password
  (**PBKDF2-SHA256, 600,000 iterations**). It is only unlocked in your browser after you sign in.
- `data/seen.json` only holds one-way fingerprints of which orders have already been synced.
- Search engines are asked not to index the portal.

Keep the password private. Anyone who has it can read the orders.

## What's in the portal

- Totals for orders, customers, large bags and bulk pounds
- Charts of orders over time, pickup locations and top products (click a bar to filter)
- Orders, Customers and Products tabs. Click an order to see its full details.
- Search, date range, location, customer-type and product filters, plus **Download CSV**
- The page refreshes itself every 5 minutes while it's open
