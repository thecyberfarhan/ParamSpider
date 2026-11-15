import os
from unittest.mock import patch

import pytest

from paramspider import client, main


# -- clean_urls(): parse_qs() silently dropped any parameter with an empty
# value ("?token=&id=1" lost 'token' entirely), which is exactly the kind of
# parameter a discovery tool exists to report. --------------------------

def test_clean_urls_keeps_empty_value_parameters():
    urls = ['https://example.com/search?token=&debug=1&q=test']
    result = main.clean_urls(urls, main.HARDCODED_EXTENSIONS, 'FUZZ')
    assert len(result) == 1
    assert 'token=FUZZ' in result[0]
    assert 'debug=FUZZ' in result[0]
    assert 'q=FUZZ' in result[0]


def test_clean_urls_drops_extensioned_urls():
    urls = ['https://example.com/logo.png?x=1', 'https://example.com/page?x=1']
    result = main.clean_urls(urls, main.HARDCODED_EXTENSIONS, 'FUZZ')
    assert len(result) == 1
    assert 'page' in result[0]


def test_clean_urls_output_is_sorted():
    # a plain set() iterates in an arbitrary order; two calls with the same
    # input used to be able to write results/*.txt in a different order
    urls = ['https://z.example.com/p?a=1', 'https://a.example.com/p?a=1', 'https://m.example.com/p?a=1']
    result = main.clean_urls(urls, main.HARDCODED_EXTENSIONS, 'FUZZ')
    assert result == sorted(result)


# -- fetch_url_content(): no timeout meant a single unresponsive request
# (archive.org's CDX endpoint is often slow) blocked forever; exhausting
# retries called sys.exit(), killing the whole process instead of letting
# the caller move on to the next domain. ----------------------------------

def test_fetch_url_content_returns_response_on_success(server):
    response = client.fetch_url_content(server + '/cdx', None, timeout=5)
    assert response is not None
    assert response.status_code == 200


def test_fetch_url_content_times_out_instead_of_hanging_forever(server):
    with patch('paramspider.client.time.sleep'):  # skip the real 5s backoff between retries
        response = client.fetch_url_content(server + '/hang', None, timeout=0.2)
    assert response is None  # would have hung for 5s * MAX_RETRIES with no timeout


def test_fetch_url_content_returns_none_instead_of_exiting_process(server):
    with patch('paramspider.client.time.sleep'):
        response = client.fetch_url_content(server + '/fail', None, timeout=5)
    assert response is None  # used to be sys.exit(), which a caller can't recover from


# -- fetch_and_clean_urls(): a domain the archive never answers used to take
# the whole process down with it via sys.exit() inside fetch_url_content.
# It should be skipped instead, so -l's remaining domains still run. ------

def test_fetch_and_clean_urls_skips_a_failed_domain_without_crashing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch('paramspider.client.fetch_url_content', return_value=None):
        main.fetch_and_clean_urls('dead.example.com', main.HARDCODED_EXTENSIONS, False, None, 'FUZZ')
    assert not os.path.exists('results/dead.example.com.txt')


def test_fetch_and_clean_urls_writes_results_for_a_working_domain(tmp_path, monkeypatch, server):
    monkeypatch.chdir(tmp_path)

    class FakeResponse:
        text = 'https://example.com/a?id=1&token=\nhttps://example.com/b.png?x=1\n'

    with patch('paramspider.client.fetch_url_content', return_value=FakeResponse()):
        main.fetch_and_clean_urls('example.com', main.HARDCODED_EXTENSIONS, False, None, 'FUZZ')
    with open('results/example.com.txt') as f:
        content = f.read()
    assert 'token=FUZZ' in content  # the empty-value fix, end to end through the file
    assert '.png' not in content  # the extension filter still works


def test_two_domains_one_failing_does_not_abort_the_other(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    class FakeResponse:
        text = 'https://ok.example.com/x?a=1\n'

    def fake_fetch(url, proxy, timeout=30):
        return None if 'faildomain' in url else FakeResponse()

    with patch('paramspider.client.fetch_url_content', side_effect=fake_fetch):
        for domain in ('faildomain.com', 'ok.example.com'):
            main.fetch_and_clean_urls(domain, main.HARDCODED_EXTENSIONS, False, None, 'FUZZ')
    assert not os.path.exists('results/faildomain.com.txt')
    assert os.path.exists('results/ok.example.com.txt')
