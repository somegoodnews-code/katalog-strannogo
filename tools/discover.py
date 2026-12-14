#!/usr/bin/env python3
"""Find Wikimedia Commons objects and prepare AI drafts for editorial review.

This script never publishes materials. The editor must review and approve them.
"""

import argparse
import datetime as dt
import hashlib
import html
import json
import os
import pathlib
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PENDING = DATA / "pending"
RUNS = DATA / "runs"
USER_AGENT = os.getenv(
    "COMMONS_USER_AGENT",
    "KatalogStrannogo/0.1 (educational editorial project; contact: add-email-to-repo)",
)
CATEGORIES = [
    "Гибридность", "Нарушенная функция", "Искажённая форма",
    "Антропоморфность", "Масштаб", "Самодельность",
]
SEARCHES = ["chair design", "lamp design", "unusual furniture", "corkscrew design"]


def request_json(url, payload=None, headers=None, timeout=30, retries=2):
    body = None if payload is None else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            **({"Content-Type": "application/json"} if body else {}),
            **(headers or {}),
        },
    )
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, ValueError):
            if attempt == retries:
                raise
            time.sleep(2 ** attempt)


def strip_markup(raw):
    return html.unescape(re.sub(r"<[^>]+>", " ", raw or "")).strip()


def search_commons(term, limit=8):
    """Search Commons file namespace, then fetch metadata for matching images."""
    search_params = {
        "action": "query", "format": "json", "list": "search",
        "srsearch": term, "srnamespace": "6", "srlimit": str(limit),
    }
    search_url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(search_params)
    search_data = request_json(search_url)
    if "error" in search_data:
        raise ValueError(f"Commons search API error: {search_data['error']}")
    if "query" not in search_data or "search" not in search_data["query"]:
        raise ValueError("Commons search response has no query.search field")
    matches = search_data["query"]["search"]
    print(f"Commons search {term!r}: {len(matches)} matching files", flush=True)
    ids = [str(x["pageid"]) for x in matches if x.get("pageid")]
    if not ids:
        return []

    image_params = {
        "action": "query", "format": "json", "pageids": "|".join(ids),
        "prop": "imageinfo", "iiprop": "url|extmetadata|mime", "iiurlwidth": "640",
    }
    image_url = "https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(image_params)
    image_data = request_json(image_url)
    if "error" in image_data:
        raise ValueError(f"Commons imageinfo API error: {image_data['error']}")
    if "query" not in image_data or "pages" not in image_data["query"]:
        raise ValueError("Commons imageinfo response has no query.pages field")
    pages = image_data["query"]["pages"]
    return [pages[id] for id in ids if id in pages]


def accepted_license(meta):
    """Accept common free licenses; the editor still verifies each file page."""
    license_name = strip_markup(meta.get("LicenseShortName", {}).get("value", ""))
    license_url = meta.get("LicenseUrl", {}).get("value", "")
    norm = re.sub(r"\s+", " ", license_name.casefold().strip())
    approved = (
        bool(re.fullmatch(r"cc0(?: 1\.0)?", norm))
        or bool(re.fullmatch(r"cc by(?:-sa)? \d+(?:\.\d+)?", norm))
        or norm in ("public domain", "pd-old", "pd-us")
    )
    return approved, license_name, license_url


