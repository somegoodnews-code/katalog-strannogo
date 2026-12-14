#!/usr/bin/env python3
"""Print real locally recorded production counts, not invented audience metrics."""
import json,pathlib
root=pathlib.Path(__file__).resolve().parents[1]
base=root/'data'
posts=json.loads((base/'posts.json').read_text(encoding='utf-8'))
reviews=[json.loads(line) for line in (base/'review_log.jsonl').read_text(encoding='utf-8').splitlines() if line.strip()] if (base/'review_log.jsonl').exists() else []
runs=[json.loads(path.read_text(encoding='utf-8')) for path in (base/'runs').glob('*.json')]
print(json.dumps({'archived_editorial_materials':sum(p.get('editorial_status')=='archive_demo' for p in posts),
 'approved_by_editor':sum(r['action']=='approve' for r in reviews),
 'rejected_by_editor':sum(r['action']=='reject' for r in reviews),
 'ai_drafts':sum(x.get('drafts',0) for x in runs),
 'pending_review':len(list((base/'pending').glob('*.json'))) if (base/'pending').exists() else 0,
 'website_visitors':'not measured until analytics is connected'},ensure_ascii=False,indent=2))
