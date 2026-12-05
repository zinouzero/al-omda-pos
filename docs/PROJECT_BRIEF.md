# Al Omda POS — Project Brief

## Purpose
A simple, offline-first Windows point-of-sale application. Restaurant branding (name and logo) is embedded by the distributor before delivery and is not editable from customer-facing settings. The distributor can prepare a separately branded build for each restaurant.

## Product principles
- Keep the cashier workflow obvious and fast.
- Keep the number of screens small.
- Cash payments only.
- No inventory, stock tracking, purchasing, recipes, or supplier management.
- Preserve historical transaction prices and records when products are edited.
- Persist data locally and support backup and restore.
- Support Arabic (RTL) and English (LTR).

## Main areas
1. **POS / Sales:** category selection, product grid, current order, quantity changes, remove line, total, confirm sale.
2. **Expenses:** record cash outflows with amount, category, timestamp, and optional note.
3. **Reports & Archive:** daily, weekly, monthly, yearly summaries and historical day details.
4. **Settings:** products, categories, prices, product images, appearance/accent color, language, cashier PIN, database integrity check, and backup/restore. Restaurant name and logo are locked branding assets.

Login and opening/closing the cash session should be simple dialogs/workflows, not extra top-level pages.

## Cash session rules
- A cashier opens a business day/session by entering the opening cash amount.
- All sales are cash sales.
- Expected drawer cash = opening cash + confirmed cash sales - cash expenses - cash refunds.
- At closing, the cashier enters the physically counted cash.
- The application shows the difference between counted and expected cash.
- Closed sessions are archived. Corrections must be recorded as adjustments/voids with a reason; never silently erase financial history.
- Support a business-day closing after midnight: the session's business date is determined by the opened session, not only the calendar date.

## Data integrity
- A sale stores a snapshot of product name and unit price at the time of sale.
- Product edits must not rewrite old sales.
- Voided sales and refunded amounts remain auditable.
- Save each confirmed transaction durably and handle unexpected shutdown safely.
- Backups must be restorable and should be stored separately from the live database.

## Explicitly out of scope
- Stock/inventory quantities
- Supplier and purchase management
- Online services or mandatory cloud accounts
- Card, bank transfer, or electronic payment methods
- Multi-branch management

## Open technical decisions
- Desktop framework and implementation language
- Database and migration strategy
- Thermal receipt preview and Windows default-printer output (58 mm / 80 mm; physical printer acceptance test still required)
- Whether multiple cashier accounts are needed later (initial scope: one cashier login)
- Backup destination and schedule
