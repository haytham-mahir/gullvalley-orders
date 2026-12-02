# Gull Valley Greenhouses — Orders Portal

**Open the portal: https://haytham-mahir.github.io/gullvalley-orders/**

An interactive, login-protected dashboard of every order submitted through the
Gull Valley Order Form on Jotform (account `gullvalleygreenhouses`, form `250756355108256`).

## What's inside

- **Dashboard:** order count, customers, total large bags and bulk pounds ordered
- **Charts:** orders over time, pickup locations, and most-ordered products (click a bar to filter)
- **Orders, Customers and Products tabs:** sortable tables. Click an order to see its full details,
  including contact info, pickup location and time, every item and quantity, and customer notes
- **Filters:** search, date range (30 days / 90 days / 12 months / all), pickup location,
  business or individual, and product
- **Download CSV** of whatever is currently filtered

## Security

This repository is public, but the order data is not readable.

- `data.enc.json` is encrypted with **AES-256-GCM**. The key is derived from the username and password
  with **PBKDF2-SHA256 (600,000 iterations)**.
- The data is only decrypted inside your browser after you sign in. No password or readable customer data
  is stored in this repository.
- Your session lasts until you close the tab or click **Sign out**.
- Search engines are asked not to index the page.

Keep the password private. Anyone who has it can read the orders.

## Snapshot

This is a snapshot of the 369 active submissions as of December 1, 2026. New orders will not appear
automatically. Re-export and re-encrypt to refresh it.
