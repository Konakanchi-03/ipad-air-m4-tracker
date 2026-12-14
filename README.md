# iPad Air M4 (11") Daily Price Tracker — Zero-Credit GitHub Actions + Telegram

Checks **public RSS feeds** once a day for **11-inch Apple iPad Air (M4, 128GB & 256GB)** deals in:
- **US:** Slickdeals RSS (covers Amazon, Costco, Walmart, Best Buy, Target, B&H, etc.)
- **Germany:** mydealz.de RSS

Sends one daily digest to your **Telegram** (with `🎯` next to any deal at or below your target price).

## Setup (5 minutes)

### 1. Create a Telegram bot
1. Open Telegram, message **`@BotFather`**, send `/newbot`, and follow the prompts.
2. Copy the **bot token** (`123456789:ABC...`).
3. Open a chat with your new bot and send `/start` (required so the bot is allowed to message you).
4. Get your numeric **chat ID** by messaging **`@userinfobot`** (or opening `https://api.telegram.org/bot<YOUR_TOKEN>/getUpdates` in a browser after sending `/start`).

### 2. Upload to GitHub
1. Create a new GitHub repository (private or public).
2. Upload/push the contents of this folder, including the `.github/workflows/daily-price-check.yml` file.

### 3. Add GitHub Secrets
In your repo: **Settings → Secrets and variables → Actions → New repository secret**:
- `TELEGRAM_BOT_TOKEN` — your token from `@BotFather`
- `TELEGRAM_CHAT_ID` — your numeric Telegram chat ID

### 4. Test immediately
Go to the **Actions** tab → **Daily iPad Air M4 Price Check** → **Run workflow**. You should receive your first Telegram message within ~15 seconds.

## Schedule & Targets
- Runs daily at **16:00 UTC** (**5:00 PM CET** Germany / **8:00 AM PST** California).
- Default targets (edit in `.github/workflows/daily-price-check.yml`):
  - US: `128GB ≤ $599`, `256GB ≤ $650`
  - DE: `128GB ≤ €649`, `256GB ≤ €749`

## Stopping after 1 week
Go to **Actions** → **Daily iPad Air M4 Price Check** → `...` → **Disable workflow** (or delete the repo).

## Local dry run
```bash
python tracker.py --dry-run
```
