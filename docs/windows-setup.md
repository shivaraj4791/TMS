# Setting up the shop computer (Windows)

Everything is free and works without internet after the first install.

## 1. Install Python (one time)
1. Download Python 3.12 (or newer) for Windows from **python.org → Downloads**.
2. Run the installer and tick **"Add python.exe to PATH"** on the first screen, then **Install Now**.

## 2. Put the app on the computer (one time)
1. On GitHub open the TMS repository → green **Code** button → **Download ZIP**.
2. Unzip it to a simple folder, for example `C:\Tailors\TMS`.
   (Or with Git: `git clone https://github.com/shivaraj4791/TMS C:\Tailors\TMS`.)

## 3. Start the app
- Double-click **`start.bat`**. The first time it installs the app (needs internet, a few minutes).
- The browser opens at **http://127.0.0.1:5000**. Keep the black window open while the shop is working; closing it stops the app.
- Desktop shortcut: right-click `start.bat` → **Send to → Desktop (create shortcut)**.
- Start automatically when the computer starts (optional): press **Win+R**, type `shell:startup`, Enter, and put a shortcut to `start.bat` in that folder.

## 4. First visit: setup
Create the owner login, check the shop details, and enter the **first digital bill number** (the number after the last red number in the paper bill book). Then add staff logins in **Settings & Backup → Users** and garment rates in **Settings & Backup → Garments**.

## 5. Phones on the shop Wi-Fi (optional)
Double-click **`start-lan.bat`** instead and type `YES`. The window shows an address such as `http://192.168.1.20:5000` to open on the phone. Use this only on the shop's own password-protected Wi-Fi. Windows may ask to allow Python through the firewall: allow it for **Private networks only**.

## 5b. Customer QR on the bill (optional)
Customers scan the QR on their bill to see status and balance, no login. Setup steps: [customer-qr.md](customer-qr.md).

## 6. Backups
- A backup is made automatically once a day (Settings & Backup → Backup). The last 30 are kept in `instance\backups`.
- **Once a week copy the newest backup to a pen drive or Google Drive.** A backup on the same computer does not help if the computer is lost or the disk fails.
- To restore: Settings & Backup → Backup → choose the file → type `RESTORE`. A safety copy of the current data is made first.

## 7. Updating the app
Download the new ZIP and unzip it over the old folder (the `instance` folder with your data is not in the ZIP and is kept), or run `git pull`. Then start as usual; the database is upgraded automatically. Make a backup before updating.

## 8. Forgotten owner password
Open a Command Prompt in the app folder and run:
`.venv\Scripts\flask --app tms tms reset-password <username>`

## Where the data is
Everything (database, secret key, backups) is in the `instance` folder inside the app folder. Never share or upload this folder except as a backup you control.
