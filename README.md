# PROBE X ⚡

Telegram bot for public web search and basic technical checks of public domains and URLs.

## Features
- Public web search and public news-topic search
- DNS resolution for public domains
- Basic HTTP/HTTPS response inspection
- User profile, query history, and admin statistics
- SQLite storage

## Safety boundaries
This project is not a people-finder. It does not search for private phone numbers, home addresses, closed accounts, passwords, or other non-public personal data. It does not perform face recognition, account deanonymization, spam, or mass calling.

The URL checker validates that resolved IPs are globally routable and does not automatically follow redirects. Do not remove these protections.

## Run locally
1. Install Python 3.11+.
2. Run `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and fill in your bot token.
4. Run `python main.py`.

Never commit `.env` or a real bot token.

## Environment
- `BOT_TOKEN`: token from BotFather (required; set as a secret).
- `ADMIN_IDS`: comma-separated Telegram numeric IDs.
- `DB_PATH`: SQLite file path (default: `probe_x.sqlite3`).

## Hosting
Use a persistent-volume host for SQLite durability. A free host that sleeps or wipes local storage may lose history or stop polling. Set secrets in the host dashboard, not in GitHub.
