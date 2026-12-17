# Customer QR: customers see their bill on their phone, no login

Every bill has its own secret link. The QR printed on the cash bill opens it. The customer sees
only: bill number and date, dresses, status (Received → Stitching → Ready → Delivered), delivery
date, total / paid / balance, and Call / WhatsApp buttons for the shop. **Never** measurements,
phone numbers or other bills. English and Telugu, large text. No app store: the page can be saved
with *browser menu ⋮ → Add to Home screen* and then opens like an app.

## Shop QR card (one QR at the counter, like a UPI card)
**Settings & Backup → Shop QR card → Print card.** Stand it at the counter. A customer scans it,
types their **mobile number and bill number** (the red number), and sees that order plus their other
open orders. Asking for the bill number as well stops anyone from seeing a stranger's orders just by
typing a phone number. After 5 wrong tries for a mobile, that mobile must wait 30 minutes.
The page can be added to the home screen so next time it opens like an app.

## Android app (APK) from the QR
**Settings & Backup → Customer app (Android)** → upload the app file. From then on the shop QR card
points to `/get`: Android phones download `markandeya-tailors.apk` straight away and see bilingual
steps for the "unknown apps" and "harmful file" warnings; iPhones and others open the order page.
The app opens the order page in its own window and remembers the customer's last order.
The app is built for one public address (see `android/README.md`); change the address → rebuild.

## Safety
- The link is 192 random bits: it cannot be guessed. Typing a phone number gets nothing.
- `start.bat` runs a **second copy** of the app on `http://127.0.0.1:5050` that contains only the
  customer page. Login, staff, settings and backup pages do not exist in that copy. Only this port
  is put on the internet; the shop app on port 5000 stays on the shop computer.
- If a bill photo with the QR is shared with someone else, the owner opens the bill →
  **Customer QR → Make a new link**; the old QR stops working.
- Switch it all off in **Settings → Customers → Customers can open their bill by QR**.

## Put the customer page online (free, one time)
Uses Tailscale Funnel (free personal plan, fixed address, HTTPS).

1. Install Tailscale for Windows from tailscale.com/download and sign in (Google account is fine).
2. In the Tailscale admin page, turn on **HTTPS certificates** and **Funnel** when it asks.
3. Open Command Prompt and run (once; it keeps running in the background and after restarts):
   ```
   tailscale funnel --bg 5050
   ```
   It prints an address like `https://shop-pc.tail1234.ts.net`. **Port 5050 only, never 5000.**
4. In the app: **Settings & Backup → Customers → Public address for the customer QR** → paste
   that address → Save. Then print the **Shop QR card**.
5. Open any bill: the Customer QR panel now shows the QR and a **Send link on WhatsApp** button,
   and the printed bill carries the QR.

The shop computer must be on and `start.bat` running for customers to open the page.

To stop: `tailscale funnel --bg 5050 off` (or `tailscale funnel reset`), and clear the address in Settings.

## Customers without a smartphone
Nothing changes for them: the shop's **Call** and **SMS** buttons on Ready for Delivery still work.
