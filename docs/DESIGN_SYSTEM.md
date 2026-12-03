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
- Arabic: Cairo or IBM Plex Sans Arabic (final font licensing/availability to be checked).
- English: Inter.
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
- Product names and restaurant-provided content remain user-entered data.

## Accessibility and usability
- Strong contrast for text and financial numbers.
- Comfortable spacing and large interactive targets.
- Keyboard navigation for common cashier actions.
- Clear empty states and confirmation for destructive actions.
- Avoid tiny icons without labels/tooltips.

## Status
This is the initial design direction, not a final pixel-perfect specification. Screen mockups and usability review come next.
