# RubyCloud EntryPanel

A Flask-based admin starter panel for a Pterodactyl installation.

## Files
- `install.sh`: Ubuntu installer
- `app.py`: Flask backend
- `templates/`: login and dashboard pages
- `banner.txt`: terminal banner

## Install
Upload all files to the `main` branch of:
https://github.com/supportrubycloud-cmd/EntryPanel

Then run on an Ubuntu VPS:

```bash
curl -fsSL https://raw.githubusercontent.com/supportrubycloud-cmd/EntryPanel/main/install.sh -o /tmp/install.sh && sudo bash /tmp/install.sh
```

The installer asks for an admin username/password and optional Pterodactyl Application API credentials.

## Important
This is a starter admin panel, not a complete customer hosting/billing platform. It currently supports admin login, listing Pterodactyl servers, and creating servers. Configure HTTPS before exposing it publicly. Do not commit `.env` or API keys to GitHub.
