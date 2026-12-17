import smtplib
import email
import sys
import traceback
import imaplib
import json
import re
from datetime import datetime, timezone
from email.header import decode_header
from email.message import EmailMessage
from pathlib import Path
from build_vessels import vessels_to_json

import msal
from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
DUMPS_DIR = BASE_DIR / "dumps"
LATEST_DIR = BASE_DIR / "latest"
UID_FILE = BASE_DIR / "UID.txt"
for directory in (DUMPS_DIR, LATEST_DIR):
    directory.mkdir(parents=True, exist_ok=True)

vessels_to_json()
with open(BASE_DIR / "vessels.json") as f:
    vessels = json.load(f)

platform_files = LATEST_DIR.glob('*.txt')
platforms = [path.name.split('.')[0] for path in platform_files]

# Office365 credentials: OAuth app for reading the inbox, password for sending
config = dotenv_values(BASE_DIR / ".env")
fetchuser = config['fetch_user']
senduser = config['send_user']
sendpass = config['pass_send']
imap_host = 'outlook.office365.com'
smtp_host = 'smtp.office365.com'
DEFAULT_MESSAGE_COUNT = 20  # messages to read if UID.txt is missing or empty

BCC = config['bcc']
CONTACT_ADDRESS = config['contact_address']
ERROR_RECIPIENT = config['error_recipient']
SWEDISH_RECIPIENT = config['swedish_recipient']
DANISH_RECIPIENT = config['danish_recipient']
SAILBUOY_SENDER = config['sailbuoy_sender']
ALSEAMAR_SENDERS = tuple(a.strip() for a in config['alseamar_senders'].split(';'))


def _parse_bool(name, default):
    value = (config.get(name) or default).strip().lower()
    if value in ('true', 'yes', '1'):
        return True
    if value in ('false', 'no', '0'):
        return False
    raise ValueError(f"{name} in .env must be true or false, got {value!r}")


# When true, emails are printed instead of sent. Defaults to true if not set in .env
DRY_RUN = _parse_bool('dry_run', 'true')
SEPARATOR = "=" * 108 + "\n\n"
SIGNATURE = 'Operations Team\nStiftelsen Voice of the Ocean'


def mailer(recipient, message, sender=senduser, subject="VOTO platform information", bcc=None, dry_run=DRY_RUN):
    """
    Utility script for sending emails. You shouldn't need to change anything here
    :param recipient: email recipient
    :param message: email message
    :param sender: sender address (Office365 requires this to be the authenticated account)
    :param subject: email subject
    :param bcc: optional blind-copy recipient(s), str or list of str
    :return: None
    """
    msg = EmailMessage()
    msg.set_content(message)
    msg['Subject'] = subject
    msg['From'] = sender
    msg['To'] = recipient
    if bcc:
        # send_message delivers to Bcc addresses and strips the header from the sent mail
        msg['Bcc'] = bcc
    if dry_run:
        # Print headers and the decoded body; print(msg) would show the base64/quoted-printable encoding
        for header, value in msg.items():
            print(f"{header}: {value}")
        print()
        print(msg.get_content())
        return
    server = smtplib.SMTP(smtp_host, 587)
    server.starttls()
    server.login(senduser, sendpass)
    server.send_message(msg)
    server.quit()


###########################################
# Fetching positions from incoming mail
###########################################

def get_access_token():
    authority = 'https://login.microsoftonline.com/' + config['tenantID']
    app = msal.ConfidentialClientApplication(config['clientID'], authority=authority,
                                             client_credential=config['clientSecret'])
    return app.acquire_token_for_client(scopes=['https://outlook.office365.com/.default'])


def generate_auth_string(user, token):
    return f"user={user}\x01auth=Bearer {token}\x01\x01"


def ddeg2dm(ddeg):
    """Decimal degrees -> degrees and decimal minutes string, e.g. 57° 41.2340'"""
    ddeg = float(ddeg)
    d = int(ddeg)
    m = str(round((ddeg - d) * 60, 4))
    m = m + '0000000'[len(m):]
    return str(d) + '° ' + m + '\''


def _decode(header_value):
    value, encoding = decode_header(header_value)[0]
    if isinstance(value, bytes):
        value = value.decode(encoding or 'utf-8')
    return value


def _write_latest(platform, lat, lon, date):
    stuff = ('Platform name: ' + platform + '\n'
             'Last known position: ' + '\n'
             'Latitude: ' + ddeg2dm(lat) + ' N' + '\n'
             'Longitude: ' + ddeg2dm(lon) + ' E' + '\n'
             'Time (UTC): ' + date.strftime('%Y-%m-%d %H:%M:%S'))
    with open(LATEST_DIR / (platform + '.txt'), "w", newline='\n') as f:
        f.write(stuff)


