# CLAUDE.md

## Project Overview

Predisats — Telegram bot for paid predictions using satoshis (Bitcoin via Lightning Network).
Users bet sats on event outcomes; winners share the prize pool proportionally minus commission.

## Commands

```bash
# Setup
python3.11 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env  # Fill in values

# Database (separate DB from other projects)
createdb predisats_db
python scripts/init_db.py
python scripts/add_admin.py <TELEGRAM_ID>

# Run
python bot/main.py
```

## Architecture

```
bot/handlers/       → Telegram command/callback handlers
  admin/            → Admin-only handlers (create_event, manage_events)
services/           → Business logic (event_service, bet_service, payout_service)
infrastructure/     → External integrations
  lnbits/           → LNbits REST client
models/             → SQLAlchemy models (PostgreSQL)
config/             → settings.py (pydantic-settings) + constants.py
monitoring/         → APScheduler job for payment polling
scripts/            → DB init and admin setup
```

## Key Flows

**Place a bet:**
1. User browses `/events` → selects event → selects option → confirms
2. Bot generates LNbits invoice and shows bolt11 to user
3. `payment_monitor` polls every 30s → confirms payment → notifies user

**Resolve event (admin):**
1. Admin closes event via `/adminevents` (stops new bets)
2. Admin selects winning option
3. `payout_service.resolve_event()` marks bets won/lost, creates Payout records
4. Winners notified automatically; they use `/claim` to collect

**Claim prize:**
1. Winner sends `/claim`
2. Bot shows pending payout amount
3. User pastes bolt11 invoice for exact payout amount
4. Bot validates amount via LNbits decode, pays via admin key

## Payout Math

```
total_pool = sum(all paid bets)
commission = total_pool * commission_pct / 100
prize_pool = total_pool - commission
winner_payout = prize_pool * (bet_sats / total_winning_sats)
```
If no one bet on winning option → entire pool stays with house (no Payouts created).

## Database Tables

- `users` — telegram_id, stats (total_bets, total_wins, total_sats_won)
- `events` — title, description, bet_amount_sats, commission_pct, status, winning_option_id
- `options` — event_id, title, total_bets_count, total_sats
- `bets` — user_id, event_id, option_id, payment_hash, status
- `payouts` — bet_id, user_id, amount_sats, status, payment_request, payment_hash

## Event Statuses

`open` → `closed` → `resolved` | `cancelled`

## Bet Statuses

`pending` → `paid` → `won` | `lost` | `refunded` | `expired`

## Admin Commands

- `/newevent` — wizard to create a new event
- `/adminevents` — panel: view, close, set result, cancel events
