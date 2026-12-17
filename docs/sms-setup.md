# Automatic SMS from the shop's own SIM (free)

When an order is marked **Ready**, the app can send the "clothes ready" SMS automatically through an
Android phone in the shop that has the shop's SIM. No paid SMS service is used; normal SMS charges of
the mobile plan apply.

The phone runs **SMS Gateway for Android** (free, open source:
https://github.com/capcom6/android-sms-gateway) in **Local Server** mode, so messages go from the
computer to the phone over the shop Wi-Fi only.

## One-time setup

1. On the shop Android phone, install *SMS Gateway for Android* (from its GitHub releases page or app store listing linked there) and allow it to send SMS.
2. In the app, switch on **Local Server**. Note the **local address** (e.g. `http://192.168.1.20:8080`), **username** and **password** it shows.
3. Keep the phone on the same Wi-Fi as the shop computer, charging, with battery optimisation turned off for the app.
4. In the shop app: **Settings → Automatic SMS**: paste the address, username and password, switch on *Send SMS automatically*, save.
5. Use **Send a test SMS** to your own number and check it arrives.

## What the app records

- *SMS handed to the shop phone* — the phone accepted it for sending. This is **not** proof of delivery.
- *SMS not sent* — the reason is shown (phone unreachable, wrong password …) with a **Send SMS again** button.
- Each order gets at most one automatic SMS, even if it is marked ready more than once.

## Limits

- **WhatsApp cannot be sent automatically for free.** It needs WhatsApp's paid Business platform, and unofficial automation risks the number being banned. WhatsApp stays a one-tap button.
- **Automatic phone calls** can ring but cannot speak a message, so SMS is used for automatic messages. Calling stays a one-tap button.
- Telugu text makes an SMS longer (more SMS parts). The SMS wording is editable in *Settings → Customer messages*.
