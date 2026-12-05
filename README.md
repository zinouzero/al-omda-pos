# Al Omda POS

Generic, offline-first Windows restaurant POS designed to be branded by the distributor before delivery to each restaurant.

## Scope
- Cash sales only.
- Product categories and products with optional images and editable prices.
- Current order/cart with quantity editing, line removal and sale confirmation.
- Daily cash session: opening cash, expenses, closing count and variance.
- Separate report tabs for financial overview, products sold, cash sessions and sales archive.
- Arabic (RTL) and English (LTR).
- Local SQLite database, ZIP backup and restore including product images.
- Thermal receipt preview and printing for completed sales (58 mm / 80 mm layouts, selected by the Windows printer driver where available).
- Receipt reprint for the last completed sale or any selected sale in the archive.
- Cashier PIN stored using salted PBKDF2; legacy prototype PIN hashes are upgraded after successful login.
- Critical cash operations recorded in an audit log and cash movement ledger.
- Customer-facing settings do not expose restaurant name or logo changes; the distributor prepares branding before delivery.
- No inventory, stock, suppliers, purchasing, online services or electronic payments.

## Development
Python 3.11+ is recommended.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app.main
```

Default first-run cashier PIN: `1234`. Change it immediately in Settings.

The database and managed product images are stored in the user's local application data directory, outside the source tree. Use the ZIP backup option regularly to preserve both.

## Status
The application is still under development. GitHub Actions runs database tests, syntax checks, and a Windows packaging workflow. A successful package build is not a substitute for hands-on testing on the restaurant's target PC; do not use it for live cash handling until that acceptance test is completed.
