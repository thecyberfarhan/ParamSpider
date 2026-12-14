"""Scenarios: ParamSpider used the way people chain it with other tools.

The archive is mocked, so these run offline: each test feeds a fixed Wayback answer and checks
what reaches stdout and the result files.
"""
import sys

import pytest

from paramspider import client, main as ps

ARCHIVE = """https://example.com/search?q=shoes&page=2
https://example.com/search?page=3&q=boots
https://example.com/profile?user[name]=bob&user[id]=7
https://example.com/logo.png?v=3
http://example.com:80/login?next=/home#top
https://example.com/about
"""


class FakeResponse:
    text = ARCHIVE


@pytest.fixture
def archive(monkeypatch, tmp_path):
    calls = []

    def fake_fetch(url, proxy, timeout=30):
        calls.append(url)
        return FakeResponse()
    monkeypatch.setattr(client, "fetch_url_content", fake_fetch)
    monkeypatch.chdir(tmp_path)
    return calls


def run(monkeypatch, *argv):
    monkeypatch.setattr(sys, "argv", ["paramspider", *argv])
    ps.main()


def test_stream_mode_prints_only_urls_so_it_can_be_piped(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s")
    out = capsys.readouterr().out.strip().splitlines()
    assert out and all(line.startswith(("http://", "https://")) for line in out), out


def test_custom_placeholder_reaches_the_output_unencoded(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s", "-p", "{{x}}")
    out = capsys.readouterr().out
    assert "q={{x}}" in out and "%7B" not in out


def test_array_parameter_names_keep_their_brackets(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s")
    out = capsys.readouterr().out
    assert "user[id]=FUZZ&user[name]=FUZZ" in out


def test_same_parameters_in_a_different_order_are_one_result(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s")
    out = capsys.readouterr().out.splitlines()
    assert sum(1 for line in out if "/search?" in line) == 1


def test_default_port_and_fragment_are_dropped(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s")
    assert "http://example.com/login?next=FUZZ" in capsys.readouterr().out.splitlines()


def test_full_url_as_domain_is_normalised(archive, monkeypatch, tmp_path):
    run(monkeypatch, "-d", "https://Example.com/")
    assert (tmp_path / "results" / "example.com.txt").exists()
    assert "url=example.com/*" in archive[0]


def test_subdomains_and_output_dir(archive, monkeypatch, tmp_path):
    run(monkeypatch, "-d", "example.com", "--subs", "-o", "out")
    assert "url=*.example.com/*" in archive[0]
    assert (tmp_path / "out" / "example.com.txt").exists()


def test_extension_filter_can_be_replaced(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-s", "-e", "none")
    assert "logo.png?v=FUZZ" in capsys.readouterr().out


def test_quiet_mode_has_no_banner(archive, monkeypatch, capsys):
    run(monkeypatch, "-d", "example.com", "-q")
    err = capsys.readouterr().err
    assert "0xasm0d3us" not in err and "[INFO]" not in err


def test_list_input_is_normalised_deduplicated_and_ordered(archive, monkeypatch, tmp_path):
    (tmp_path / "domains.txt").write_text("# targets\nhttps://b.example/\nA.example\na.example\n\n")
    run(monkeypatch, "-l", "domains.txt", "-q")
    assert [u.split("url=")[1].split("/")[0] for u in archive] == ["a.example", "b.example"]
