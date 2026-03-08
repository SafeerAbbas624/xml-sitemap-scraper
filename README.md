# XML Sitemap Scraper

A Python scraper that reads an XML sitemap, visits every URL in it, and extracts key SEO metadata — all without being detected as a bot, thanks to **SeleniumBase UC (Undetected-Chrome) mode**.

---

## Features

- Accepts any XML sitemap URL at runtime (prompted via `input()`)
- Handles both **plain sitemaps** and **sitemap index files** (nested XML)
- Fetches the sitemap itself through the real browser (bypasses 403 / Cloudflare protection on the XML endpoint)
- Extracts the following fields for every page:

| Column | Description |
|---|---|
| `URL` | Full page URL |
| `Title Tag` | Contents of `<title>` |
| `Title Characters Count` | Character length of the title |
| `Meta Description` | Contents of `<meta name="description">` |
| `Meta Description Characters Count` | Character length of the meta description |
| `H1 Tag` | First `<h1>` on the page |
| `H2 Tag 1` | First `<h2>` |
| `H2 Tag 2` | Second `<h2>` |
| `Remaining H2s` | All further `<h2>` tags, one per line |

- Writes to a **timestamped CSV** (`domain_YYYYMMDD_HHMMSS.csv`) in the project folder
- **Flushes to disk after every row** — safe to stop mid-run with no data loss
- On error: retries each URL **up to 10 times** (3 s between attempts), then marks it as `ERROR` and moves on
- **Browser is never auto-closed** — close it manually when done

---

## Requirements

- Python 3.11+
- Google Chrome installed

### Python packages

```
seleniumbase
beautifulsoup4
requests
```

Install with:

```bash
pip install seleniumbase beautifulsoup4 requests
```

---

## Usage

```bash
python scraper.py
```

You will be prompted:

```
Enter the XML sitemap URL: https://www.example.com/sitemap.xml
```

The browser opens automatically, scrapes every URL in the sitemap, and saves a CSV like:

```
example_com_20260308_143022.csv
```

### Example — BigRentz product sitemap

```
Enter the XML sitemap URL: https://www.bigrentz.com/sitemaps/product-sitemap1.xml
```

---

## How It Works

```
Input URL
   │
   ▼
Driver(uc=True)  ← SeleniumBase opens real Chrome (undetected)
   │
   ├─ Navigate to sitemap URL
   ├─ Extract <loc> tags via JS DOM query  (3 fallbacks if needed)
   │
   ▼ for each page URL:
   ├─ driver.get(url)
   ├─ wait 2 s for JS to settle
   ├─ parse page_source with BeautifulSoup
   ├─ extract title / meta / h1 / h2s
   └─ write row → flush CSV immediately
```

SeleniumBase UC mode patches ChromeDriver at the binary level so websites cannot detect it via standard bot-detection checks (navigator.webdriver, CDP leak, etc.).

---

## Output CSV Sample

```
URL,Title Tag,Title Characters Count,Meta Description,Meta Description Characters Count,H1 Tag,H2 Tag 1,H2 Tag 2,Remaining H2s
https://www.bigrentz.com/equipment-rentals/forklifts/...,Box Clamp For Forklift Rental | BigRentz,40,"Get your next Box Clamp For Forklift rental...",151,Box Clamp For Forklift,Equipment Overview,Recently Viewed Equipment,
```

---

## Project Structure

```
xml_site_scraper/
├── scraper.py        # Main scraper script
├── requirements.txt  # Python dependencies
└── README.md         # This file
```

---

## Notes

- The scraper waits 2 seconds on each page; for large sitemaps with hundreds of URLs this adds up — tune `time.sleep(2)` inside `scrape_page()` if needed.
- If a page uses heavy client-side rendering and content is missing, increase the sleep or add an explicit `driver.wait_for_element()` call.
- Output CSV is UTF-8 encoded. Open in Excel with **Data → From Text/CSV** and select UTF-8 encoding for correct character display.
