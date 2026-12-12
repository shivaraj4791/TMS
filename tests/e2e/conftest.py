"""Browser tests: a real waitress server on a free localhost port with a temp database."""

import os
import socket
import threading
import time
from pathlib import Path

import pytest
from flask_migrate import upgrade

from tms.config import MIGRATIONS_DIR

CHROMIUM = os.environ.get("TMS_CHROMIUM", "/opt/pw-browsers/chromium")


@pytest.fixture(scope="session")
def browser_type_launch_args(browser_type_launch_args):
    args = dict(browser_type_launch_args)
    if Path(CHROMIUM).exists():
        args["executable_path"] = CHROMIUM
    return args


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="session")
def live_server(tmp_path_factory):
    from waitress.server import create_server

    from tms import create_app

    os.environ["TMS_INSTANCE_PATH"] = str(tmp_path_factory.mktemp("e2e") / "instance")
    app = create_app()  # real config: CSRF on
    with app.app_context():
        upgrade(directory=str(MIGRATIONS_DIR))
    port = _free_port()
    server = create_server(app, host="127.0.0.1", port=port, threads=4)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    time.sleep(0.3)
    yield f"http://127.0.0.1:{port}"
    server.close()
