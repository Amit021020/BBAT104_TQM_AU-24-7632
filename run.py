"""Application entry point for CareCore HMS."""

from __future__ import annotations

import os

from app import create_app
from app.config import BaseConfig

app = create_app(BaseConfig, seed_demo=True)

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    app.run(host=host, port=port, debug=False)