def make_candidate(page):
    info = (page.get("imageinfo") or [{}])[0]
    if not info.get("mime", "").startswith("image/"):
        return None

    meta = info.get("extmetadata") or {}
    allowed, license_name, license_url = accepted_license(meta)
    if not allowed:
        print(f"License rejected: {page.get('title', '')} | {license_name or 'unknown'}")
        return None

    title = page.get("title", "")
    file_page = "https://commons.wikimedia.org/wiki/" + urllib.parse.quote(
        title.replace(" ", "_"), safe=":()_"
    )
    file_url = info.get("thumburl") or info.get("url")
    if not title or not file_url:
        return None

    stable_id = "candidate-" + hashlib.sha256(title.encode()).hexdigest()[:12]
    return {
        "id": stable_id,
        "status": "получен",
        "name_hint": title.removeprefix("File:"),
        "source": "Wikimedia Commons",
        "source_url": file_page,
        "image_url": file_url,
        "license_name": license_name,
        "license_url": license_url,
        "image_author": strip_markup(meta.get("Artist", {}).get("value", ""))[:300],
        "image_description": strip_markup(
            meta.get("ImageDescription", {}).get("value", "")
        )[:1200],
        "discovered_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


def analyze_ai(candidate, api_key, model="gpt-4.1-mini", use_web_search=False):
    instructions = (
        "Ты редакционный ассистент медиа «Каталог странного». "
        "Твоя цель — найти реально визуально необычные предметы, а НЕ просто красивые объекты. "
        "Оцени находку критично и верни ТОЛЬКО JSON-объект со свойствами: "
        "interesting (boolean), score (целое 0..5), name, headline, intro, "
        "paragraphs (массив двух абзацев), category (одно из: "
        + ", ".join(CATEGORIES)
        + "), tags (массив из списка), fact_check_needed (массив непроверенных утверждений), note. "
        "Не выдумывай автора, историю, дату, функцию или разрешения. "
        "Если объект невозможно опознать — interesting=false. "
        "Стиль: коротко, любопытно, визуально, без кликбейта. Русский язык. "
        "Нельзя утверждать, что факт проверен, пока редактор не открыл надёжный источник."
    )
    content = [
        {
            "type": "input_text",
            "text": json.dumps(
                {
                    "filename": candidate["name_hint"],
                    "description": candidate["image_description"],
                    "source_url": candidate["source_url"],
                    "license": candidate["license_name"],
                },
                ensure_ascii=False,
            ),
        },
        {"type": "input_image", "image_url": candidate["image_url"]},
    ]
    payload = {
        "model": model,
        "instructions": instructions,
        "input": [{"role": "user", "content": content}],
        "max_output_tokens": 900,
    }
    if use_web_search:
        payload["tools"] = [{"type": "web_search"}]

    answer = request_json(
        "https://api.openai.com/v1/responses",
        payload,
        {"Authorization": "Bearer " + api_key},
        timeout=90,
        retries=1,
    )
    output_text = "".join(
        part.get("text", "")
        for output in answer.get("output", [])
        for part in output.get("content", [])
        if part.get("type") == "output_text"
    ).strip()
    output_text = re.sub(r"^```(?:json)?\s*|\s*```$", "", output_text)
    data = json.loads(output_text)
    if not isinstance(data, dict):
        raise ValueError("AI response is not a JSON object")
    if data.get("category") not in CATEGORIES:
        raise ValueError("Invalid AI category")
    if not isinstance(data.get("paragraphs"), list):
        raise ValueError("Missing paragraphs")

    data["tags"] = [t for t in (data.get("tags") or []) if t in CATEGORIES][:3]
    candidate["ai_result"] = data
    candidate["model"] = model
    candidate["status"] = "черновик / ожидает редактора"
    return candidate


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5, help="Maximum drafts per run")
    parser.add_argument("--model", default=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"))
    parser.add_argument("--search", action="append", help="Commons search query; repeatable")
    parser.add_argument("--web-search", action="store_true", help="Enable web research")
    args = parser.parse_args()

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("ERROR: OPENAI_API_KEY is missing. No AI discovery was executed.", file=sys.stderr)
        return 2
    for folder in (PENDING, RUNS):
        folder.mkdir(parents=True, exist_ok=True)

    existing_posts = json.loads((DATA / "posts.json").read_text(encoding="utf-8"))
    known = {post.get("source_url") for post in existing_posts}
    for file in PENDING.glob("*.json"):
        known.add(json.loads(file.read_text(encoding="utf-8")).get("source_url"))

    results = {
        "started_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "found": 0,
        "license_rejected": 0,
        "duplicate": 0,
        "ai_rejected": 0,
        "drafts": 0,
        "errors": [],
        "source_queries": args.search or SEARCHES,
        "per_query": [],
    }
    for query in args.search or SEARCHES:
        try:
            files = search_commons(query, args.limit * 3)
        except Exception as exc:
            results["errors"].append(f"Commons request failed for {query!r}: {str(exc)[:180]}")
            results["per_query"].append({"query": query, "found": 0, "status": "error"})
            continue
        results["per_query"].append({"query": query, "found": len(files), "status": "ok"})

        for file in files:
            results["found"] += 1
            candidate = make_candidate(file)
            if candidate is None:
                results["license_rejected"] += 1
                continue
            if candidate["source_url"] in known:
                results["duplicate"] += 1
                continue
            try:
                candidate = analyze_ai(candidate, api_key, args.model, args.web_search)
            except Exception as exc:
                results["errors"].append(
                    "AI error for " + candidate["id"] + ": " + str(exc)[:180]
                )
                continue
            ai_result = candidate["ai_result"]
            if not ai_result.get("interesting") or ai_result.get("score", 0) < 3:
                results["ai_rejected"] += 1
                continue

            filename = PENDING / (candidate["id"] + ".json")
            filename.write_text(json.dumps(candidate, ensure_ascii=False, indent=2), encoding="utf-8")
            known.add(candidate["source_url"])
            results["drafts"] += 1
            if results["drafts"] >= args.limit:
                break
        if results["drafts"] >= args.limit:
            break

    if results["found"] == 0:
        results["errors"].append("No Commons files returned across all searches. Review per_query diagnostics.")
    results["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (RUNS / (stamp + ".json")).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if not results["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
