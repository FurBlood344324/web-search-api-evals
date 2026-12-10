"""Keyless local web search sampler backed by the `wsc` CLI (webscour).

Install the binary via `cargo install webscour` (MIT, 4 direct Rust crates, no API key).
Optionally point `WEBSEARCH_SEARXNG` at a local SearXNG instance for best coverage.
`wsc` self-throttles live web queries to 1 request/second across processes.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from typing import Any

from evals.samplers.base_samplers.base_sdk_sampler import BaseSDKSampler


class WebscourSampler(BaseSDKSampler):
    """Keyless local web search sampler backed by the `wsc` CLI (webscour)."""

    def __init__(
        self,
        sampler_name: str = "webscour_local",
        api_key: str | None = "keyless",
        timeout: float = 60.0,
        max_retries: int = 2,
        needs_synthesis: bool = True,
        max_results: int = 10,
        deep: bool = False,
        broad: bool = False,
        no_cache: bool = True,
        wsc_bin: str = "wsc",
        max_concurrency: int = 2,
    ) -> None:
        self.max_results = max_results
        self.deep = deep
        self.broad = broad
        self.no_cache = no_cache
        self.wsc_bin = wsc_bin
        super().__init__(
            sampler_name=sampler_name,
            api_key=api_key or "keyless",
            timeout=timeout,
            max_retries=max_retries,
            needs_synthesis=needs_synthesis,
        )
        self.max_concurrency = max_concurrency

    def _initialize_client(self) -> None:
        # Resolve lazily so importing SAMPLERS never fails when `wsc` is absent from PATH.
        self.client = shutil.which(self.wsc_bin)

    def _require_client(self) -> str:
        resolved = self.client or shutil.which(self.wsc_bin)
        if not resolved:
            raise FileNotFoundError(
                f"webscour binary '{self.wsc_bin}' not found on PATH "
                "(install with `cargo install webscour`)"
            )
        self.client = resolved
        return resolved

    def _build_cmd(self, query: str) -> list[str]:
        binary = self.client or self.wsc_bin
        cmd = [binary, "search", query, "--limit", str(self.max_results), "--json"]
        if self.no_cache:
            cmd.append("--no-cache")
        if self.deep:
            cmd.append("--deep")
        elif self.broad:
            cmd.append("--broad")
        return cmd

    def _get_search_results_impl(self, query: str) -> list[dict[str, Any]]:
        self._require_client()
        subproc_timeout = max(5.0, min(self.timeout - 5.0, self.timeout * 0.9))
        try:
            proc = subprocess.run(
                self._build_cmd(query),
                capture_output=True,
                text=True,
                timeout=subproc_timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError(
                f"wsc timed out after {subproc_timeout:.1f}s for query: {query!r}"
            ) from exc
        if proc.returncode == 2 and "no results" in (proc.stderr or "").lower():
            return []
        if proc.returncode != 0:
            err = (proc.stderr or "").strip()
            raise RuntimeError(f"wsc exited {proc.returncode}: {err}")
        raw = proc.stdout.strip()
        if not raw:
            return []
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, list) else []

    def format_results(self, results: Any) -> list[str]:
        """Format rows using Tavily/Parallel `content:` block style."""
        formatted: list[str] = []
        if not isinstance(results, list):
            return formatted
        for row in results:
            if not isinstance(row, dict):
                continue
            url = str(row.get("url") or "").strip()
            if not url:
                continue
            title = str(row.get("title") or "").strip() or url
            snippet = str(row.get("snippet") or "").strip() or title
            formatted.append(f"[{title}]({url})\ncontent: {snippet}\n")
        return formatted