def _write_dump(subject, date, body):
    fname = (subject + ' ' + date.strftime('%Y%m%d%H%M%S') + '.txt').replace(' ', '_')
    with open(DUMPS_DIR / fname, "w", newline='\n') as f:
        f.write(body)


def dumpmail():
    """Read new platform mails from the inbox, dump them and update the latest positions"""
    imap = imaplib.IMAP4_SSL(imap_host)
    access_token = get_access_token()
    imap.authenticate("XOAUTH2", lambda x: generate_auth_string(fetchuser, access_token['access_token']))
    imap.select('INBOX')

    saved_uid = UID_FILE.read_text().strip() if UID_FILE.exists() else ''
    if saved_uid:
        last_uid = int(saved_uid)
        result, data = imap.uid('search', None, "UID {}:*".format(last_uid))
        messages = data[0].split()
    else:
        # No record of where we got to: start from the most recent messages
        last_uid = 0
        result, data = imap.uid('search', None, 'ALL')
        messages = data[0].split()[-DEFAULT_MESSAGE_COUNT:]
        print(f'No saved UID, reading the last {len(messages)} messages')

    for message_uid in messages:
        if int(message_uid) <= last_uid:
            continue
        res, fetchmsg = imap.uid('fetch', message_uid, '(RFC822)')
        isvalid = True
        body = ''
        fetchsub = sender = ''
        for response in fetchmsg:
            if not isinstance(response, tuple):
                continue
            fetchmsg = email.message_from_bytes(response[1])
            fetchsub = _decode(fetchmsg["Subject"])
            sender = _decode(fetchmsg.get("From"))

            print("=" * 100)
            print("Subject:", fetchsub)
            print("From:", sender)
            print("=" * 100)

            if fetchmsg.is_multipart():
                for part in fetchmsg.walk():
                    content_type = part.get_content_type()
                    content_disposition = str(part.get("Content-Disposition"))
                    try:
                        body = part.get_payload(decode=True).decode()
                    except Exception:
                        pass
                    if content_type == "text/plain" and "attachment" not in content_disposition:
                        isvalid = False
                        print('text/plain multipart has not been added yet')
                    elif "attachment" in content_disposition:
                        isvalid = False
                        print('attachment has not been added yet')
            else:
                content_type = fetchmsg.get_content_type()
                body = fetchmsg.get_payload(decode=True).decode()

            if not isvalid:
                break

            if content_type == "text/html":
                def field(name):
                    return re.search('<li>' + name + ' : (.+?)</li>', body).group(1)
                body = ('Surfacing summary: \n'
                        'Glider: ' + field('Glider') + '\n'
                        'Mission: ' + field('Mission') + '\n'
                        'Cycle: ' + field('Cycle') + ')\n'
                        'Battery: ' + field('Battery') + '\n'
                        'Latitude: ' + field('Latitude') + '\n'
                        'Longitude: ' + field('Longitude'))

        if not isvalid:
            continue

        if sender == SAILBUOY_SENDER:
            lines = body.splitlines()
            date = datetime.strptime(lines[0][5:], '%d/%m/%Y %H:%M:%S')
            _write_dump(fetchsub, date, body)
            _write_latest(fetchsub[:7], lines[1][4:], lines[2][5:], date)

        elif sender in ALSEAMAR_SENDERS:
            try:
                date = datetime.strptime(fetchmsg['Date'], '%d %b %Y %H:%M:%S %z').astimezone(timezone.utc)
            except ValueError:
                date = datetime.strptime(fetchmsg['Date'], '%a, %d %b %Y %H:%M:%S %z').astimezone(timezone.utc)
            lines = body.splitlines()
            _write_dump(fetchsub, date, body)
            _write_latest(fetchsub[1:7], lines[5][10:-8], lines[6][11:-8], date)

        UID_FILE.write_text(str(int(message_uid)))

    imap.close()
    imap.logout()
    print('Dumped!')


###########################################
# Building the authority reports
###########################################

def _recent_latest(platform):
    """Return the latest position text for a platform if it was updated in the last 24 h, else None"""
    text = (LATEST_DIR / (platform + '.txt')).read_text()
    last = datetime.strptime(text.splitlines()[4][12:], '%Y-%m-%d %H:%M:%S').replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - last).total_seconds() < 24 * 3600:
        return text
    return None


