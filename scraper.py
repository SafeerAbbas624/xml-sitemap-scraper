import csv
import os
import re
import time
import datetime
import urllib.parse
from bs4 import BeautifulSoup
from seleniumbase import Driver

# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

def fetch_sitemap_urls(driver: "Driver", sitemap_url: str) -> list[str]:
    """
    Fetch and parse a sitemap (or sitemap index) using the browser so that
    bot-detection / 403 blocks on the XML endpoint are avoided.
    Returns a deduplicated ordered list of page URLs.
    """
    print(f"\n[Sitemap] Fetching: {sitemap_url}")
    driver.get(sitemap_url)
    time.sleep(3)  # let Chrome finish rendering the XML

    # ── Approach 1: JS DOM query (works when Chrome renders XML tree) ────────
    # Chrome parses XML into a real DOM; <loc> elements are accessible via JS.
    locs: list[str] = driver.execute_script(
        "return Array.from(document.querySelectorAll('loc')).map(el => el.textContent.trim())"
    ) or []

    # ── Approach 2: XHR fetch from within same origin ────────────────────────
    if not locs:
        print("    [Fallback] DOM query empty, trying in-page XHR…")
        raw = driver.execute_script(
            """
            try {
                var xhr = new XMLHttpRequest();
                xhr.open('GET', arguments[0], false);
                xhr.send(null);
                return xhr.responseText;
            } catch(e) { return ''; }
            """,
            sitemap_url,
        ) or ""
        if raw.strip():
            locs = re.findall(r"<loc>\s*(https?://[^\s<]+)\s*</loc>", raw)

    # ── Approach 3: page_source regex ────────────────────────────────────────
    if not locs:
        print("    [Fallback] XHR empty, parsing page_source…")
        raw = driver.page_source
        raw = raw.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")
        locs = re.findall(r"<loc>\s*(https?://[^\s<]+)\s*</loc>", raw)

    if not locs:
        print("    [Warn] No <loc> URLs found in sitemap.")
        return []

    # Check if it's a sitemap index (locs point to other sitemaps)
    # Heuristic: if locs contain ".xml", recurse
    first_loc = locs[0]
    if first_loc.endswith(".xml") or "sitemap" in first_loc.lower():
        print(f"    [Index] {len(locs)} child sitemaps found, recursing…")
        all_urls: list[str] = []
        for child_url in locs:
            all_urls.extend(fetch_sitemap_urls(driver, child_url))
        return list(dict.fromkeys(all_urls))

    print(f"    [Sitemap] {len(locs)} URLs found.")
    return list(dict.fromkeys(locs))


def build_csv_filename(sitemap_url: str) -> str:
    """Build a timestamped CSV filename derived from the sitemap domain."""
    parsed = urllib.parse.urlparse(sitemap_url)
    domain = parsed.netloc.replace("www.", "").replace(".", "_")
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{domain}_{stamp}.csv"


def clean_text(text: str) -> str:
    """Strip extra whitespace and newlines from extracted text."""
    return re.sub(r"\s+", " ", text).strip() if text else ""


# ─────────────────────────────────────────────
# PAGE SCRAPER
# ─────────────────────────────────────────────

CSV_HEADERS = [
    "URL",
    "Title Tag",
    "Title Characters Count",
    "Meta Description",
    "Meta Description Characters Count",
    "H1 Tag",
    "H2 Tag 1",
    "H2 Tag 2",
    "Remaining H2s",
]


def scrape_page(driver: Driver, url: str, retries: int = 10) -> dict | None:
    """Load a page and extract SEO fields. Retries up to `retries` times on failure."""
    for attempt in range(1, retries + 1):
        try:
            driver.get(url)
            # Give JS-heavy pages a moment to settle
            time.sleep(2)
            html = driver.page_source
            soup = BeautifulSoup(html, "html.parser")

            # ── Title ──────────────────────────────
            title_tag = soup.find("title")
            title = clean_text(title_tag.get_text()) if title_tag else ""

            # ── Meta Description ───────────────────
            meta_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
            meta_desc = clean_text(meta_tag.get("content", "")) if meta_tag else ""

            # ── H1 ─────────────────────────────────
            h1_tag = soup.find("h1")
            h1 = clean_text(h1_tag.get_text()) if h1_tag else ""

            # ── H2s ────────────────────────────────
            h2_tags = [clean_text(h.get_text()) for h in soup.find_all("h2")]
            h2_1 = h2_tags[0] if len(h2_tags) > 0 else ""
            h2_2 = h2_tags[1] if len(h2_tags) > 1 else ""
            remaining_h2s = "\n".join(h2_tags[2:]) if len(h2_tags) > 2 else ""

            return {
                "URL": url,
                "Title Tag": title,
                "Title Characters Count": len(title),
                "Meta Description": meta_desc,
                "Meta Description Characters Count": len(meta_desc),
                "H1 Tag": h1,
                "H2 Tag 1": h2_1,
                "H2 Tag 2": h2_2,
                "Remaining H2s": remaining_h2s,
            }

        except Exception as exc:
            print(f"    [Attempt {attempt}/{retries}] Error on {url}: {exc}")
            if attempt < retries:
                time.sleep(3)
            else:
                print(f"    [SKIP] All {retries} attempts failed for: {url}")
                return None


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main():
    sitemap_url = input("\nEnter the XML sitemap URL: ").strip()
    if not sitemap_url:
        print("No URL provided. Exiting.")
        return

    # ── Prepare CSV ──────────────────────────
    script_dir = os.path.dirname(os.path.abspath(__file__))
    csv_filename = build_csv_filename(sitemap_url)
    csv_path = os.path.join(script_dir, csv_filename)

    # ── Launch Browser first (UC mode, stays open) ─
    print("[Browser] Launching SeleniumBase UC mode...")
    driver = Driver(uc=True)

    # ── Fetch all URLs from sitemap via browser ──
    urls = fetch_sitemap_urls(driver, sitemap_url)
    total = len(urls)
    if total == 0:
        print("No URLs found in the sitemap. Exiting.")
        return
    print(f"\n[Ready] {total} URLs to scrape.\n")

    scraped = 0
    skipped = 0

    try:
        with open(csv_path, "w", newline="", encoding="utf-8") as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=CSV_HEADERS)
            writer.writeheader()
            csvfile.flush()

            for idx, url in enumerate(urls, start=1):
                print(f"[{idx}/{total}] Scraping: {url}")
                row = scrape_page(driver, url)

                if row is None:
                    skipped += 1
                    # Write a partial row so the URL is still recorded
                    writer.writerow({
                        "URL": url,
                        "Title Tag": "ERROR",
                        "Title Characters Count": "",
                        "Meta Description": "ERROR",
                        "Meta Description Characters Count": "",
                        "H1 Tag": "",
                        "H2 Tag 1": "",
                        "H2 Tag 2": "",
                        "Remaining H2s": "",
                    })
                else:
                    writer.writerow(row)
                    scraped += 1

                # Flush after every row — no data loss on crash
                csvfile.flush()

    except KeyboardInterrupt:
        print("\n[Stopped] KeyboardInterrupt received. CSV saved up to this point.")

    print(f"\n{'─'*60}")
    print(f"  Done!  Scraped: {scraped}  |  Skipped/Error: {skipped}")
    print(f"  Output: {csv_path}")
    print(f"{'─'*60}")
    print("\n[Browser] Left open as requested. Close it manually when done.")


if __name__ == "__main__":
    main()
