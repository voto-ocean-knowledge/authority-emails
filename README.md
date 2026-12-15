# votoemail

Sends position reports for deployed VOTO platforms (gliders and sailbuoys) every 30 minutes to the Swedish and Danish authorities.

Each run of `auth_email.py`:

1. **Reads new platform emails** (`dumpmail`) from the Office365 inbox `fetch_user` over IMAP. Emails from the Sailbuoy and Alseamar (glider) senders are saved to `dumps/`, and each platform's latest position is written to `latest/<platform>.txt`.
2. **Sends the Danish report** (`sendmailDanish`): the position of every platform that reported in the last 24 hours.
3. **Sends the Swedish report** (`sendmailSwedish`): the same positions, plus each platform's make/model, WMO ID, acoustic instruments and noise description from `vessels.json`.

Platforms that haven't reported for 24 hours are treated as recovered and left out of the reports.

## Setup

Requires Python 3.

```sh
python -m venv venv
venv/bin/pip install -r requirements.txt
cp .env.example .env
```

Then fill in `.env` (see [Configuration](#configuration)).

## Running

```sh
venv/bin/python auth_email.py
```

The script can be run from any directory; all files are read and written next to `auth_email.py`.

With `dry_run=true` in `.env` (the default) the emails are printed instead of sent. Do a dry run first, check the output, then set `dry_run=false`.

To send the reports hourly, add a cron job (`crontab -e`), for example:

```cron
0,30 * * * * /path/to/votoemail/venv/bin/python /path/to/votoemail/auth_email.py >> /path/to/votoemail/auth_email.log 2>&1
```

The script exits with status 1 if any step failed.

## Configuration

All credentials and email addresses live in `.env`, which is not tracked by git. `.env.example` lists every setting with a description. In short:

| Setting | Purpose |
|---|---|
| `tenantID`, `clientID`, `clientSecret` | Azure app used to read the inbox via OAuth |
| `pass_send` | SMTP password for `send_user` |
| `fetch_user` | inbox the platform emails arrive in |
| `send_user` | account the reports are sent from |
| `swedish_recipient`, `danish_recipient` | report recipients |
| `bcc` | blind copy of both reports |
| `contact_address` | address given in the reports for questions |
| `error_recipient` | receives error emails |
| `sailbuoy_sender`, `alseamar_senders` | From headers that identify incoming platform emails (`;`-separated) |
| `dry_run` | `true` to print emails instead of sending them |

If a required setting is missing the script stops at startup, before error emails can be sent.

## Errors

If any step fails, or a platform has to be left out of a report (for example because it's missing from `vessels.json`), the traceback is emailed to `error_recipient`. The other steps still run.

## Platform and instrument details

`vessels.json` is generated from `build_vessels.py` at the start of every run, so don't edit the JSON by hand. To add a glider or change instruments, edit the tables in `build_vessels.py`:

- `SENSORS`: each acoustic instrument, defined once
- `GLIDERS`: one line per glider, with its name, WMO ID and sensor fit
- `SAILBUOYS`: sailbuoy IDs (listed as having no acoustic instruments)
- `MOORINGS`: moored instruments

## Files

| Path | Contents |
|---|---|
| `auth_email.py` | the script |
| `build_vessels.py` | platform/instrument tables, generates `vessels.json` |
| `.env` | settings and credentials (not tracked) |
| `UID.txt` | UID of the last inbox email processed (not tracked). If missing, the last 20 emails are read. |
| `dumps/` | raw copies of the platform emails |
| `latest/` | latest known position of each platform |

`dumps/` and `latest/` are created automatically if they don't exist.
