"""Command-line helpers: `flask --app tms tms reset-password <username>`."""

import click
from flask import Flask
from flask_migrate import upgrade

from .config import MIGRATIONS_DIR
from .extensions import db


def register_cli(app: Flask) -> None:
    @app.cli.group("tms")
    def tms_group():
        """Shop maintenance commands."""

    @tms_group.command("upgrade-db")
    def upgrade_db():
        """Create or update the database tables."""
        upgrade(directory=str(MIGRATIONS_DIR))
        click.echo("Database is up to date.")

    @tms_group.command("reset-password")
    @click.argument("username")
    def reset_password_cmd(username):
        """Set a new password for a user (for a forgotten owner password)."""
        from .services import audit, users
        user = users.get_by_username(username)
        if user is None:
            raise click.ClickException(f"No user named '{username}'.")
        password = click.prompt("New password", hide_input=True, confirmation_prompt=True)
        users.validate_password(password)
        user.password_hash = users.hash_password(password)
        user.failed_login_count = 0
        user.locked_until = None
        user.is_active_user = True
        audit.record(None, "user.password_reset_cli", "user", user.id)
        db.session.commit()
        click.echo("Password changed.")
