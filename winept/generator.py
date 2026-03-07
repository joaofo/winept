from __future__ import annotations

import argparse
import html
import json
import re
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Callable, Iterable
from urllib.parse import quote_plus
from urllib.request import Request, urlopen

REQUIRED_AGE_TEXT = (
    "To visit this website, you must be of legal drinking and purchasing age in your "
    "country/region. If there is no legal age for consuming alcohol, you must be over 21."
)

BRAND_COLORS = {
    "yellow": "#f7e26b",
    "gold": "#d7b63f",
    "black": "#0f0f10",
    "ivory": "#f7f3e8",
}


def normalize_text(value: object) -> str | None:
    if value is None:
        return None
    text = html.unescape(str(value)).replace("\xa0", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def parse_eur_price(value: object) -> float | None:
    if value is None or value == "":
        return None

    if isinstance(value, (int, float)):
        number = float(value)
        if not number.is_integer() and not (number > 0):
            return None
        if number < 0:
            return None
        return round(number, 2)

    raw = normalize_text(value)
    if raw is None:
        return None

    raw = raw.replace("€", "").replace(" ", "")
    raw = raw.replace("\u202f", "").replace("\u00a0", "")

    last_comma = raw.rfind(",")
    last_dot = raw.rfind(".")

    if last_comma != -1 and last_dot != -1:
        if last_comma > last_dot:
            raw = raw.replace(".", "").replace(",", ".")
        else:
            raw = raw.replace(",", "")
    elif last_comma != -1:
        raw = raw.replace(",", ".")

    cleaned = re.sub(r"[^0-9.\-]", "", raw)

    if not re.search(r"\d", cleaned):
        return None
    if cleaned.count(".") > 1:
        return None
    if cleaned.count("-") > 1:
        return None
    if "-" in cleaned and not cleaned.startswith("-"):
        return None

    try:
        number = float(cleaned)
    except ValueError:
        return None

    if number < 0:
        return None

    return round(number, 2)


REGION_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bpen[ií]nsula de set[úu]bal\b", re.IGNORECASE), "Península de Setúbal"),
    (re.compile(r"\bvinho verde\b", re.IGNORECASE), "Vinho Verde"),
    (re.compile(r"\bdouro\b", re.IGNORECASE), "Douro"),
    (re.compile(r"\bd[aã]o\b", re.IGNORECASE), "Dão"),
    (re.compile(r"\balentejo\b", re.IGNORECASE), "Alentejo"),
    (re.compile(r"\btejo\b", re.IGNORECASE), "Tejo"),
    (re.compile(r"\bbairrada\b", re.IGNORECASE), "Bairrada"),
    (re.compile(r"\blisboa\b", re.IGNORECASE), "Lisboa"),
    (re.compile(r"\bset[úu]bal\b", re.IGNORECASE), "Setúbal"),
    (re.compile(r"\btr[aá]s[- ]os[- ]montes\b", re.IGNORECASE), "Trás-os-Montes"),
    (re.compile(r"\bbeira interior\b", re.IGNORECASE), "Beira Interior"),
    (re.compile(r"\balgarve\b", re.IGNORECASE), "Algarve"),
    (re.compile(r"\bmadeira\b", re.IGNORECASE), "Madeira"),
    (re.compile(r"\bporto\b", re.IGNORECASE), "Porto"),
    (re.compile(r"\brioja\b", re.IGNORECASE), "Rioja"),
    (re.compile(r"\bbordeaux\b", re.IGNORECASE), "Bordeaux"),
    (re.compile(r"\b(?:burgundy|borgonha)\b", re.IGNORECASE), "Burgundy"),
    (re.compile(r"\bchampagne\b", re.IGNORECASE), "Champagne"),
]


def infer_region_terroir(*texts: object) -> str | None:
    for value in texts:
        normalized = normalize_text(value)
        if not normalized:
            continue
        for pattern, label in REGION_PATTERNS:
            if pattern.search(normalized):
                return label
    return None


def compute_category_stats(rows: Iterable[dict]) -> list[dict]:
    grouped: dict[str, dict] = defaultdict(lambda: {"count_products": 0, "prices": []})

    for row in rows:
        category = normalize_text(row.get("category")) or "Other"
        grouped[category]["count_products"] += 1
        price = parse_eur_price(row.get("price_eur"))
        if price is not None:
            grouped[category]["prices"].append(price)

    result: list[dict] = []
    for category, values in grouped.items():
        prices = values["prices"]
        if prices:
            min_price = round(min(prices), 2)
            max_price = round(max(prices), 2)
            avg_price = round(sum(prices) / len(prices), 2)
        else:
            min_price = None
            max_price = None
            avg_price = None

        result.append(
            {
                "category": category,
                "count_products": values["count_products"],
                "min_price_eur": min_price,
                "max_price_eur": max_price,
                "avg_price_eur": avg_price,
            }
        )

    def _sort_key(item: dict):
        avg = item["avg_price_eur"]
        avg_key = -(avg if isinstance(avg, (int, float)) else -1)
        return (-item["count_products"], avg_key, item["category"])

    result.sort(key=_sort_key)
    return result


