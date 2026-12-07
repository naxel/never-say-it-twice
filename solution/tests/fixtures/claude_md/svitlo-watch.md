# svitlo-watch

Polls an outage-schedule API and sends a Telegram message when it changes.

## Decisions
- Alert once after 3 failed API calls in a row.
- Messages are in Ukrainian.
