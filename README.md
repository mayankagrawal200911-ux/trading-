# trading-# Intraday Forecast

Estimates a share's price 2 and 5 minutes ahead using Angel One 1-minute data.
It only reads prices and does not place orders.

## Files
- intraday_forecast.py: website and forecasting
- angel_forecast.py: Angel One connection

## Run
    python angel_forecast.py
Then open port 8000 (Codespaces) or http://localhost:8000 (your own device).

## Warning
These are statistical estimates, not financial advice.
Never put your API key, PIN or TOTP secret in this repository.
