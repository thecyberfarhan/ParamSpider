import argparse
import os
import sys
import logging
import colorama
from colorama import Fore, Style
from . import client  # Importing client from a module named "client"
from urllib.parse import urlparse, parse_qsl, quote

yellow_color_code = "\033[93m"
reset_color_code = "\033[0m"

colorama.init(autoreset=True)  # Initialize colorama for colored terminal output

log_format = '%(message)s'
logging.basicConfig(format=log_format, level=logging.INFO, stream=sys.stderr)
logging.getLogger('').handlers[0].setFormatter(logging.Formatter(log_format))

HARDCODED_EXTENSIONS = [
    ".jpg", ".jpeg", ".png", ".gif", ".pdf", ".svg", ".json",
    ".css", ".js", ".webp", ".woff", ".woff2", ".eot", ".ttf", ".otf", ".mp4", ".txt"
]

def has_extension(url, extensions):
    """
    Check if the URL has a file extension matching any of the provided extensions.

    Args:
        url (str): The URL to check.
        extensions (list): List of file extensions to match against.

    Returns:
        bool: True if the URL has a matching extension, False otherwise.
    """
    parsed_url = urlparse(url)
    path = parsed_url.path
    extension = os.path.splitext(path)[1].lower()

    return extension in extensions

def clean_url(url):
    """
    Clean the URL by removing redundant port information for HTTP and HTTPS URLs.

    Args:
        url (str): The URL to clean.

    Returns:
        str: Cleaned URL.
    """
    parsed_url = urlparse(url)
    
    if (parsed_url.port == 80 and parsed_url.scheme == "http") or (parsed_url.port == 443 and parsed_url.scheme == "https"):
        parsed_url = parsed_url._replace(netloc=parsed_url.netloc.rsplit(":", 1)[0])

    return parsed_url.geturl()

def normalize_domain(value):
    """'https://Example.com/path/', 'example.com.', '*.example.com' -> 'example.com'."""
    value = value.strip().lower()
    if "://" in value:
        value = urlparse(value).netloc or value.split("://", 1)[1]
    value = value.split("/", 1)[0].split("?", 1)[0].rstrip(".")
    return value[2:] if value.startswith("*.") else value


def build_query(params, placeholder):
    """Parameter names sorted (so ?a&b and ?b&a are one result), names percent-encoded except
    the [] that array parameters use, and the placeholder inserted exactly as given, so templates
    like {{x}} or FUZZ reach ffuf and nuclei intact."""
    names = sorted({key for key, _ in params})
    return "&".join(f"{quote(name, safe='[]')}={placeholder}" for name in names)


def clean_urls(urls, extensions, placeholder):
    """
    Clean a list of URLs by removing unnecessary parameters and query strings.

    Args:
        urls (list): List of URLs to clean.
        extensions (list): List of file extensions to check against.

    Returns:
        list: List of cleaned URLs.
    """
    cleaned_urls = set()
    for url in urls:
        cleaned_url = clean_url(url)
        if not has_extension(cleaned_url, extensions):
            parsed_url = urlparse(cleaned_url)
            # parse_qs() drops every key whose value is empty (e.g. "?token=&id=1"
            # becomes {'id': ['1']}, silently losing 'token'); parse_qsl() with
            # keep_blank_values=True keeps it, which matters for a tool whose
            # entire job is reporting which parameter names exist
            query_params = parse_qsl(parsed_url.query, keep_blank_values=True)
            cleaned_query = build_query(query_params, placeholder)
            cleaned_url = parsed_url._replace(query=cleaned_query, fragment="").geturl()
            cleaned_urls.add(cleaned_url)
    return sorted(cleaned_urls)

