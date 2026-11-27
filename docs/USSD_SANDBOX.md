# Testing ProteinAI USSD in the Africa's Talking Sandbox

Everything here uses the **free sandbox**. No live shortcode is bought or activated, no SMS is sent, and the USSD callback needs
no Africa's Talking API key (the gateway calls us). The only paid call is the Amazon Bedrock request that answers a guidance screen,
and only for the first request of each topic (answers are cached for 24 hours).

## How it works

```
Phone or Simulator -> Africa's Talking -> POST https://YOUR-PUBLIC-URL/api/ussd?token=SECRET -> ProteinAI -> "CON ..." or "END ..."
```

Africa's Talking posts these form fields: `sessionId`, `serviceCode`, `phoneNumber`, `networkCode`, `text`.
`text` is everything the user has typed so far, joined by `*` (empty on the first dial, `1*3` after choosing 1 then 3).
ProteinAI answers with plain text. `CON ` keeps the session open, `END ` closes it. Africa's Talking does not sign USSD callbacks, so the
secret in the URL (`?token=`) is what keeps strangers out.

## 1. Configure ProteinAI (environment variables only)

```bash
cd /workshop/proteinai
cp .env.example .env            # .env is git-ignored. Edit it and replace every placeholder.
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # use the output as USSD_CALLBACK_SECRET
```

Set at least:

| Variable | Value |
|---|---|
| `USSD_ENABLED` | `true` |
| `USSD_CALLBACK_SECRET` | the random token you just generated |
| `USSD_SERVICE_CODE` | the sandbox code you will create in step 4, for example `*384*1234#` (leave empty to accept any code while testing) |

Other settings (`USSD_MAX_CHARS`, `USSD_SESSION_TTL_SECONDS`, limits) have safe defaults. AWS credentials come from your normal AWS environment, never from this file.

## 2. Start the server

```bash
set -a; source .env; set +a
.venv/bin/uvicorn backend.main:app --host 0.0.0.0 --port 8010
```

Check it locally before involving Africa's Talking (the secret goes in the URL):

```bash
curl -s -X POST 'http://localhost:8010/api/ussd?token=YOUR_SECRET' \
  -d 'sessionId=ATUid_test1' -d 'serviceCode=*384*1234#' -d 'phoneNumber=+254711000222' -d 'networkCode=99999' -d 'text='
```

You should see `CON PROTEINAI FARMER SERVICES` and the six options. Add `-d 'text=1'` for Crop guidance, `text=2` for Market prices.
The same request with a wrong token returns HTTP 403.

## 3. Get a public HTTPS URL

The sandbox calls your callback from the internet, so `localhost` does not work. Use one of:

- **A tunnel** to port 8010, for example `cloudflared tunnel --url http://localhost:8010` or `ngrok http 8010`. Neither is installed in this workshop environment. The tunnel prints an address such as `https://abc-123.trycloudflare.com`.
- **A deployed server** with HTTPS.

The workshop's own forwarded port (`/ports/8010/`) normally sits behind a login, so Africa's Talking cannot use it.
Confirm your public URL works before going further: run the `curl` above against `https://YOUR-PUBLIC-URL/api/ussd?token=YOUR_SECRET`.

Your **callback URL** is:

```
https://YOUR-PUBLIC-URL/api/ussd?token=YOUR_SECRET
```

(`secrets.token_urlsafe` output is safe to put in a URL without encoding.) Treat the URL as a secret. ProteinAI hides the token in its own access log.

## 4. Create the sandbox service code and set the callback (dashboard)

