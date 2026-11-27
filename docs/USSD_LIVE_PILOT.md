# ProteinAI USSD: from sandbox to a live pilot on Kenyan phones

Research date: 2026-11-27. Nothing was bought, applied for, activated or provisioned while preparing this document.

**How to read the labels**

- **CONFIRMED** means it was read on an official page during this review (link given). Prices and rules change, so re-check before paying.
- **VERIFY** means it was not confirmed from an official source, or it comes from a third-party page, or it depends on a contract. Ask Africa's Talking (AT), Safaricom, Airtel or a Kenyan lawyer before relying on it.

Contacts that AT publishes: `smsussd@africastalking.com` (Kenya USSD pricing) and `ussd@africastalking.com` (USSD questions).

---

## 1. Why the sandbox simulator and a real handset are different

CONFIRMED: AT's own guidance says sandbox work happens in the **simulator, not on a handset**
([getting started on the sandbox](https://help.africastalking.com/en/articles/1170660-how-do-i-get-started-on-the-africa-s-talking-sandbox)).
A live code is a different product: it is raised on the operators' networks and you need a callback URL set on the assigned code
([how do I go live with USSD](https://help.africastalking.com/en/articles/9915125-how-do-i-go-live-with-ussd)).

| Topic | Simulator | Real handset on Safaricom or Airtel |
|---|---|---|
| Network | A web page calls your callback. No operator in the path. | The request crosses the operator's USSD gateway, then AT, then you. |
| Code | Shared sandbox code such as `*384*1234#` | A code assigned to you. CONFIRMED: a shared `*384*X#` code is **Safaricom only**; Airtel needs a `*483*` or `*789*` shared code, or a dedicated code (see section 3). |
| Screen length | Not enforced the same way | CONFIRMED ([AT limits](https://help.africastalking.com/en/articles/1284096-what-is-the-character-limit-for-ussd-menus-and-user-input-in-kenya)): menu text up to 160 characters on Safaricom and 184 on Airtel. Longer menus are split by the operator with its own "More/Back" lines. User input up to 80 (Safaricom) or 90 (Airtel) characters. Our limit is 160, which fits both. |
| Operator paging keys | None | VERIFY: the operator adds `98:More 00:Back` when a menu is too long. Our own menus use `00` for "Menu", so check on a handset that `00` reaches us and is not swallowed by the operator. |
| Session length | Whatever the simulator does | VERIFY: each operator ends a session after a time limit. A third-party page says the Communications Authority caps it at about 180 seconds; AT has an article on Kenyan session duration that I could not open. Test idle times on both networks. |
| Slow answers | You wait | VERIFY: the operator or AT gives up after some seconds. Our Bedrock timeout is 8 seconds, then an honest "not available" screen. Measure real timeouts. |
| Cost | Free | CONFIRMED: prepaid users pay KES 1 per session to the operator on a shared code, plus an AT fee (section 4). Testers need airtime. |
| Numbers | Any number you type | Real numbers in international form (for example `+2547...`), a real `networkCode`, SIM swaps, dual-SIM phones, people on roaming. |
| Dialling | You type the code | People dial `*483*100#` or longer strings with extra digits, hang up mid-session, or lose signal. VERIFY how AT passes a code dialled with extra digits (does `text` start non-empty on a new session?). Our app would show "Expired" and the menu. |
| Events | None | AT can post an end-of-session notice (duration, cost, status) to an **events URL** (CONFIRMED in the go-live article). We have no events endpoint yet. |
| Text rendering | Modern browser | Basic handsets can garble accents and symbols. Our replies are plain ASCII only. |

## 2. What is needed to get and configure a live USSD service code

CONFIRMED from AT:
1. Apply to AT for a USSD code (shared or dedicated). After you are assigned one, you add a **callback URL** and an optional **events URL** to it in the AT dashboard (go-live article above).
2. In the dashboard: open the account that owns the code, **USSD**, **Service Codes**, the three dots on the row, **Callback**, enter the URLs, **Save**.
3. Your callback must answer a **POST** with text starting `CON` or `END`, over valid HTTPS. AT's help collection lists these as common failures: HTTP 405 (wrong method), "Response should start with a CON or an END", an SSL engine error, and HTTP 403. Our endpoint already returns plain `CON`/`END` text and only accepts POST.

VERIFY with AT (answers decide the timeline and cost):
- Which documents AT wants for a **live** (non-sandbox) account and for the code application (company registration, KRA PIN, use-case description, sample menu, privacy policy). Safaricom publishes a USSD code request form (`USSD_Code_Application_Form.pdf` on safaricom.co.ke) with a weekly submission cut-off, which suggests a dedicated code goes through Safaricom's own review. Confirm the current form.
- Whether a shared-code channel number (for example `*384*5678#`) is assigned immediately or after a review. AT's Kenya page says a shared code is "immediate", but that is not a contract.
- Whether AT must approve the **content** of your service (for example AI-generated advice), and whether it wants a named contact and an SLA.
- The IP addresses AT calls from, if you want to use `USSD_ALLOWED_IPS`.

## 3. Shared code or dedicated code for the first pilot

**Recommendation: a shared code for the pilot.** Reasons, all CONFIRMED from AT's [pricing page](https://africastalking.com/pricing) and [code types article](https://help.africastalking.com/en/articles/1162965-what-are-the-different-types-of-ussd-codes):

| | Shared code | Dedicated code |
|---|---|---|
| What it is | A channel on AT's code, for example `*384*1234#` (Safaricom) or `*483*1234#` | A short code owned for your organisation, for example `*244#` |
| Networks | `*384*X#` Safaricom only. `*483*X#` or `*789*X#`: Safaricom, Airtel, Telkom | Safaricom, Airtel, Telkom, Equitel, subject to availability |
| Set-up fee | Free | Safaricom KES 145,000; Airtel KES 116,000; Telkom KES 103,900; Equitel KES 60,000 |
| Monthly fee | KES 10,000 to 40,000 depending on how short the channel number is (longer number is cheaper) | Safaricom KES 58,000 to 70,000; Airtel KES 46,400; Telkom KES 40,600; Equitel KES 58,000 |
| Lead time | AT says immediate | AT's older article: Safaricom 3 to 4 weeks, Airtel about 2 weeks |
| Per session | Prepaid: user pays KES 1 and AT charges KES 0.25 (deposit KES 5,000). Postpaid (free to user, Safaricom only): KES 1.25 to 1.50 (deposit KES 10,000) | Prepaid: user pays KES 1 and AT charges KES 0.25 (deposit KES 10,000). Postpaid: KES 1.25 to 1.50 (deposit KES 100,000) |
| Test bed | Not listed | Safaricom test bed KES 17,400, valid one month, about 5 days to set up (older article) |

Amounts are as read on the pages on 2026-11-27. VERIFY: whether they include 16% VAT (the dedicated-code article says VAT inclusive; the pricing page does not say), any minimum term, and the current Kenya rate-card PDF AT attaches to its articles.

Why shared fits a pilot: no set-up fee, a few weeks sooner, and the monthly cost is much lower. The cost of being wrong is small.
Trade-offs: a longer code to dial (`*483*1234#`), a code that is not branded, and you share the channel with AT's other customers.
Move to a dedicated code only when the pilot shows demand and you have funding for the set-up fee and monthly cost.

For **Airtel** testing you must choose a `*483*` or `*789*` shared code, because `*384*` is Safaricom only. One callback can serve both codes: set
`USSD_SERVICE_CODE=*384*1234#,*483*5678#` (the app now accepts a comma-separated list).

## 4. Registration, approval, pricing and regulatory items

| Item | Status |
|---|---|
| AT live account and code assignment | CONFIRMED process (section 2). VERIFY documents and timeline. |
| Operator approval (Safaricom, Airtel) | VERIFY. AT raises the code on the operators. Ask AT whether you deal only with AT, or must also complete operator forms or tests. |
| Communications Authority of Kenya (CA) numbering rules | CONFIRMED that the CA publishes short-code and numbering procedures with fees and rules on tariff transparency in advertisements ([CA numbering guidelines](https://ca.go.ke/sites/default/files/2023-06/Procedures-and-Guidelines-for-the-Management-and-Administration-of-Numbering-Resources-July-2020-min.pdf)). VERIFY whether you, as a customer of AT, need anything yourself, or whether AT's holding covers it. |
| Tariff disclosure | VERIFY. Prepaid users pay about KES 1 per session. Ask whether advertising the code must state that. |
| Pricing | CONFIRMED figures above. VERIFY VAT, deposits and refunds. |
| Kenya Data Protection Act 2019 | CONFIRMED that the Office of the Data Protection Commissioner (ODPC) requires registration of data controllers and processors. Private entities with revenue of KES 5 million or more, or more than 10 employees, must register, and some sectors must register regardless of size. Fees run KES 4,000 to 40,000 once, renewed every 2 years ([ODPC registration guidance](https://www.odpc.go.ke/wp-content/uploads/2024/02/ODPC-Guidance-Note-on-Registration-of-Data-Controllers-and-Data-Processors.pdf)). VERIFY with a lawyer whether your organisation must register. |
| Contract with AT as processor | VERIFY. AT will see and log farmers' numbers. Ask for a data-processing agreement and where AT stores session logs. |
| Health, food-safety and agrochemical rules | VERIFY with the Kenya Plant Health Inspectorate Service (KEPHIS), the Pest Control Products Board (PCPB), county extension services and the Ministry of Agriculture before giving advice at scale. The app already withholds doses and says "confirm with an extension officer". |

## 5. Connecting a live code to the existing FastAPI callback

Nothing in the endpoint needs to change. The checks are already in place: secret in the URL, service-code check, field validation, rate limits, and plain `CON`/`END` replies.

1. **Hosting.** The callback needs a public HTTPS address with a valid, complete certificate chain (an SSL error is a listed AT failure). This review provisions nothing. Options to decide on: a managed container or VM you control, or an existing company server. Keep one instance for the pilot, because sessions are in memory.
2. **Secrets.** Store `USSD_CALLBACK_SECRET` and other settings in the host's secret store or environment, never in git. Rotate the secret if anyone outside the team sees the URL.
3. **Settings** (`.env.example` lists them):
   `APP_ENV=production`, `USSD_ENABLED=true`, `USSD_CALLBACK_SECRET=<random>`, `USSD_SERVICE_CODE=<your live code(s)>`,
   `USSD_MAX_CHARS=160`, `TRUST_PROXY_HEADERS=true` only if behind a proxy you control, `USSD_ALLOWED_IPS=<AT's IPs, once AT gives them>`.
   Production refuses to start with USSD on and no secret.
4. **AWS access.** The server needs permission to call Bedrock (the same role as the web app). Set an AWS budget alert. The app also limits AI calls (`USSD_AI_LIMIT_*` in `backend/core/config.py`: 5 per minute and 40 per day per phone, 60 per minute and 3000 per day overall) and caches each answer for 24 hours.
5. **Dashboard.** Set the callback to `https://YOUR-HOST/api/ussd?token=SECRET` on the code (section 2). Leave the events URL empty until it is built (section 8).
6. **Smoke test before any phone.** From a laptop: `curl -s -X POST 'https://YOUR-HOST/api/ussd?token=SECRET' -d sessionId=ATUid_t1 -d 'serviceCode=<code>' -d phoneNumber=+254700000000 -d text=` must return the main menu. A wrong token must return 403.
7. **Watch the log lines** `ussd session=... status=...` during the first handset tests. The phone number and typed text are not logged.

## 6. Testing with Safaricom and Airtel SIM cards

Prepare: two or more SIMs on each network with airtime (each prepaid session costs the tester about KES 1, VERIFY), one feature phone and one smartphone, a second person watching the server log, and a test sheet.

| # | Test | Safaricom | Airtel |
|---|---|---|---|
| 1 | Dial the code. The main menu appears. | | |
| 2 | Every menu choice 1 to 6, then `0` back. | | |
| 3 | Crop guidance, then a protein, then a topic. AI answer pages; `1` for More. | | |
| 4 | Market prices, Production costs, Farm progress show "not provided yet". | | |
| 5 | Invalid choice (`9`), empty send, a very long entry. | | |
| 6 | `00` returns to the main menu (the operator must not swallow it). | | |
| 7 | `0` on the main menu ends the session. | | |
| 8 | Idle for 30, 60 and 120 seconds, then answer. Note how each network ends the session and what the user sees. | | |
| 9 | Dial again after the session ends. A fresh menu appears. | | |
| 10 | Dial with extra digits (`*483*1234*2#`). Note what happens. | | |
| 11 | Slow answer: first request for a new topic. Is the 8 second timeout shorter than the network's? | | |
| 12 | Two phones at the same time. Sessions stay separate. | | |
| 13 | Low signal or hang up mid-session, then redial. | | |
| 14 | Screen length: nothing truncated; no operator "98:More" appears. | | |
| 15 | Airtime deducted as expected (record the amounts). | | |
| 16 | Feature phone shows no odd characters. | | |

Record for each: time, network, what the tester saw, and the server log line. Do not record testers' phone numbers in the sheet; use tester IDs.

## 7. Protecting farmers' phone numbers and getting consent

**Today:** the app never stores a phone number. It keeps a one-way hash in memory for rate limiting and as a session owner key, and it logs only the session id. The operators and AT still see and keep numbers. If the app stays like this, it processes numbers only to answer the request in the moment (VERIFY with a lawyer whether that still counts as processing under the Act).

**Rules to follow before anything is stored or used for another purpose** (the Data Protection Act is the framework; section numbers should be checked by a lawyer):

1. **Collect the minimum.** Do not store numbers for the guidance service. Do not log them. Keep it that way.
2. **Ask first, for a stated purpose.** If you later want to save a number (SMS tips, account linking, follow-up surveys), ask on the phone with a clear yes/no and say what for. Draft wording, to be reviewed:
   `Save your number to send farm tips by SMS? 1. Yes 2. No` (under 160 characters, and "No" must be as easy as "Yes").
   Record who agreed, when, for what, and the wording shown.
3. **Separate consents.** One consent per purpose. Do not tie the guidance service to agreeing to marketing.
4. **Easy withdrawal.** A menu option or SMS keyword that deletes the number. Honour it within a stated time.
5. **No sharing.** Never give a farmer's number to buyers or other users. The web marketplace already hides phone and email; keep USSD the same.
6. **Do not treat a phone number as a login.** SIM swaps happen. Do not show account data over USSD based on the number alone.
7. **Protect what is held.** Encrypt at rest, restrict access, keep an access log, set a retention period, and have a breach procedure (VERIFY the notification deadline with the ODPC).
8. **Sign agreements.** A data-processing agreement with AT, and a pilot information sheet for farmers in English and Swahili.
9. **Register and assess.** Check ODPC registration (section 4) and whether a data protection impact assessment is needed.
10. **Pilot participants.** Get written or recorded consent before testing with real farmers, explain that sessions cost airtime, and explain that the advice is general AI guidance, not an expert's diagnosis.

None of the consent features exist yet. They are not needed to test on handsets as long as numbers are not stored.

## 8. Step-by-step deployment and testing checklist

### A. Done in the repository
- [x] `POST /api/ussd` accepts the AT form fields and returns `CON`/`END` text, with a secret token, validation, limits, sessions, paging and logs without phone numbers.
- [x] Sandbox-style automated tests, no network.
- [x] Several service codes can share one callback.
- [x] `.env.example` with placeholders, and `docs/USSD_SANDBOX.md`.

### B. Decisions and paperwork (no cost yet)
- [ ] Name the legal entity that will own the service and a technical contact.
- [ ] Email AT (`ussd@africastalking.com`, `smsussd@africastalking.com`) with the questions marked VERIFY in sections 1 to 4. Ask for the current Kenya rate card, VAT, deposits, live-account documents, timeline, IP list, session timeout, events URL fields, and a data-processing agreement.
- [ ] Ask a Kenyan lawyer: ODPC registration, consent wording, tariff disclosure, and any CA obligations.
- [ ] Confirm with KEPHIS, PCPB or county extension officers who should review the advice before farmers see it.
- [ ] Choose the pilot: shared code (recommended), how many farmers, which counties, how long, success measures, who pays airtime.
- [ ] Get budget approval for the deposit and the monthly fee. **Do not pay until the answers above are in.**

### C. Technical preparation (no new infrastructure until approved)
- [ ] Pick the host and the person who will run it (HTTPS, valid certificate, one instance, restart policy).
- [ ] Decide where secrets live. Generate a new `USSD_CALLBACK_SECRET` for the live service (not the sandbox one).
- [ ] Add an AWS budget alert for Bedrock, and decide the daily AI limits for the pilot.
- [ ] Decide whether to build an **events URL** endpoint once AT gives the payload format (do not guess the fields).
- [ ] Add Swahili menus if farmers need them (not built).
- [ ] Review the `00` and extra-digit dialling behaviour after the first handset tests.

### D. Go live on the provider side (after approval and payment)
- [ ] Receive the live code(s). Confirm which networks each works on (`*384*` is Safaricom only).
- [ ] Set `USSD_SERVICE_CODE` to the exact code(s) and restart.
- [ ] Set the callback URL on the code in the AT dashboard (section 2). Run the `curl` smoke test (section 5).

### E. Handset testing (section 6)
- [ ] Safaricom SIM and Airtel SIM on the matching codes. Complete the test sheet. Fix problems and repeat.
- [ ] Review the log: statuses, `expired`, `rate_limited`, and any Bedrock timeouts.

### F. Pilot
- [ ] Brief and consent the pilot farmers and extension officers.
- [ ] Start small (10 to 20 people). Check cost per session and Bedrock cost weekly.
- [ ] Collect feedback and AI answer quality. Review a sample of answers with an extension officer. To stop new AI answers if quality is not acceptable, set `USSD_AI_LIMIT_ALL_PER_DAY=0` (already cached answers are still served until `USSD_CACHE_SECONDS` passes; restart to clear the cache). `USSD_ENABLED=false` stops the whole service.

### G. Go or no-go for scaling
- [ ] Sessions complete, errors low, costs known, consent and data protection steps in place, advice reviewed.
- [ ] Decide on a dedicated code, a shared session store (Redis or DynamoDB), and more than one server.

## Known gaps in the application before a pilot
1. Sessions are in memory (one instance only). Restart means "Expired".
2. No events URL endpoint.
3. No Swahili.
4. No data or consent features, because no numbers are stored.
5. Behaviour with `00` and extra-digit dialling is untested on real networks.
6. The AI answers are general guidance from a language model. They are labelled as such and doses are withheld, but they have not been reviewed by an agronomist.
