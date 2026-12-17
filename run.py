"""Start the shop app.

    python run.py            # this computer only (http://127.0.0.1:5000)
    python run.py --lan      # also phones on the shop Wi-Fi (asks for confirmation)
    python run.py --no-browser   # do not open the browser automatically

The customer QR page is also served on http://127.0.0.1:5050 by a separate copy of the app that
contains ONLY the customer page (no login, staff or settings pages). Point the free tunnel at that
port, never at 5000. See docs/customer-qr.md.
"""

import argparse
import socket
import sys
import threading
import webbrowser

from waitress import create_server, serve

from tms import create_app
from tms.config import MIGRATIONS_DIR


def lan_address() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent
            return s.getsockname()[0]
    except OSError:
        return "this-computer's-IP"


def main() -> None:
    parser = argparse.ArgumentParser(description="MARKANDEYA TAILORS shop app")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--lan", action="store_true", help="allow phones on the same Wi-Fi")
    parser.add_argument("--no-browser", action="store_true", help="do not open the browser")
    parser.add_argument("--public-port", type=int, default=5050, help="port of the customer-only page (0 = off)")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        from flask_migrate import upgrade

        upgrade(directory=str(MIGRATIONS_DIR))
        from tms.services import settings

        lan = args.lan or bool(settings.get("system.lan_mode"))
        customer_page_on = bool(settings.get("customer_page.enabled"))

    if customer_page_on and args.public_port:
        public_app = create_app(overrides={"TMS_PUBLIC_ONLY": True})
        public = create_server(public_app, host="127.0.0.1", port=args.public_port, threads=4)
        threading.Thread(target=public.run, daemon=True).start()
        print(f"Customer QR page (customer-only copy): http://127.0.0.1:{args.public_port}")

    host = "127.0.0.1"
    if lan:
        print("WARNING: phones and computers on this Wi-Fi network will be able to reach the login page.")
        print("Only continue on the shop's own password-protected Wi-Fi, never on public Wi-Fi.")
        if args.lan and sys.stdin.isatty() and input("Type YES to continue: ").strip() != "YES":
            sys.exit("Stopped. Run without --lan to use this computer only.")
        host = "0.0.0.0"
        print(f"On a phone, open: http://{lan_address()}:{args.port}")
    url = f"http://127.0.0.1:{args.port}"
    print(f"Open in the browser: {url}")
    print("Keep this window open while the shop is working. Close it to stop the app.")
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, args=(url,)).start()
    serve(app, host=host, port=args.port, threads=8)


if __name__ == "__main__":
    main()