def _fetch_text(url: str, timeout: int = 30) -> str:
    request = Request(url, headers={"user-agent": "Mozilla/5.0 (compatible; winept-bot/1.0)"})
    with urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def _fetch_with_retry(url: str, attempts: int = 3, fetcher: Callable[[str], str] = _fetch_text) -> str:
    last_error: Exception | None = None
    for _ in range(max(1, attempts)):
        try:
            return fetcher(url)
        except Exception as exc:  # pragma: no cover - network retries
            last_error = exc
    raise RuntimeError(f"Failed to fetch URL after {attempts} attempts: {url}") from last_error


def extract_barcode(text: str | None) -> str | None:
    if not text:
        return None
    match = re.search(r"(?:gtin13|sku|EAN[:\s<]*)(?:\"|>|\s)*([0-9]{8,14})", text, re.IGNORECASE)
    if match:
        return match.group(1)
    match = re.search(r"[?&]ean=([0-9]{8,14})", text, re.IGNORECASE)
    if match:
        return match.group(1)
    return None


def scrape_continente(query: str = "vinho", max_pages: int = 4, page_size: int = 120) -> list[dict]:
    rows_by_id: dict[str, dict] = {}

    for page in range(max_pages):
        start = page * page_size
        url = (
            "https://www.continente.pt/on/demandware.store/Sites-continente-Site/default/"
            f"Search-ShowAjax?cgid=col-produtos&q={quote_plus(query)}&sz={page_size}&start={start}"
        )
        html_text = _fetch_with_retry(url)
        matches = re.findall(r"data-product-tile-impression='([^']+)'", html_text)
        if not matches:
            break

        for raw in matches:
            try:
                product = json.loads(html.unescape(raw))
            except Exception:
                continue

            product_id = str(product.get("id", "")).strip()
            if not product_id:
                continue

            rows_by_id[product_id] = {
                "retailer": "continente",
                "source": "continente.pt",
                "retailer_product_code": product_id,
                "legacy_product_id": f"continente:{product_id}",
                "product_name": normalize_text(product.get("name")),
                "brand": normalize_text(product.get("brand")),
                "category": normalize_text(product.get("category")),
                "price_eur": parse_eur_price(product.get("price")),
                "query": query,
                "product_url": (
                    "https://www.continente.pt/on/demandware.store/Sites-continente-Site/default/"
                    f"Product-Variation?pid={quote_plus(product_id)}"
                ),
                "barcode": None,
            }

    for product_id, row in rows_by_id.items():
        try:
            detail = _fetch_with_retry(row["product_url"])
            row["barcode"] = extract_barcode(detail)
        except Exception:  # pragma: no cover - network fallback
            row["barcode"] = None

    return list(rows_by_id.values())


def scrape_elcorteingles(query: str = "vinho") -> list[dict]:
    url = f"https://www.elcorteingles.pt/supermercado/pesquisar/?term={quote_plus(query)}"
    html_text = _fetch_with_retry(url)
    tiles = re.findall(r"<div class=\" grid-item\s+product_tile[\s\S]*?<\/h3>", html_text)

    seen: dict[str, dict] = {}

    for block in tiles:
        id_match = re.search(r"data-product-id=\"([0-9]+)_*\"", block, re.IGNORECASE)
        if not id_match:
            continue

        code = str(id_match.group(1))
        if code in seen:
            continue

        product_name = None
        brand = None
        category = None
        price_eur = None

        json_match = re.search(r"data-json=\"([\s\S]*?)\"data-product-stock", block, re.IGNORECASE)
        if json_match:
            try:
                item = json.loads(html.unescape(json_match.group(1)))
                product_name = normalize_text(item.get("name"))
                brand = normalize_text(item.get("brand"))
                category_value = item.get("category")
                if isinstance(category_value, list):
                    category_value = "/".join(str(part) for part in category_value)
                category = normalize_text(category_value)
                price_eur = parse_eur_price(item.get("price", {}).get("final"))
            except Exception:
                pass

        link_match = re.search(
            r"<a href=\"(\/supermercado\/[^\"]+)\"[^>]*class=\"event js-product-link\"",
            block,
            re.IGNORECASE,
        )
        relative = link_match.group(1) if link_match else None
        product_url = f"https://www.elcorteingles.pt{relative}" if relative else None

        seen[code] = {
            "retailer": "elcorteingles",
            "source": "elcorteingles.pt",
            "retailer_product_code": code,
            "legacy_product_id": f"elcorteingles:{code}",
            "product_name": product_name,
            "brand": brand,
            "category": category,
            "price_eur": price_eur,
            "query": query,
            "product_url": product_url,
            "barcode": None,
        }

    for row in seen.values():
        if not row.get("product_url"):
            continue
        try:
            detail = _fetch_with_retry(row["product_url"])
            row["barcode"] = extract_barcode(detail)
        except Exception:  # pragma: no cover
            row["barcode"] = None

    return list(seen.values())


def scrape_wines(query: str = "vinho") -> list[dict]:
    now_iso = datetime.now(timezone.utc).isoformat()
    now_date = now_iso[:10]
    rows = []

    collected: list[dict] = []
    for scraper in (scrape_continente, scrape_elcorteingles):
        try:
            collected.extend(scraper(query=query))
        except Exception:
            continue

    for row in collected:
        row = dict(row)
        row["snapshot_ts"] = now_iso
        row["snapshot_date"] = now_date
        rows.append(row)

    return rows


