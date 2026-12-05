# Al Omda POS — Design System

## Direction
A calm, modern dark point-of-sale interface inspired by the user's supplied restaurant POS reference: compact navigation, product/category browsing in the main area, and a persistent current-order panel.

## Visual principles
- Simple enough for a first-time cashier to understand without training.
- Prioritize legibility, large click/touch targets, and clear financial figures.
- Avoid decorative clutter, excessive gradients, and unnecessary animation.
- Keep the order panel visible while browsing products.

## Proposed palette
| Token | Color | Usage |
|---|---|---|
| app-bg | #191A1E | Main application background |
| surface | #292A2F | Cards, panels, navigation |
| accent | #F28C28 | Primary actions and selected category |
| text-primary | #F3F3F3 | Main text and totals |
| text-muted | #A7A9AE | Secondary labels |
| success | #29B879 | Positive status and sales indicators |
| danger | #E45B61 | Expenses, errors, shortages |
| info | #3998E8 | Informational status |

Use semantic color with text/icon labels as well; never rely on color alone to communicate status.

## Typography and numbers
- Use the Windows-friendly Segoe UI stack with clear Arabic fallback and readable weights.
- Keep monetary values and quantities consistently formatted with tabular-looking numerals.
- Use tabular numerals for money and quantities.
- Display currency explicitly as DA.
- Keep amounts high-contrast and visually distinct from labels.

## Layout
- Desktop-first, designed to work at 1366×768 and larger.
- Small left navigation rail.
- Main area for categories and product cards.
- Persistent order/cart panel on the opposite side.
- Product cards use consistent image ratios and clear names/prices.
- Large primary action for confirming a sale.

## Motion
- Subtle transitions only; typical duration 150–220 ms.
- Small fade/slide transitions between views.
- Clear pressed/hover feedback for buttons.
- Brief add-to-order feedback.
- Non-blocking success/error notifications.
- Respect reduced-motion preferences; no animation may delay checkout.

## Localization
- Arabic is RTL; English is LTR.
- Direction must change layout, alignment, navigation, and order panel placement appropriately.
- All UI labels, validation messages, dialogs, reports, and notifications must be translated.
- Product names remain user-entered data and do not change when the interface language changes.
- Restaurant branding is embedded by the distributor and cannot be changed by the restaurant user.

## Accessibility and usability
- Strong contrast for text and financial numbers.
- Comfortable spacing and large interactive targets.
- Keyboard navigation for common cashier actions.
- Clear empty states and confirmation for destructive actions.
- Avoid tiny icons without labels/tooltips.

## Implemented UI/UX conventions
- The POS keeps a persistent order panel, category-first navigation, and responsive product cards.
- Settings are separated into Products, Categories, Appearance, Language, and Backup & Security.
- Read-only financial tables hide numeric row headers, use consistent row heights, dark alternating surfaces, and explicit selection states.
- Session archives show both opening and closing timestamps.
- Cash dialogs keep DA outside editable numeric inputs.
- Receipt design is thermal-first: 80 mm uses a four-column item table; 58 mm uses a compact two-line item layout with quantity × unit price and line total. The receipt includes a fixed restaurant identity, transaction timestamp, subtotal, discount and final total.
- Receipt preview remains available without a printer; printing is enabled only when Windows reports a default printer. Paper width is detected from the driver when available, otherwise the saved/default fallback is disclosed.
- Thermal printing is submitted directly to the Windows default printer without a printer-selection dialog.

## Review notes
- CI verifies database logic, Qt interface smoke tests, receipt HTML content and sizing behaviour, settings navigation, and application compilation.
- Physical thermal printer output, cutter behaviour, driver-specific margins and Arabic glyph rendering still require a real 58 mm or 80 mm printer.
- This document describes implemented conventions; it does not claim a physical printer test.
