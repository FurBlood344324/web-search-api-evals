"""Offline unit tests for WebscourSampler."""

from __future__ import annotations

import json
import subprocess

import pytest

from evals.samplers.applied_samplers.webscour_sampler import WebscourSampler


def test_init_does_not_fail_when_binary_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: None)
    sampler = WebscourSampler(sampler_name="webscour_local", wsc_bin="missing-wsc")
    assert sampler.client is None
    with pytest.raises(FileNotFoundError):
        sampler._get_search_results_impl("rust async")


def test_build_cmd_and_format_results(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/wsc")
    sampler = WebscourSampler(
        sampler_name="webscour_local_deep",
        max_results=5,
        deep=True,
    )
    cmd = sampler._build_cmd("tokio select")
    assert cmd == [
        "/usr/bin/wsc",
        "search",
        "tokio select",
        "--limit",
        "5",
        "--json",
        "--no-cache",
        "--deep",
    ]
    formatted = sampler.format_results(
        [
            {
                "title": "Tokio",
                "url": "https://tokio.rs/",
                "snippet": "Async runtime for Rust",
            },
            {"title": "URL Only", "url": "https://example.org/", "snippet": ""},
            {"title": "No URL", "url": "", "snippet": "ignored"},
        ]
    )
    assert len(formatted) == 2
    assert (
        "[Tokio](https://tokio.rs/)\ncontent: Async runtime for Rust\n" == formatted[0]
    )
    assert "[URL Only](https://example.org/)\ncontent: URL Only\n" == formatted[1]


def test_get_search_results_handles_json_and_exit_two(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("shutil.which", lambda _name: "/usr/bin/wsc")
    sampler = WebscourSampler(sampler_name="webscour_local")

    payload = json.dumps(
        [{"title": "Doc", "url": "https://docs.rs/ureq", "snippet": "HTTP client"}]
    )
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_a, **_kw: subprocess.CompletedProcess(
            [], 0, stdout=payload, stderr=""
        ),
    )
    rows = sampler._get_search_results_impl("ureq")
    assert len(rows) == 1 and rows[0]["url"] == "https://docs.rs/ureq"

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_a, **_kw: subprocess.CompletedProcess(
            [], 2, stdout="", stderr="no results\n"
        ),
    )
    assert sampler._get_search_results_impl("nothing") == []