def build_daily_payload(rows: list[dict], snapshot_date: str | None = None, generated_at: str | None = None) -> dict:
    generated_at = generated_at or datetime.now(timezone.utc).isoformat()
    snapshot_date = snapshot_date or generated_at[:10]

    normalized_rows = []
    for row in rows:
        explicit_region = normalize_text(row.get("regiao") or row.get("region") or row.get("terroir"))
        inferred_region = explicit_region or infer_region_terroir(row.get("product_name"), row.get("category"))

        normalized_rows.append(
            {
                **row,
                "product_name": normalize_text(row.get("product_name")),
                "brand": normalize_text(row.get("brand")),
                "category": normalize_text(row.get("category")),
                "regiao": inferred_region,
                "price_eur": parse_eur_price(row.get("price_eur")),
            }
        )

    normalized_rows.sort(
        key=lambda x: (
            x.get("retailer", ""),
            x.get("category") or "",
            x.get("product_name") or "",
        )
    )

    category_stats = compute_category_stats(normalized_rows)
    available_prices = [x["price_eur"] for x in normalized_rows if x.get("price_eur") is not None]
    retailers = sorted({x.get("retailer", "") for x in normalized_rows if x.get("retailer")})

    payload = {
        "generated_at": generated_at,
        "snapshot_date": snapshot_date,
        "summary": {
            "total_products": len(normalized_rows),
            "priced_products": len(available_prices),
            "retailers": retailers,
            "min_price_eur": round(min(available_prices), 2) if available_prices else None,
            "max_price_eur": round(max(available_prices), 2) if available_prices else None,
        },
        "category_stats": category_stats,
        "rows": normalized_rows,
    }

    return payload


def _fmt_price(value: float | None) -> str:
    if value is None:
        return "—"
    return f"€{value:,.2f}".replace(",", " ")


def render_daily_report_html(payload: dict, lang: str, attribution_name: str) -> str:
    is_pt = lang.lower().startswith("pt")
    title = (
        f"Wine PT — Relatório diário {payload['snapshot_date']}"
        if is_pt
        else f"Wine PT — Daily report {payload['snapshot_date']}"
    )
    subtitle = (
        "Resumo automático dos preços de vinho monitorizados"
        if is_pt
        else "Automated summary of monitored wine prices"
    )

    cat_rows = "\n".join(
        (
            "<tr>"
            f"<td>{html.escape(item['category'])}</td>"
            f"<td>{item['count_products']}</td>"
            f"<td>{_fmt_price(item['min_price_eur'])}</td>"
            f"<td>{_fmt_price(item['avg_price_eur'])}</td>"
            f"<td>{_fmt_price(item['max_price_eur'])}</td>"
            "</tr>"
        )
        for item in payload["category_stats"]
    )

    wine_rows = "\n".join(
        (
            "<tr>"
            f"<td>{html.escape((row.get('product_name') or '—'))}</td>"
            f"<td>{html.escape((row.get('brand') or '—'))}</td>"
            f"<td>{html.escape((row.get('regiao') or '—'))}</td>"
            f"<td>{html.escape((row.get('category') or '—'))}</td>"
            f"<td>{html.escape((row.get('retailer') or '—'))}</td>"
            f"<td>{_fmt_price(row.get('price_eur'))}</td>"
            "</tr>"
        )
        for row in payload["rows"][:300]
    )

    return f"""<!doctype html>
<html lang=\"{lang}\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --yellow: {BRAND_COLORS['yellow']};
      --gold: {BRAND_COLORS['gold']};
      --black: {BRAND_COLORS['black']};
      --ivory: {BRAND_COLORS['ivory']};
    }}
    body {{ font-family: Inter, Segoe UI, Roboto, Helvetica, Arial, sans-serif; margin: 0; background: var(--ivory); color: var(--black); }}
    header {{ background: linear-gradient(120deg, var(--yellow), var(--gold)); padding: 1rem 1.25rem; }}
    main {{ padding: 1rem 1.25rem 2rem; max-width: 1200px; margin: auto; }}
    .cards {{ display: grid; grid-template-columns: repeat(auto-fit,minmax(160px,1fr)); gap: .8rem; margin: 1rem 0; }}
    .card {{ background: #fff; border-radius: 14px; padding: .75rem; border: 1px solid #ece5c8; }}
    table {{ width: 100%; border-collapse: collapse; background: #fff; border-radius: 10px; overflow: hidden; }}
    th, td {{ padding: .55rem; border-bottom: 1px solid #ececec; text-align: left; font-size: .92rem; }}
    th {{ background: #faf4d8; }}
    footer {{ margin-top: 1.5rem; font-size: .9rem; opacity: .85; }}
  </style>
</head>
<body>
  <header>
    <h1>{html.escape(title)}</h1>
    <p>{html.escape(subtitle)}</p>
  </header>
  <main>
    <section class=\"cards\">
      <article class=\"card\"><strong>{'Produtos' if is_pt else 'Products'}:</strong> {payload['summary']['total_products']}</article>
      <article class=\"card\"><strong>{'Com preço' if is_pt else 'Priced'}:</strong> {payload['summary']['priced_products']}</article>
      <article class=\"card\"><strong>{'Preço mínimo' if is_pt else 'Min price'}:</strong> {_fmt_price(payload['summary']['min_price_eur'])}</article>
      <article class=\"card\"><strong>{'Preço máximo' if is_pt else 'Max price'}:</strong> {_fmt_price(payload['summary']['max_price_eur'])}</article>
    </section>

    <h2>{'Estatísticas por categoria' if is_pt else 'Category statistics'}</h2>
    <table>
      <thead>
        <tr>
          <th>{'Categoria' if is_pt else 'Category'}</th>
          <th>{'Produtos' if is_pt else 'Products'}</th>
          <th>{'Mínimo' if is_pt else 'Min'}</th>
          <th>{'Médio' if is_pt else 'Avg'}</th>
          <th>{'Máximo' if is_pt else 'Max'}</th>
        </tr>
      </thead>
      <tbody>{cat_rows}</tbody>
    </table>

    <h2>{'Amostra de vinhos' if is_pt else 'Wine sample'}</h2>
    <table>
      <thead>
        <tr>
          <th>{'Produto' if is_pt else 'Product'}</th>
          <th>{'Marca' if is_pt else 'Brand'}</th>
          <th>{'Região / Terroir' if is_pt else 'Region / Terroir'}</th>
          <th>{'Categoria' if is_pt else 'Category'}</th>
          <th>{'Retalhista' if is_pt else 'Retailer'}</th>
          <th>{'Preço' if is_pt else 'Price'}</th>
        </tr>
      </thead>
      <tbody>{wine_rows}</tbody>
    </table>

    <footer>
      {'Projeto e curadoria' if is_pt else 'Project and curation'}: {html.escape(attribution_name)} · WinePT
    </footer>
  </main>
</body>
</html>
"""


