# iPhone Shortcuts setup

Three automations feed the server: one reports today's exercise minutes, two report when a doomscroll app is opened or closed. This file uses placeholders only. Type your real host and token into the Shortcuts on the phone, and never share a Shortcut that contains the token.

- `<your-host>`: your public hostname, without `https://`
- `<API_TOKEN>`: the `API_TOKEN` from the server's `.env`

All requests are idempotent, so running one twice does no harm.

## A) Exercise (Apple Health to server)

Shortcuts app, Automation tab, **+**, **Time of Day**. Create three automations: 12:00, 18:00, 23:45, repeat Daily. For each: **Run Immediately**, notifications off.

Easiest is to build one Shortcut called "Log exercise" and have each automation use **Run Shortcut**.

The Shortcut "Log exercise" has these actions:

1. **Find Health Samples**
   - Type: **Exercise Minutes** (allow Health access when asked)
   - Filter: Start Date **is today**
2. **Calculate Statistics**: **Sum** of *Health Samples*. If there were no samples, Shortcuts gives an empty result. Add an **If** *Statistics* **has any value**, else use the **Number** `0` (otherwise the server never learns that you did nothing).
3. **Format Date** on *Current Date*: custom format `yyyy-MM-dd`
4. **Get Contents of URL**
   - URL: `https://<your-host>/api/exercise`
   - Method: **POST**
   - Headers: `Authorization` = `Bearer <API_TOKEN>`
   - Request Body: **JSON**
     - `date` (Text) = the formatted date from step 3
     - `minutes` (Number) = the sum from step 2

Expected response: `{"date":"2026-12-16","minutes":42}`.

## B) Doomscroll apps (two automations)

Two simple automations are more robust than one that branches on the trigger type. Both use the same app list (for example Instagram, TikTok, YouTube, Reddit).

**B1, opened:** Automation, **+**, **App**, choose the apps, tick **Is Opened**, **Run Immediately**, notifications off. Action:

- **Get Contents of URL**
  - URL: `https://<your-host>/api/app-event`
  - Method: **POST**
  - Headers: `Authorization` = `Bearer <API_TOKEN>`
  - Request Body: **JSON**, one field: `event` (Text) = `open`

**B2, closed:** the same, but tick **Is Closed** and set `event` = `close`.

`ts` is optional: the server uses its own time when you leave it out. `app` (Text) is optional too and only stored for reference.

Expected response: `{"status":"stored"}`. A repeated identical event returns `{"status":"duplicate"}`.

Notes:
- Doomscrolling in Safari is not counted unless you add Safari to the app list (that counts all browsing).
- A missed *close* is capped at 60 minutes, so a failed automation cannot inflate the numbers.
- If the Pi or your connection is down, those events are lost. Exercise is re-sent three times a day, so it catches up.

## Testing the requests before using the phone

Run the app locally in dev mode and point a Shortcut at it (use your Mac's LAN address instead of `<your-host>`, over plain `http://`, port 8000), or just use curl:

```bash
make run   # DEV_MODE=1, auth off
curl -X POST http://127.0.0.1:8000/api/debug/echo -H "Content-Type: application/json" -d '{"event":"open"}'
```

`/api/debug/echo` exists only with `DEV_MODE=1`. It returns the headers (without the Authorization header) and body it received, which shows exactly what a Shortcut sends.

Against the real server, after the first automation has run:

```bash
curl https://<your-host>/api/brain -H "Authorization: Bearer <API_TOKEN>"
```

## Done when

A 5-minute Instagram session shows up as about 5 in `today.scroll_min`, and a run of "Log exercise" shows up in `today.exercise_min`.

## Rotating the token

After changing `API_TOKEN` on the server (see `DEPLOY.md`), edit the `Authorization` header in all three Shortcuts, and the widget's Keychain entry once it exists.
