"""Shared HTTP client: explicit proxy + system CA store.

Some environments set a malformed NO_PROXY (unbracketed IPv6) that
crashes httpx/requests URL parsing, and route traffic through a proxy
with its own CA. Reading the proxy explicitly and using the system CA
store works both there and on a normal home connection.
"""
from __future__ import annotations

import os
import ssl

import httpx


def http_client(timeout: float = 60.0) -> httpx.Client:
    proxy = None
    for var in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        if os.environ.get(var):
            proxy = os.environ[var]
            break
    return httpx.Client(
        timeout=timeout,
        proxy=proxy,
        trust_env=False,
        verify=ssl.create_default_context(),
        headers={"User-Agent": "DrCodeShortsStudio/2.0"},
        follow_redirects=True,
    )
