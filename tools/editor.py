#!/usr/bin/env python3
"""Manual editorial gate; no publication without explicit verification flags."""
import argparse
import datetime as dt
import json
import pathlib
import sys
from urllib.parse import urlparse
ROOT=pathlib.Path(__file__).resolve().parents[1]
DATA=ROOT/'data'
PENDING=DATA/'pending'
REVIEWED=DATA/'reviewed'
LOG=DATA/'review_log.jsonl'


def log_event(record):
    LOG.parent.mkdir(parents=True,exist_ok=True)
    with LOG.open('a',encoding='utf-8') as f:f.write(json.dumps(record,ensure_ascii=False)+'\n')


def main():
    parser=argparse.ArgumentParser(description='Review a candidate submitted by AI')
    parser.add_argument('action',choices=['approve','reject'])
    parser.add_argument('candidate_id')
    parser.add_argument('--reason',default='')
    parser.add_argument('--date',help='YYYY-MM-DD, date to show in the journal')
    parser.add_argument('--facts-checked',action='store_true',help='Editor checked factual statements against source')
    parser.add_argument('--image-rights-checked',action='store_true',help='Editor checked attribution and applicable license terms')
    parser.add_argument('--tone-checked',action='store_true',help='Editor checked text and stop list')
    args=parser.parse_args()
    file=PENDING/(args.candidate_id+'.json')
    if not file.is_file():parser.error('Candidate not found in data/pending')
    item=json.loads(file.read_text(encoding='utf-8'))
    now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    reviewed={'candidate_id':args.candidate_id,'timestamp':now,'action':args.action,'reviewer_role':'Главный редактор'}
    if args.action=='reject':
        if not args.reason.strip():parser.error('Reject requires --reason')
        reviewed['reason']=args.reason.strip()
    else:
        if not (args.facts_checked and args.image_rights_checked and args.tone_checked):
            parser.error('Three editorial checks are mandatory for approval')
        if not args.date:
            parser.error('Approval requires --date YYYY-MM-DD')
        try: publish_day=dt.date.fromisoformat(args.date)
        except ValueError:parser.error('Invalid date format')
        if publish_day.weekday() not in (0,2,4):
            parser.error('Schedule allows Monday / Wednesday / Friday only')
        draft=item.get('ai_result') or {}
        for field in ('name','headline','intro','paragraphs','category'):
            if not draft.get(field):parser.error('Missing required draft field '+field)
        if urlparse(item.get('source_url','')).scheme!='https':parser.error('Source URL must be HTTPS')
        if not item.get('license_name') or not item.get('image_author'):
            parser.error('Photo attribution incomplete')
        posts_file=DATA/'posts.json'
        posts=json.loads(posts_file.read_text(encoding='utf-8'))
        if any(p.get('source_url')==item.get('source_url') for p in posts):parser.error('Source already exists in posts')
        post_id='ks-'+args.candidate_id.split('-')[-1]
        post={'id':post_id,'slug':post_id,'date':args.date,'title':draft['name'],'headline':draft['headline'],
              'category':draft['category'],'tags':draft.get('tags') or [draft['category']],
              'eyebrow':{0:'НАХОДКА ДНЯ',2:'НОРМА / СБОЙ',4:'ЧТО ЭТО ВООБЩЕ?'}[publish_day.weekday()],'intro':draft['intro'],'paragraphs':draft['paragraphs'],
              'source_name':'Wikimedia Commons','source_url':item['source_url'],
              'photo':item['image_url'],'photo_credit':{'author':item['image_author'],
              'license':item['license_name'],'license_url':item.get('license_url'), 'page':item['source_url']},
              'art':'salif','accent':'#d7c6ba','editorial_status':'approved',
              'approved_at':now,'published_at':None}
        posts.append(post)
        posts.sort(key=lambda p:(p['date'],p['id']))
        posts_file.write_text(json.dumps(posts,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        (DATA/'posts.js').write_text('window.CATALOG_POSTS = '+json.dumps(posts,ensure_ascii=False,indent=2)+';\n',encoding='utf-8')
        reviewed['post_id']=post_id;reviewed['date']=args.date
        reviewed['checks']=['facts','photo_license','tone_and_stop_list']
    REVIEWED.mkdir(parents=True,exist_ok=True)
    (REVIEWED/(args.candidate_id+'.json')).write_text(json.dumps({'candidate':item,'review':reviewed},ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    file.unlink()
    log_event(reviewed)
    print(json.dumps(reviewed,ensure_ascii=False,indent=2))
    return 0

if __name__=='__main__':sys.exit(main())
