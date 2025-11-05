"""Database connection helper for the Dashboards package.

Central place for DB config and connection. Loading config from environment
variables (DBNAME, DB_USER, DB_PASS, DB_HOST, DB_PORT) is supported and
falls back to the DEFAULT_DB_CONFIG below.
"""
from __future__ import annotations
import os
import psycopg2
from typing import Dict


DEFAULT_DB_CONFIG: Dict[str, str] = {
    "dbname": os.getenv("DBNAME", "Car_Sales"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASS", "iulica"),
    "host": os.getenv("DB_HOST", "localhost"),
    "port": os.getenv("DB_PORT", "5432"),
}


def connect(config: Dict[str, str] | None = None):
    """Return a new psycopg2 connection.

    If config is None, uses DEFAULT_DB_CONFIG (which may be overridden by
    environment variables). The caller is responsible for closing the
    connection.
    """
    cfg = config or DEFAULT_DB_CONFIG
    return psycopg2.connect(**cfg)


def get_config() -> Dict[str, str]:
    """Return the active DB config dict."""
    return dict(DEFAULT_DB_CONFIG)