def fetch_and_clean_urls(domain, extensions, stream_output, proxy, placeholder, timeout=30, subs=False, results_dir="results"):
    """
    Fetch and clean URLs related to a specific domain from the Wayback Machine.

    Args:
        domain (str): The domain name to fetch URLs for.
        extensions (list): List of file extensions to check against.
        stream_output (bool): True to stream URLs to the terminal.

    Returns:
        None
    """
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Fetching URLs for {Fore.CYAN + domain + Style.RESET_ALL}")
    scope = f"*.{domain}" if subs else domain
    wayback_uri = f"https://web.archive.org/cdx/search/cdx?url={scope}/*&output=txt&collapse=urlkey&fl=original&page=/"
    response = client.fetch_url_content(wayback_uri, proxy, timeout)
    if response is None:
        # used to be sys.exit() here: one domain that the archive refused to
        # answer (rate limited, unreachable, timed out) killed the whole run,
        # including every other domain still queued behind it in -l's list
        logging.error(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Skipping {Fore.CYAN + domain + Style.RESET_ALL}: no response from the archive")
        return
    urls = response.text.split()
    
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Found {Fore.GREEN + str(len(urls)) + Style.RESET_ALL} URLs for {Fore.CYAN + domain + Style.RESET_ALL}")
    
    cleaned_urls = clean_urls(urls, extensions, placeholder)
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Cleaning URLs for {Fore.CYAN + domain + Style.RESET_ALL}")
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Found {Fore.GREEN + str(len(cleaned_urls)) + Style.RESET_ALL} URLs after cleaning")
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Extracting URLs with parameters")
    
    os.makedirs(results_dir, exist_ok=True)

    result_file = os.path.join(results_dir, f"{domain}.txt")

    with open(result_file, "w") as f:
        for url in cleaned_urls:
            if "?" in url:
                f.write(url + "\n")
                if stream_output:
                    print(url, flush=True)
    
    logging.info(f"{Fore.YELLOW}[INFO]{Style.RESET_ALL} Saved cleaned URLs to {Fore.CYAN + result_file + Style.RESET_ALL}")

def main():
    """
    Main function to handle command-line arguments and start URL mining process.
    """
    log_text = r"""
           
                                      _    __       
   ___  ___ ________ ___ _  ___ ___  (_)__/ /__ ____
  / _ \/ _ `/ __/ _ `/  ' \(_-</ _ \/ / _  / -_) __/
 / .__/\_,_/_/  \_,_/_/_/_/___/ .__/_/\_,_/\__/_/   
/_/                          /_/                    

                              with <3 by @0xasm0d3us           
    """
    colored_log_text = f"{yellow_color_code}{log_text}{reset_color_code}"
    parser = argparse.ArgumentParser(description="Mining URLs from dark corners of Web Archives ")
    parser.add_argument("-d", "--domain", help="Domain name to fetch related URLs for.")
    parser.add_argument("-l", "--list", help="File containing a list of domain names.")
    parser.add_argument("-s", "--stream", action="store_true", help="Stream URLs on the terminal.")
    parser.add_argument("--proxy", help="Set the proxy address for web requests.",default=None)
    parser.add_argument("-p", "--placeholder", help="placeholder for parameter values", default="FUZZ")
    parser.add_argument("-T", "--timeout", type=int, default=30, help="Per-request timeout in seconds. (default: 30)")
    parser.add_argument("--subs", action="store_true", help="Include subdomains (*.domain).")
    parser.add_argument("-o", "--output-dir", default="results", help="Directory for the per-domain result files. (default: results)")
    parser.add_argument("-e", "--exclude-ext", help="Comma-separated extensions to skip, replacing the built-in list (use 'none' to keep everything).")
    parser.add_argument("-q", "--quiet", action="store_true", help="No banner and no progress messages: only the URLs (with -s) and errors.")
    args = parser.parse_args()

    # the banner and progress messages go to stderr so `paramspider -d x -s | httpx` gets only URLs
    if args.quiet:
        logging.getLogger('').setLevel(logging.WARNING)
    else:
        print(colored_log_text, file=sys.stderr)

    if not args.domain and not args.list:
        parser.error("Please provide either the -d option or the -l option.")

    if args.domain and args.list:
        parser.error("Please provide either the -d option or the -l option, not both.")

    if args.list:
        with open(args.list, "r") as f:
            domains = [normalize_domain(line) for line in f if line.strip() and not line.strip().startswith("#")]
            domains = sorted(set(d for d in domains if d))  # remove empty lines and duplicates, stable order
    else:
        # -d used to be taken as typed: 'https://example.com/' produced results/https://example.com/.txt and crashed
        domains = [normalize_domain(args.domain)]

    if args.exclude_ext:
        extensions = [] if args.exclude_ext.strip().lower() == "none" else ["." + e.strip().lower().lstrip(".") for e in args.exclude_ext.split(",") if e.strip()]
    else:
        extensions = HARDCODED_EXTENSIONS

    for domain in domains:
        fetch_and_clean_urls(domain, extensions, args.stream, args.proxy, args.placeholder, args.timeout,
                             subs=args.subs, results_dir=args.output_dir)

if __name__ == "__main__":
    main()