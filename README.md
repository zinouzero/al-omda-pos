# Al Omda POS

Offline-first Windows point-of-sale application for Al Omda Shawarma.

## Scope
- Cash sales only.
- Product categories and products with optional images and editable prices.
- Current order/cart with quantity editing, line removal and sale confirmation.
- Daily cash session: opening cash, expenses, closing count and variance.
- Daily, weekly, monthly and yearly reports with archived sessions.
- Arabic (RTL) and English (LTR).
- Local SQLite database, backup and restore.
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

The database is stored in the user's local application data directory, outside the source tree. Back it up regularly.

## Status
The initial implementation is under development. A Windows executable must be built and tested on Windows before distribution.
