# JobRadar by Mastr Buildr

Nigeria-first, Telegram-first job discovery MVP.

## What this build does
- One search profile per Telegram user
- Structured onboarding with natural-language search support via an optional LLM adapter
- Modular source adapters
- Remote OK JSON feed
- We Work Remotely RSS
- Arbeitnow Job Board API
- Optional configured Greenhouse/Lever company career feeds
- Normalization + deterministic deduplication
- Deterministic match scoring (no LLM scoring)
- Conservative quality checks
- Telegram daily digest / instant-threshold alerts
- Email notification adapter
- Save / ignore / apply actions
- Source health logging
- Paystack/Stripe billing scaffolding (disabled until credentials are configured)
- SQLite local development; PostgreSQL/Supabase supported through DATABASE_URL
- Fixture-based regression tests and a synthetic matching backtest

## Deliberate exclusions
JobRadar does NOT bypass CAPTCHAs, authentication, anti-bot systems, robots restrictions, paywalls, or access controls. Jobberman and BrighterMonday currently prohibit data mining/screen scraping without permission, so their scrapers are intentionally not included. Add them only through an authorized API/feed/partnership.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
pytest -q
python -m jobradar
```

Set `TELEGRAM_BOT_TOKEN` to enable the Telegram bot. For a local API:

```bash
uvicorn jobradar.api:app --reload
```

## Environment
See `.env.example`.

## Source attribution
Remote OK and We Work Remotely links should point users back to the original job. See their current feed terms before production launch.

## Backtest
The test suite includes a synthetic dataset with expected ranking labels. Run:

```bash
pytest -q
python scripts/backtest.py
```

The backtest is a regression harness, not a claim of live-market predictive performance. Real performance must be measured after collecting anonymized user feedback and application outcomes.
