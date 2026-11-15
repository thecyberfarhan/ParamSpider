# ParamSpider

> Mines a domain's Wayback Machine history for every URL that ever carried a query parameter, so you have a fuzzing list without sending a single request to the live target.

![Python](https://img.shields.io/badge/-Python-3776AB?style=flat-square&logo=python&logoColor=white)
![Fork](https://img.shields.io/badge/-fork-B4232C?style=flat-square)
![CI](https://github.com/thecyberfarhan/ParamSpider/actions/workflows/tests.yml/badge.svg)

## At a glance

| | |
| --- | --- |
| **Kind** | Fork |
| **Status** | Active |
| **Language** | Python |
| **Requires** | Python 3.10+ |
| **License** | MIT |
| **Upstream** | devanshbatham/ParamSpider |
| **Scope** | Authorized testing only |

## Why

Before fuzzing or exploiting an endpoint, it helps to know which parameters it has ever accepted,
without announcing yourself by probing it directly. ParamSpider pulls every archived URL for a
domain from the Wayback Machine, strips out the noise (images, fonts, duplicate paths) and
normalises every parameter value to a placeholder, leaving a clean, fuzzable URL list built
entirely from passive data. This fork keeps that approach and fixes the parts that quietly lost
data or killed a whole run over one bad domain.

## What this shows

- Recon and enumeration: passive parameter discovery from archived data is a real step I use
  before active testing, not just a script I read.
- Finding a logic bug that silently loses data, not just a crash: `parse_qs()` dropping every
  empty-value parameter doesn't error or print a warning, it just returns a shorter dict. Caught
  by comparing its output against the raw query string. See [What changed](#what-changed).
- Fixing a failure mode that only shows up at the scale the tool is meant for: one unresponsive
  domain in a 500-domain list used to take the other 499 down with it.

## Requirements

- Python 3.10 or newer (CI runs 3.10, 3.12 and 3.13; also run by hand on 3.13 and 3.14)
- `requests`, `colorama` (see `requirements.txt`)
- Tried on: Arch Linux

## Install

### Arch Linux

```bash
sudo pacman -S --needed python python-pip git
git clone https://github.com/thecyberfarhan/ParamSpider.git
cd ParamSpider
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

### Kali Linux, Parrot OS

```bash
sudo apt update && sudo apt install -y python3 python3-pip python3-venv git
git clone https://github.com/thecyberfarhan/ParamSpider.git
cd ParamSpider
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

Check it worked:

```bash
paramspider -h
```

The virtual environment only needs activating in the shell you use it from. Run `deactivate`, or
open a new terminal, to leave it.

## Usage

### Mine one domain

```bash
paramspider -d example.com
```

Writes every parameterised URL found for the domain to `results/example.com.txt`.

### Mine a list of domains

```bash
paramspider -l domains.txt
```

One domain per line. A domain the archive never answers is now skipped, not fatal to the rest of
the list.

### Watch the URLs as they're found

```bash
paramspider -d example.com -s
```

### Route through a proxy

```bash
paramspider -d example.com --proxy '127.0.0.1:8080'
```

### Use a reflection marker instead of FUZZ

```bash
paramspider -d example.com -p '"><h1>reflection</h1>'
```

Useful for a quick manual XSS sweep over the output file.

### Give the archive more time to answer

```bash
paramspider -d example.com -T 60
```

## Options

| Flag | What it does | Default |
| --- | --- | --- |
| `-d DOMAIN` | Domain to mine | none |
| `-l FILE` | File of domains, one per line | none |
| `-s` | Stream found URLs to the terminal as well as the file | off |
| `--proxy URL` | Route requests through a proxy | none |
| `-p`, `--placeholder VALUE` | Replaces every parameter's value in the output | `FUZZ` |
| `-T`, `--timeout SECONDS` | Per-request timeout | `30` |

## Example output

Against a domain with three archived URLs (one an image, one with two empty-value parameters):

```text
[INFO] Fetching URLs for example.com
[INFO] Found 3 URLs for example.com
[INFO] Cleaning URLs for example.com
[INFO] Found 2 URLs after cleaning
[INFO] Extracting URLs with parameters
https://example.com/profile?id=FUZZ&debug=FUZZ
https://example.com/search?q=FUZZ&token=FUZZ
[INFO] Saved cleaned URLs to results/example.com.txt
```

`logo.png?v=2` was dropped as a static asset; `debug` and `token`, both archived with empty
values, are kept.

## What it checks

ParamSpider doesn't check anything itself; it's a collector. What it does to each archived URL:

| Step | What happens |
| --- | --- |
| Fetch | Every URL the Wayback Machine has ever archived for the domain, via the CDX API |
| Drop static assets | Any URL whose path ends in an image, font, stylesheet, script or document extension |
| Normalise | The port stripped if it's the scheme's default, every parameter value replaced with the placeholder |
| Dedupe | Identical normalised URLs collapsed to one, duplicate parameter names on one URL collapsed to one |
| Keep only parameterised URLs | A URL with no `?` is dropped from the output file |

## How it works

For a domain, it queries `web.archive.org`'s CDX API for every URL ever captured under
`domain/*`, which can be hundreds of thousands of entries for a large or old site. Each URL is
parsed, static-asset extensions are filtered out, and every query parameter's value is replaced
with the placeholder so that two archived requests to the same endpoint with different real
values collapse into one fuzzable template.

## Comparison

| | Upstream `devanshbatham/ParamSpider` | This fork |
| --- | --- | --- |
| A parameter with no value (`?token=&id=1`) | Silently dropped; only `id` survives | Kept, same as every other parameter |
| Request timeout | None; a slow or unresponsive archive.org request hangs forever | `-T/--timeout`, default 30s |
| `-l domains.txt` when one domain's request fails after all retries | `sys.exit()` kills the whole run, including every domain still queued | That domain is skipped and logged; the rest of the list still runs |
| Output file order | Arbitrary (`set()` iteration order); differs between identical runs | Sorted, same input always produces the same file |
| Automated tests | None | 9 tests, run in CI |

## What changed

### Fixed: empty-value parameters silently dropped

`clean_urls()` ran every URL's query string through `urllib.parse.parse_qs()`, which excludes any
key whose value is empty by default. `?token=&id=1` became `{'id': ['1']}`, and `token` never
appeared anywhere in the output — no error, no warning, just a parameter discovery tool that
fails at discovering a parameter. Reproduced by feeding `clean_urls()` a URL with an empty-value
parameter and checking it was missing from the result. Replaced `parse_qs()` with
`parse_qsl(..., keep_blank_values=True)`.

### Fixed: no request timeout

`client.fetch_url_content()` called `requests.get()` with no `timeout`, so a request to
archive.org's CDX endpoint that hung (which it does in practice; the endpoint is slow and
sometimes unresponsive) blocked indefinitely with no way to recover. Reproduced against a local
server that never responds: without a timeout the call hangs; with one it raises and the function
retries instead of hanging forever. `-T/--timeout` (default 30s) is threaded through from the CLI.

### Fixed: one failed domain killing the entire `-l` run

After exhausting its retries, `fetch_url_content()` called `sys.exit()`, which a caller has no way
to catch or recover from: `-l domains.txt` with 500 domains where even one was unreachable killed
the process and silently abandoned every domain still queued behind it. Reproduced with a mocked
two-domain run where the first domain always fails: upstream never reaches the second domain.
`fetch_url_content()` now returns `None` on exhausted retries, and `fetch_and_clean_urls()` logs
and skips that domain instead of crashing.

### Fixed: non-deterministic output order

`clean_urls()` built its result in a `set()` and returned `list(cleaned_urls)`, whose iteration
order is arbitrary and can differ between two runs over the exact same input, which makes the
output hard to diff or deduplicate against a previous scan. It now returns `sorted(cleaned_urls)`.

### Housekeeping

The ASCII-art banner was a plain triple-quoted string containing `\/`, an invalid escape sequence
that Python warns about on every run (`SyntaxWarning: invalid escape sequence`). Made it a raw
string.

## Testing

```bash
pip install -r requirements.txt pytest
pytest -q
```

9 tests. A local HTTP server backs the timeout/retry tests (one endpoint that never responds, one
that always 500s); the URL-cleaning tests run with no network access. GitHub Actions runs them on
Python 3.10, 3.12 and 3.13.

## Limitations

- Entirely passive: a parameter that was never crawled by the Wayback Machine won't be found.
  Pair it with active tools (Arjun, in this list) for parameters the archive never saw.
- Domain names from `-l`'s file aren't validated or normalised beyond lower-casing and stripping
  a leading scheme; a line with a path or query string on it is passed to the CDX API as-is.
- Retries use a fixed 5-second backoff with no rate-limit (`429`) awareness; a heavily
  rate-limited run just retries at the same pace.

## Responsible use

Only use discovered parameters against systems you own or have written permission to test.
ParamSpider itself only talks to the Wayback Machine, never the target domain.

## Credits

Built on [devanshbatham/ParamSpider](https://github.com/devanshbatham/ParamSpider) by Devansh
Batham. Upstream's Wayback-mining approach and URL-cleaning logic are theirs. The fixes and tests
above are in this fork.

## License

MIT, the same as upstream. See [LICENSE](LICENSE).