def packageSwedish():
    sendbody = ("Operation summary - Voice of the Ocean\n\n"
                f"This is an automated email, you cannot reply to it. For any questions, please contact {CONTACT_ADDRESS}\n\n"
                "We hereby report hourly the latest known position of our instruments when they are deployed.\n"
                "Positions are updated when the instruments call back to us, which is currently about every 30 min for the surface platforms and about every 4h for the underwater platforms as they surface.\n"
                "If a platform is not listed below it's currently not deployed and has been recovered.\n\n"
                + SEPARATOR)

    for fi in platforms:
        try:
            text = _recent_latest(fi)
            if text is None:
                continue

            if fi[:2] == 'SE' or fi[:3] == 'SHW':
                ptype, ttype = 'glider', 'Ocean glider'
            elif fi[:2] == 'SB':
                ptype, ttype = 'sailbuoy', 'Sailbuoy'
            else:
                continue

            nl = text.find('\n')
            text = text[:nl] + '\nMake/model: ' + vessels[ptype]['manufacturer'] + ' ' + vessels[ptype]['model'] + text[nl:]
            nl = text.find('\n')
            text = text[:nl] + '\nType: ' + ttype + text[nl:]
            if ptype == 'glider':
                nl = text.find('\n')
                text = text[:nl] + '\nWMO ID: ' + vessels[ptype][fi]['wmo'] + text[nl:]

            platform_sensors = vessels[ptype][fi]['sensors']
            if platform_sensors:
                sensors = 'The ' + ptype + ' has the following acoustic instruments: \n\n'
            else:
                sensors = 'The ' + ptype + ' has no acoustic instruments.\n\n'
            for item in platform_sensors:
                sensors += ('Make/model: ' + item['manufacturer'] + ' ' + item['model'] + '\n'
                            + 'Frequency: ' + item['frequency'] + '\n'
                            + 'Band: ' + item['band'] + '\n'
                            + 'Acoustic characteristics: ' + item['pinging'] + '\n'
                            + 'Description: ' + item['description'] + '\n')
                if 'url' in item:
                    sensors += 'URL: ' + item['url'] + '\n\n'
                else:
                    sensors += '\n'

            # Optional texts; a platform's own noise text overrides the per-type one; sailbuoys have none
            noise = vessels[ptype][fi].get('noise', vessels[ptype].get('noise', ''))
            noise = noise + '\n\n' if noise else ''
            description = vessels[ptype].get('description', '')
            platform = 'A ' + ptype + ' is ' + description + '\n\n' if description else ''

            sendbody += text + '\n\n' + sensors + noise + platform + SEPARATOR
        except Exception:
            report_error(f"Swedish report, skipped platform {fi}")

    return sendbody + SIGNATURE


def packageDanish():
    sendbody = ("Operation summary - Voice of the Ocean - JTHAV nr. 2022-8000\n\n"
                f"This is an automated email, you cannot reply to it. For any questions, please contact {CONTACT_ADDRESS}\n\n"
                "As requested by Forsvarskommandoen, operationsstaben, in the ICES-application JTHAV nr. 2022-8000 we will hereby report hourly the latest known position of our instruments when they are deployed.\n"
                "Positions are updated when the instruments call back to us, which is currently about every 30 min for the surface platforms and about every 4h for the underwater platforms as they surface.\n"
                "Descriptions and more information about the instruments can be found in the ICES-application.\n\n"
                "If a platform is not listed below it's currently not deployed and has been recovered.\n\n")

    for fi in platforms:
        try:
            text = _recent_latest(fi)
            if text is not None:
                sendbody += text + '\n\n'
        except Exception:
            report_error(f"Danish report, skipped platform {fi}")

    return sendbody + SIGNATURE


###########################################
# Sending via Office365
###########################################

def sendmailSwedish():
    mailer(SWEDISH_RECIPIENT, packageSwedish(),
           subject="Operation summary - Voice of the Ocean", bcc=BCC)
    print('Sent Swedish!')


def sendmailDanish():
    mailer(DANISH_RECIPIENT, packageDanish(),
           subject="Operation summary - Voice of the Ocean - JTHAV nr. 2022-8000", bcc=BCC)
    print('Sent Danish!')


def report_error(step):
    """Email the current exception's traceback to ERROR_RECIPIENT"""
    tb = traceback.format_exc()
    print(tb, file=sys.stderr)
    message = (f"authority-mail failed during {step} at "
               f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC\n\n{tb}")
    try:
        mailer(ERROR_RECIPIENT, message, subject=f"authority-mail error: {step}")
    except Exception:
        print("Could not send error email:\n" + traceback.format_exc(), file=sys.stderr)


def main():
    # Run each step independently so e.g. a failed inbox fetch doesn't stop the reports
    failed = False
    for step in (dumpmail, sendmailDanish, sendmailSwedish):
        try:
            step()
        except Exception:
            failed = True
            report_error(step.__name__)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