def build_index_html(attribution_name: str = "João Fonseca") -> str:
    return f"""<!doctype html>
<html lang=\"en-GB\">
<head>
  <meta charset=\"utf-8\" />
  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\" />
  <title>Wine PT</title>
  <link rel=\"stylesheet\" href=\"./assets/style.css\" />
</head>
<body>
  <div id=\"age-gate\" class=\"age-gate\">
    <div class=\"gate-card\">
      <h1>Wine PT</h1>
      <p>{REQUIRED_AGE_TEXT} Are you over 21?</p>
      <div class=\"gate-actions\">
        <button id=\"age-yes\" class=\"btn btn-primary\">Yes</button>
        <button id=\"age-no\" class=\"btn btn-secondary\">No</button>
      </div>
    </div>
  </div>

  <main id=\"app\" class=\"hidden\" data-attribution=\"{html.escape(attribution_name)}\">
    <header class=\"hero\">
      <h1>Wine PT</h1>
      <p id=\"subtitle\"></p>
      <div class=\"controls\">
        <label for=\"date-select\" id=\"date-label\"></label>
        <select id=\"date-select\"></select>
        <div class=\"report-links\">
          <a id=\"report-pt\" target=\"_blank\" rel=\"noopener\">PT</a>
          <a id=\"report-en\" target=\"_blank\" rel=\"noopener\">EN</a>
        </div>
      </div>
    </header>

    <section id=\"summary-cards\" class=\"cards\"></section>

    <section>
      <h2 id=\"stats-title\"></h2>
      <div class=\"table-wrap\">
        <table id=\"category-table\"></table>
      </div>
    </section>

    <section>
      <h2 id=\"wines-title\"></h2>
      <div class=\"table-tools\">
        <label for=\"product-search\" id=\"search-label\"></label>
        <input id=\"product-search\" type=\"search\" autocomplete=\"off\" />
        <span id=\"results-count\" class=\"results-count\"></span>
      </div>
      <div class=\"table-wrap\">
        <table id=\"wines-table\"></table>
      </div>
    </section>

    <footer>
      <span id=\"attribution\">Created by {html.escape(attribution_name)}</span>
    </footer>
  </main>

  <script type=\"module\" src=\"./assets/app.js\"></script>
  <style>:root{{--veuve-yellow:{BRAND_COLORS['yellow']};}}</style>
</body>
</html>
"""


def _upsert_index(index_path: Path, snapshot_date: str, payload_rel: str, pt_rel: str, en_rel: str) -> dict:
    if index_path.exists():
        index = json.loads(index_path.read_text(encoding="utf-8"))
    else:
        index = {"dates": []}

    dates = [entry for entry in index.get("dates", []) if entry.get("date") != snapshot_date]
    dates.append(
        {
            "date": snapshot_date,
            "data_file": payload_rel,
            "report_pt": pt_rel,
            "report_en": en_rel,
        }
    )
    dates.sort(key=lambda item: item["date"], reverse=True)
    index["dates"] = dates
    return index


