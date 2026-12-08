# Design

The app should look like an internal tool people use every day: calm, dense enough to be useful, easy to scan.

## Colour tokens

Dark mode follows the system setting with `prefers-color-scheme`. No toggle.

| Token | Light | Dark | Use |
|---|---|---|---|
| --bg | #FAFAF9 | #141618 | Page background |
| --surface | #F0F0ED | #1E2124 | Navigation, table header, subtle sections |
| --text | #1B1D1F | #ECEDEE | Main text |
| --text-muted | #53575C | #A7ADB3 | Labels, helper text |
| --divider | #E2E2DE | #2D3135 | Decorative lines only |
| --control-border | #767A80 | #747B83 | Input and button borders |
| --accent | #0B6B66 | #4DB8AE | Primary actions, active navigation, main chart series |
| --on-accent | #FFFFFF | #0C1F1D | Text on accent |
| --danger | #B3261E | #F2877F | Stockout risk, errors |
| --warning | #855000 | #E5AE55 | Low stock, overstock |