Menu names can change slightly. These steps follow the Africa's Talking help articles
([getting started on the sandbox](https://help.africastalking.com/en/articles/1170660-how-do-i-get-started-on-the-africa-s-talking-sandbox),
[setting a USSD callback](https://help.africastalking.com/en/articles/9915125-how-do-i-go-live-with-ussd)).

1. Sign in at <https://account.africastalking.com> and create a free account if you do not have one.
2. Open the **Sandbox** app (its username is `sandbox`). Make sure you are in the sandbox, not a live app.
3. In the left menu choose **USSD**, then **Service Codes** (or **Create Channel**).
4. Click **Create Channel**.
5. Choose the shared sandbox service code (it starts with `*384*`) and pick a channel number that nobody else has taken, for example `1234`. The service code you dial is then `*384*1234#`. If the number is taken, pick another.
6. In **Callback URL** paste the callback URL from step 3.
7. Save. Put the same service code in `USSD_SERVICE_CODE` in `.env` and restart the server (so callbacks for other codes are refused).

You do not need an API key, a username or a purchased shortcode for this.

## 5. Test in the simulator

1. Open the sandbox **Simulator** (link in the dashboard, or <https://simulator.africastalking.com:1517/>). Use the simulator, not a real handset: sandbox services only work there.
2. Enter any phone number, for example `+254711000222`, and launch the USSD app.
3. Dial your service code, for example `*384*1234#`.

Expected:

```
PROTEINAI FARMER SERVICES
1. Crop guidance
2. Market prices
3. Production costs
4. Farm progress
5. Greenhouse advice
6. Harvest and storage
0. Exit
```

Try these:

| You type | You should see |
|---|---|
| `2` | "Market prices have not been provided yet..." with `0. Back` and `00. Menu` |
| `0` | back to the main menu |
| `1` then `3` | Crop guidance, then Soybean topics |
| `1` (Getting started) | a short AI answer in pages; `1` for More |
| `00` | main menu from anywhere |
| `9` | "Invalid" and the same menu again |
| `0` on the main menu | "Thank you for using ProteinAI. Goodbye." and the session closes |

Prices, costs, farm progress and greenhouse readings are never made up: those screens say the data has not been provided.

## 6. Watching what happens

ProteinAI logs one line per request with the session id and status, never the phone number, the typed text or the token:

```
INFO:proteinai:ussd session=ATUid_abc123 step=1 status=ok reply=CON
```

Statuses: `new`, `ok`, `expired`, `restarted`, `repeat`, `rate_limited`, `rejected_invalid_fields`, `rejected_service_code`, `rejected_too_long`.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| Simulator shows a connection or "service unavailable" error | The public URL is wrong or the tunnel is down. Test it with `curl` first. |
| Nothing arrives, server log is empty | The callback URL was saved without `/api/ussd`, or the channel is a different one from the code you dialled. |
| HTTP 403 in the server log | The `?token=` in the callback URL does not match `USSD_CALLBACK_SECRET`, or `USSD_ALLOWED_IPS` blocks the gateway. |
| HTTP 404 | `USSD_ENABLED` is not `true`. |
| "This service is not available on this code." | `USSD_SERVICE_CODE` differs from the code you dialled. Fix it or leave it empty. |
| "Expired" above the menu | The server restarted or the session was idle for 5 minutes. Sessions are in memory. Just continue from the menu. |
| "Guidance is not available right now" | Bedrock was slow (over 8 seconds), returned an error, or this role lacks access. Try again in a minute: a slow answer finishes in the background and is cached. |
| "Too many requests" | A per-phone or global limit was reached. Wait a minute, or raise the `USSD_LIMIT_*` settings for testing. |

## Automated tests (no network)

```bash
.venv/bin/python -m pytest backend/tests/test_ussd.py backend/tests/test_ussd_sandbox.py -q
```

`test_ussd_sandbox.py` replays sandbox-style callbacks (initial menu, crop guidance, market prices, invalid choice, exit, multi-step sessions, logging).
It blocks network sockets and mocks Bedrock, so it cannot send SMS or make paid calls.

## Before going live (not part of the sandbox)

A live service code needs a contract and approval from Africa's Talking and the mobile operators. That is out of scope here. Before that, move sessions to a shared store (Redis or DynamoDB), run behind HTTPS with `TRUST_PROXY_HEADERS=true` and `USSD_ALLOWED_IPS` set to the gateway addresses Africa's Talking gives you, and add Swahili.
