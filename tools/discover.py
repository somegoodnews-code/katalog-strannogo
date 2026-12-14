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
    }
    for query in args.search or SEARCHES:
        try:
            files = search_commons(query, args.limit * 3)
        except Exception as exc:
            results["errors"].append("Commons request failed: " + str(exc)[:180])
            continue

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

    results["finished_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    (RUNS / (stamp + ".json")).write_text(
        json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(results, ensure_ascii=False, indent=2))
    return 0 if not results["errors"] else 1


if __name__ == "__main__":
    sys.exit(main())
