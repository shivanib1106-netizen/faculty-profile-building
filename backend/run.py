import os

import click

from app import create_app
from seed import seed_database

app = create_app(os.getenv("FLASK_ENV", "development"))


@app.cli.command("seed-db")
@click.option(
    "--demo/--no-demo",
    default=None,
    help="Seed demo accounts. Defaults to AUTO_SEED (false in production).",
)
def seed_db_command(demo):
    """Create baseline reference data; demo accounts only where enabled."""
    if demo is None:
        demo = bool(app.config.get("AUTO_SEED"))
    seed_database(app=app, demo=demo)
    print("Seed complete.")


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() in {"1", "true", "yes", "on"}
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=port, debug=debug)