def write_site_outputs(repo_root: Path, payload: dict, attribution_name: str = "João Fonseca") -> dict:
    repo_root = Path(repo_root)
    data_dir = repo_root / "docs" / "data"
    daily_dir = data_dir / "daily"
    reports_dir = data_dir / "reports"
    assets_dir = repo_root / "docs" / "assets"

    daily_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    snapshot_date = payload["snapshot_date"]
    payload_path = daily_dir / f"{snapshot_date}.json"
    report_pt = reports_dir / f"wines_{snapshot_date}_pt-PT.html"
    report_en = reports_dir / f"wines_{snapshot_date}_en-GB.html"

    payload_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_pt.write_text(render_daily_report_html(payload, "pt-PT", attribution_name), encoding="utf-8")
    report_en.write_text(render_daily_report_html(payload, "en-GB", attribution_name), encoding="utf-8")

    index = _upsert_index(
        data_dir / "index.json",
        snapshot_date,
        f"./daily/{snapshot_date}.json",
        f"./reports/{report_pt.name}",
        f"./reports/{report_en.name}",
    )
    (data_dir / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return {
        "payload_path": str(payload_path),
        "report_pt": str(report_pt),
        "report_en": str(report_en),
        "index_path": str(data_dir / "index.json"),
    }


def run_generation(repo_root: Path, attribution_name: str, query: str = "vinho") -> dict:
    rows = scrape_wines(query=query)
    payload = build_daily_payload(rows)
    outputs = write_site_outputs(repo_root=repo_root, payload=payload, attribution_name=attribution_name)
    return {
        "snapshot_date": payload["snapshot_date"],
        "rows": len(payload["rows"]),
        **outputs,
    }


def _load_rows_from_file(path: Path) -> list[dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return list(data["rows"])
    if isinstance(data, list):
        return list(data)
    raise ValueError("Unsupported rows file format. Expected JSON list or object with 'rows'.")


def _write_static_assets(repo_root: Path, attribution_name: str) -> None:
    docs_dir = repo_root / "docs"
    assets_dir = docs_dir / "assets"
    docs_dir.mkdir(parents=True, exist_ok=True)
    assets_dir.mkdir(parents=True, exist_ok=True)

    (docs_dir / "index.html").write_text(build_index_html(attribution_name), encoding="utf-8")

    style_css = f"""
:root {{
  --yellow: {BRAND_COLORS['yellow']};
  --gold: {BRAND_COLORS['gold']};
  --black: {BRAND_COLORS['black']};
  --ivory: {BRAND_COLORS['ivory']};
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: Inter, Segoe UI, Roboto, Helvetica, Arial, sans-serif; background: var(--ivory); color: var(--black); }}
.hidden {{ display: none !important; }}
.age-gate {{ min-height: 100vh; display: grid; place-items: center; padding: 1rem; background: linear-gradient(135deg, var(--yellow), var(--gold)); }}
.gate-card {{ max-width: 620px; width: 100%; background: rgba(255, 255, 255, .96); border-radius: 18px; padding: 1.2rem; box-shadow: 0 15px 40px rgba(0,0,0,.15); }}
.gate-actions {{ display: flex; gap: .75rem; margin-top: 1rem; }}
.btn {{ border: 0; border-radius: 999px; padding: .7rem 1.1rem; font-weight: 700; cursor: pointer; }}
.btn-primary {{ background: var(--black); color: var(--yellow); }}
.btn-secondary {{ background: #fff; color: var(--black); border: 1px solid #ddd; }}
.hero {{ background: linear-gradient(130deg, var(--yellow), var(--gold)); padding: 1rem 1.1rem; }}
.controls {{ display: flex; flex-wrap: wrap; gap: .6rem; align-items: center; }}
#date-select, #product-search {{ min-width: 180px; padding: .45rem; border-radius: 8px; border: 1px solid #9f8a3a; }}
#product-search {{ min-width: 260px; background: #fff; }}
.report-links a {{ margin-right: .45rem; text-decoration: none; font-weight: 700; color: var(--black); background: rgba(255,255,255,.7); padding: .35rem .55rem; border-radius: 8px; }}
.cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: .75rem; padding: .9rem 1.1rem; }}
.card {{ background: #fff; border: 1px solid #e8e2c5; border-radius: 14px; padding: .8rem; }}
section {{ padding: .4rem 1.1rem .8rem; }}
.table-tools {{ display: flex; flex-wrap: wrap; gap: .55rem; align-items: center; margin: .2rem 0 .6rem; }}
.results-count {{ margin-left: auto; font-size: .88rem; opacity: .78; }}
.table-wrap {{ overflow: auto; background: #fff; border-radius: 12px; border: 1px solid #ece3bf; }}
table {{ width: 100%; border-collapse: collapse; min-width: 860px; }}
th, td {{ border-bottom: 1px solid #eee; padding: .55rem .6rem; text-align: left; font-size: .92rem; }}
th {{ background: #fbf4d9; position: sticky; top: 0; z-index: 1; }}
th .sort-btn {{ width: 100%; border: 0; background: transparent; font: inherit; text-align: left; color: inherit; cursor: pointer; display: inline-flex; align-items: center; justify-content: space-between; gap: .35rem; padding: 0; }}
th .sort-btn .sort-indicator {{ opacity: .7; font-size: .82em; }}
th .sort-btn[aria-sort=\"ascending\"] .sort-indicator,
th .sort-btn[aria-sort=\"descending\"] .sort-indicator {{ opacity: 1; }}
footer {{ padding: 1rem 1.1rem 1.8rem; font-size: .95rem; opacity: .85; }}
@media (max-width: 700px) {{
  .hero h1 {{ margin-bottom: .3rem; }}
  #product-search {{ min-width: 100%; }}
  .results-count {{ width: 100%; margin-left: 0; }}
  table {{ min-width: 640px; }}
}}
""".strip()
    (assets_dir / "style.css").write_text(style_css + "\n", encoding="utf-8")

    site_utils = """
export function detectLanguage(languages = []) {
  const values = Array.isArray(languages) ? languages : [];
  for (const lang of values) {
    if (String(lang).toLowerCase().startsWith('pt')) return 'pt-PT';
  }
  return 'en-GB';
}

export function sortDatesDesc(dates = []) {
  return [...dates].sort((a, b) => String(b).localeCompare(String(a)));
}
""".strip()
    (assets_dir / "site-utils.js").write_text(site_utils + "\n", encoding="utf-8")

    app_js = """
import { detectLanguage, sortDatesDesc } from './site-utils.js';

const I18N = {
  'pt-PT': {
    subtitle: 'Últimos preços de vinho de retalhistas em Portugal',
    dateLabel: 'Data',
    statsTitle: 'Estatísticas por categoria',
    winesTitle: 'Vinhos monitorizados',
    searchLabel: 'Pesquisar produto',
    searchPlaceholder: 'Escreva para procurar por nome, marca, região ou retalhista',
    showing: 'A mostrar {shown} de {total} produtos',
    products: 'Produtos',
    priced: 'Com preço',
    min: 'Mínimo',
    max: 'Máximo',
    category: 'Categoria',
    avg: 'Médio',
    retailer: 'Retalhista',
    brand: 'Marca',
    product: 'Produto',
    region: 'Região / Terroir',
    price: 'Preço',
    noPrice: 'Sem preço',
    denied: 'Acesso recusado. Este conteúdo é apenas para maiores de idade legal.',
    reports: 'Relatórios'
  },
  'en-GB': {
    subtitle: 'Latest wine prices from Portuguese retailers',
    dateLabel: 'Date',
    statsTitle: 'Category statistics',
    winesTitle: 'Tracked wines',
    searchLabel: 'Search product',
    searchPlaceholder: 'Type to search by name, brand, region, or retailer',
    showing: 'Showing {shown} of {total} products',
    products: 'Products',
    priced: 'Priced',
    min: 'Min',
    max: 'Max',
    category: 'Category',
    avg: 'Avg',
    retailer: 'Retailer',
    brand: 'Brand',
    product: 'Product',
    region: 'Region / Terroir',
    price: 'Price',
    noPrice: 'No price',
    denied: 'Access denied. This content is for legal-age visitors only.',
    reports: 'Reports'
  }
};

const REGION_PATTERNS = [
  [/\bpen[ií]nsula de set[úu]bal\b/i, 'Península de Setúbal'],
  [/\bvinho verde\b/i, 'Vinho Verde'],
  [/\bdouro\b/i, 'Douro'],
  [/\bd[aã]o\b/i, 'Dão'],
  [/\balentejo\b/i, 'Alentejo'],
  [/\btejo\b/i, 'Tejo'],
  [/\bbairrada\b/i, 'Bairrada'],
  [/\blisboa\b/i, 'Lisboa'],
  [/\bset[úu]bal\b/i, 'Setúbal'],
  [/\btr[aá]s[- ]os[- ]montes\b/i, 'Trás-os-Montes'],
  [/\bbeira interior\b/i, 'Beira Interior'],
  [/\balgarve\b/i, 'Algarve'],
  [/\bmadeira\b/i, 'Madeira'],
  [/\bporto\b/i, 'Porto'],
  [/\brioja\b/i, 'Rioja'],
  [/\bbordeaux\b/i, 'Bordeaux'],
  [/\b(?:burgundy|borgonha)\b/i, 'Burgundy'],
  [/\bchampagne\b/i, 'Champagne'],
];

const CATEGORY_COLUMNS = [
  { key: 'category', i18nKey: 'category', type: 'text', defaultDir: 'asc' },
  { key: 'count_products', i18nKey: 'products', type: 'number', defaultDir: 'desc' },
  { key: 'min_price_eur', i18nKey: 'min', type: 'number', defaultDir: 'desc' },
  { key: 'avg_price_eur', i18nKey: 'avg', type: 'number', defaultDir: 'desc' },
  { key: 'max_price_eur', i18nKey: 'max', type: 'number', defaultDir: 'desc' },
];

const WINE_COLUMNS = [
  { key: 'product_name', i18nKey: 'product', type: 'text', defaultDir: 'asc' },
  { key: 'brand', i18nKey: 'brand', type: 'text', defaultDir: 'asc' },
  { key: 'regiao', i18nKey: 'region', type: 'text', defaultDir: 'asc' },
  { key: 'category', i18nKey: 'category', type: 'text', defaultDir: 'asc' },
  { key: 'retailer', i18nKey: 'retailer', type: 'text', defaultDir: 'asc' },
  { key: 'price_eur', i18nKey: 'price', type: 'number', defaultDir: 'desc' },
];

const STATE = {
  rows: [],
  categoryStats: [],
  searchTerm: '',
  wineSort: { key: 'price_eur', dir: 'desc' },
  categorySort: { key: 'count_products', dir: 'desc' },
};

let interactionsBound = false;

function fmtPrice(value) {
  if (value === null || value === undefined) return '—';
  return new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' }).format(value);
}

function escapeHTML(value) {
  return String(value)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/\"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

function normalizeText(value) {
  if (value === null || value === undefined) return null;
  const cleaned = String(value).replace(/\\s+/g, ' ').trim();
  return cleaned || null;
}

function inferRegion(row) {
  const explicit = normalizeText(row.regiao || row.region || row.terroir);
  if (explicit) return explicit;

  const source = [row.product_name, row.category].map((part) => normalizeText(part) || '').join(' ');
  for (const [pattern, label] of REGION_PATTERNS) {
    if (pattern.test(source)) return label;
  }
  return null;
}

function enrichRows(rows = []) {
  return rows.map((row) => ({
    ...row,
    regiao: inferRegion(row),
  }));
}

function getColumn(columns, key) {
  return columns.find((column) => column.key === key);
}

function toggleSort(currentSort, key, columns) {
  if (currentSort.key === key) {
    return { key, dir: currentSort.dir === 'asc' ? 'desc' : 'asc' };
  }

  const column = getColumn(columns, key);
  return { key, dir: column?.defaultDir || (column?.type === 'number' ? 'desc' : 'asc') };
}

function compareValues(a, b, type, dir) {
  let comparison = 0;

  if (type === 'number') {
    const aNum = Number.isFinite(Number(a)) ? Number(a) : null;
    const bNum = Number.isFinite(Number(b)) ? Number(b) : null;

    if (aNum === null && bNum === null) comparison = 0;
    else if (aNum === null) comparison = 1;
    else if (bNum === null) comparison = -1;
    else comparison = aNum - bNum;
  } else {
    const aText = String(a ?? '').toLocaleLowerCase();
    const bText = String(b ?? '').toLocaleLowerCase();
    comparison = aText.localeCompare(bText, undefined, { sensitivity: 'base' });
  }

  return dir === 'desc' ? -comparison : comparison;
}

function sortRows(rows, sort, columns) {
  const column = getColumn(columns, sort.key) || { type: 'text' };

  return [...rows].sort((left, right) => {
    const primary = compareValues(left?.[sort.key], right?.[sort.key], column.type, sort.dir);
    if (primary !== 0) return primary;

    const leftName = String(left?.product_name ?? '');
    const rightName = String(right?.product_name ?? '');
    return leftName.localeCompare(rightName, undefined, { sensitivity: 'base' });
  });
}

function buildSortableHead(columns, i18n, sort, tableName) {
  const cells = columns
    .map((column) => {
      const isActive = sort.key === column.key;
      const ariaSort = isActive ? (sort.dir === 'asc' ? 'ascending' : 'descending') : 'none';
      const indicator = isActive ? (sort.dir === 'asc' ? '▲' : '▼') : '↕';
      const label = i18n[column.i18nKey] || column.key;

      return `<th><button type=\"button\" class=\"sort-btn\" data-sort-table=\"${tableName}\" data-sort-key=\"${column.key}\" aria-sort=\"${ariaSort}\"><span>${escapeHTML(label)}</span><span class=\"sort-indicator\">${indicator}</span></button></th>`;
    })
    .join('');

  return `<thead><tr>${cells}</tr></thead>`;
}

function filterWineRows(rows, term) {
  const needle = normalizeText(term)?.toLocaleLowerCase();
  if (!needle) return rows;

  return rows.filter((row) => {
    const haystack = [row.product_name, row.brand, row.regiao, row.category, row.retailer]
      .map((item) => normalizeText(item) || '')
      .join(' ')
      .toLocaleLowerCase();

    return haystack.includes(needle);
  });
}

function updateResultsCount(i18n, shown, total) {
  const target = document.getElementById('results-count');
  target.textContent = i18n.showing.replace('{shown}', String(shown)).replace('{total}', String(total));
}

function renderCards(summary, i18n) {
  const items = [
    [i18n.products, summary.total_products],
    [i18n.priced, summary.priced_products],
    [i18n.min, fmtPrice(summary.min_price_eur)],
    [i18n.max, fmtPrice(summary.max_price_eur)],
  ];

  const cards = document.getElementById('summary-cards');
  cards.innerHTML = items
    .map(([label, value]) => `<article class=\"card\"><strong>${escapeHTML(label)}:</strong> ${escapeHTML(value)}</article>`)
    .join('');
}

function renderCategoryTable(i18n) {
  const table = document.getElementById('category-table');
  const sorted = sortRows(STATE.categoryStats, STATE.categorySort, CATEGORY_COLUMNS);

  const head = buildSortableHead(CATEGORY_COLUMNS, i18n, STATE.categorySort, 'category');
  const body = `<tbody>${sorted
    .map(
      (row) => `<tr><td>${escapeHTML(row.category ?? '—')}</td><td>${row.count_products ?? 0}</td><td>${fmtPrice(row.min_price_eur)}</td><td>${fmtPrice(row.avg_price_eur)}</td><td>${fmtPrice(row.max_price_eur)}</td></tr>`,
    )
    .join('')}</tbody>`;

  table.innerHTML = head + body;
}

function renderWineTable(i18n) {
  const table = document.getElementById('wines-table');
  const filtered = filterWineRows(STATE.rows, STATE.searchTerm);
  const sorted = sortRows(filtered, STATE.wineSort, WINE_COLUMNS);

  updateResultsCount(i18n, sorted.length, STATE.rows.length);

  const head = buildSortableHead(WINE_COLUMNS, i18n, STATE.wineSort, 'wines');
  const body = `<tbody>${sorted
    .map(
      (row) => `<tr><td>${escapeHTML(row.product_name ?? '—')}</td><td>${escapeHTML(row.brand ?? '—')}</td><td>${escapeHTML(row.regiao ?? '—')}</td><td>${escapeHTML(row.category ?? '—')}</td><td>${escapeHTML(row.retailer ?? '—')}</td><td>${row.price_eur == null ? escapeHTML(i18n.noPrice) : fmtPrice(row.price_eur)}</td></tr>`,
    )
    .join('')}</tbody>`;

  table.innerHTML = head + body;
}

function bindInteractions(i18n) {
  if (interactionsBound) return;
  interactionsBound = true;

  const searchInput = document.getElementById('product-search');
  searchInput.addEventListener('input', () => {
    STATE.searchTerm = searchInput.value || '';
    renderWineTable(i18n);
  });

  document.addEventListener('click', (event) => {
    const button = event.target.closest('button[data-sort-table][data-sort-key]');
    if (!button) return;

    const tableName = button.dataset.sortTable;
    const key = button.dataset.sortKey;

    if (tableName === 'wines') {
      STATE.wineSort = toggleSort(STATE.wineSort, key, WINE_COLUMNS);
      renderWineTable(i18n);
      return;
    }

    if (tableName === 'category') {
      STATE.categorySort = toggleSort(STATE.categorySort, key, CATEGORY_COLUMNS);
      renderCategoryTable(i18n);
    }
  });
}

async function fetchJSON(path) {
  const response = await fetch(path, { cache: 'no-store' });
  if (!response.ok) throw new Error(`HTTP ${response.status}`);
  return response.json();
}

async function loadAndRender(entry, i18n) {
  const payload = await fetchJSON(`./data/${entry.data_file.replace('./', '')}`);
  STATE.categoryStats = payload.category_stats || [];
  STATE.rows = enrichRows(payload.rows || []);

  renderCards(payload.summary, i18n);
  renderCategoryTable(i18n);
  renderWineTable(i18n);

  document.getElementById('report-pt').href = `./data/${entry.report_pt.replace('./', '')}`;
  document.getElementById('report-en').href = `./data/${entry.report_en.replace('./', '')}`;
}

async function init() {
  const browserLang = detectLanguage(navigator.languages || [navigator.language || 'en-GB']);
  const i18n = I18N[browserLang] || I18N['en-GB'];

  document.getElementById('subtitle').textContent = i18n.subtitle;
  document.getElementById('date-label').textContent = i18n.dateLabel;
  document.getElementById('stats-title').textContent = i18n.statsTitle;
  document.getElementById('wines-title').textContent = i18n.winesTitle;
  document.getElementById('search-label').textContent = i18n.searchLabel;
  document.getElementById('product-search').placeholder = i18n.searchPlaceholder;

  bindInteractions(i18n);

  const index = await fetchJSON('./data/index.json');
  const dates = sortDatesDesc(index.dates.map((x) => x.date));
  const options = index.dates.sort((a, b) => b.date.localeCompare(a.date));
  const select = document.getElementById('date-select');
  select.innerHTML = options.map((entry) => `<option value=\"${entry.date}\">${entry.date}</option>`).join('');

  async function renderSelected() {
    const selectedDate = select.value || dates[0];
    const entry = options.find((x) => x.date === selectedDate);
    if (!entry) return;
    await loadAndRender(entry, i18n);
  }

  select.addEventListener('change', () => {
    renderSelected().catch((error) => {
      console.error(error);
    });
  });

  await renderSelected();
}

function setupAgeGate() {
  const gate = document.getElementById('age-gate');
  const app = document.getElementById('app');
  const yes = document.getElementById('age-yes');
  const no = document.getElementById('age-no');

  yes.addEventListener('click', () => {
    gate.classList.add('hidden');
    app.classList.remove('hidden');
    init().catch((err) => {
      console.error(err);
    });
  });

  no.addEventListener('click', () => {
    document.body.innerHTML = '<main style="min-height:100vh;display:grid;place-items:center;font-family:Arial,sans-serif;padding:2rem;text-align:center">Access denied. This website is restricted to visitors of legal drinking age.</main>';
    try {
      window.close();
    } catch (error) {
      console.error(error);
    }
  });
}

setupAgeGate();
""".strip()
    (assets_dir / "app.js").write_text(app_js + "\n", encoding="utf-8")


def _git_commit_and_push(repo_root: Path, message: str) -> None:
    import subprocess

    subprocess.run(["git", "-C", str(repo_root), "add", "."], check=True)
    status = subprocess.run(
        ["git", "-C", str(repo_root), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    )
    if not status.stdout.strip():
        return

    subprocess.run(["git", "-C", str(repo_root), "commit", "-m", message], check=True)
    subprocess.run(["git", "-C", str(repo_root), "push", "origin", "main"], check=True)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate WinePT daily reports and static data")
    parser.add_argument("--repo-root", default=".", help="Path to winept repository")
    parser.add_argument("--query", default="vinho", help="Search query")
    parser.add_argument("--attribution", default="João Fonseca", help="Attribution name")
    parser.add_argument("--rows-json", default=None, help="Optional JSON file with preloaded rows")
    parser.add_argument("--commit", action="store_true", help="Commit and push updates")
    args = parser.parse_args()

    repo_root = Path(args.repo_root).resolve()

    _write_static_assets(repo_root, attribution_name=args.attribution)

    if args.rows_json:
        rows = _load_rows_from_file(Path(args.rows_json))
    else:
        rows = scrape_wines(query=args.query)

    payload = build_daily_payload(rows)
    outputs = write_site_outputs(repo_root=repo_root, payload=payload, attribution_name=args.attribution)

    if args.commit:
        _git_commit_and_push(repo_root, f"feat: update wine reports for {payload['snapshot_date']}")

    print(json.dumps({"snapshot_date": payload["snapshot_date"], "rows": len(payload["rows"]), **outputs}, ensure_ascii=False))


if __name__ == "__main__":
    main()
