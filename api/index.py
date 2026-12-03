"""Vercel serverless entry point.

Vercel's Python runtime turns each file under ``api/`` into a function.
This module re-exports the Flask application defined in ``app/web.py`` so
the whole web UI (report page, /screener, /api/*, /health) is served by a
single function; ``vercel.json`` rewrites every path to it and Flask does
the routing.

Deployment-only file — locally, run ``python -m app.web`` instead.
"""

import os
import sys

# Make the project root importable no matter how the runtime loads this
# file, so ``app`` (the project package) resolves.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.web import app  # noqa: E402,F401  (re-exported for the runtime)
