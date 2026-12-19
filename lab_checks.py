"""Public metadata only on explicit refresh. No package is downloaded or run."""
import argparse,datetime as dt,json,os,re,tempfile,urllib.request
from lab_model import HERE,WORK,HEAD,TAG,SHA,PROFILE,compatibility,verify_server,suite

API='https://api.github.com/repos/transcendentsoftware-jd/JiboExperiments'
CACHE=WORK/'reborn-release-check.json'
REPORT=HERE/'Enrollment results.txt'
def now():return dt.datetime.now().astimezone().isoformat(timespec='seconds')
def save(path,text):
    with tempfile.NamedTemporaryFile('w',encoding='utf8',dir=path.parent,delete=False) as f:
        f.write(text)
    os.replace(f.name,path)
def fetch(path):
    req=urllib.request.Request(API+path,headers={'User-Agent':'Jibo-Reborn-release-review'})
    with urllib.request.urlopen(req,timeout=12) as r:
        return json.loads(r.read(4_000_000))
def inspect(head,releases):
    if not re.fullmatch('[0-9a-f]{40}',head):raise ValueError('Source revision unavailable')
    runtimes=[x for x in releases if not x.get('draft') and x.get('tag_name','').startswith('runtime-preview-')]
    if not runtimes:raise ValueError('No comparable OpenJibo preview in the latest releases')
    latest=max(runtimes,key=lambda r:r.get('published_at') or '')
    tag=latest['tag_name']
    if not re.fullmatch('[A-Za-z0-9_.-]{1,100}',tag):raise ValueError('Unrecognized tag format')
    files=[x for x in latest.get('assets',[]) if x.get('name')=='starter-portable-preview.zip']
    asset=files[0] if len(files)==1 else {}
    shape=bool(re.fullmatch('sha256:[0-9a-f]{64}',asset.get('digest') or '')) and isinstance(asset.get('size'),int) and asset['size']>0
    same=tag==TAG and asset.get('digest')=='sha256:'+SHA and asset.get('size')==52943
    flags=[]
    if head!=HEAD:flags.append('Source changed. Recheck the physical compatibility evidence.')
    if tag!=TAG:flags.append('New runtime tag. No automatic upgrade.')
    if not shape:flags.append('Portable archive metadata missing or malformed.')
    elif not same:flags.append('Archive is outside the reviewed baseline.')
    return dict(checked=now(),head=head,tag=tag,shape=shape,same=same,
                status='Review required' if flags else 'Matches baseline',notes=flags)
def refresh():
    meta=inspect(fetch('/commits/main')['sha'],fetch('/releases?per_page=20'))
    save(CACHE,json.dumps(meta,indent=2))
    return meta
def cached():
    try:
        m=json.loads(CACHE.read_text('utf8'))
        if isinstance(m,dict) and all(k in m for k in ('checked','head','tag','status','notes')):return m
    except (OSError,ValueError):pass
    return None
def review(meta):
    results=suite()
    try: archive=f'Verified SHA-256 and all {verify_server()} manifest entries'
    except (ValueError,KeyError,OSError):archive='Unverified. Check local starter archive.'
    lines=['JIBO REBORN    /    Enrollment lab',now(),'',
        'PHYSICAL DEVICE    /    UNPAIRED    /    NO WRITE',
        compatibility(PROFILE)[1],
        'The model represents activated stock 2.0.0. It is not a firmware emulator.',
        'No setup, upload, enrollment, reboot or rollback was performed on hardware.',
        '','SERVER PACKAGE    /    PC ONLY',TAG,archive,SHA,'']
    if meta:
        lines.extend(['Public metadata as of '+meta['checked'],meta['head'],meta['tag'],meta['status'],*meta['notes']])
    else:lines.append('No cached public release check. Using pinned offline baseline.')
    lines.extend(['','SCENARIOS    /    %d of %d matched expected outcomes'%(sum(r['passed'] for r in results),len(results)),
        'A passed test may mean the simulator correctly refused to proceed.',
        'The hypothetical conversion is an assumption, not a discovered route.',
        'All names, Wi-Fi, profile and photo records in the model are fabricated.',
        'Only a fictional theme label is signed, using a disposable test key.',
        'Interrupted updates restore the enrolled checkpoint, not the stock state.',
        'A damaged checkpoint intentionally stops recovery.',''])
    for r in results:
        lines.extend([('PASS' if r['passed'] else 'FAIL')+'    '+r['label']+'    /    '+r['outcome'],
            f"End state {r['mode']}    |    registrations {r['registrations']}    |    mock revision {r['revision']}",
            *['   '+s for s in r['steps']],'Owner data before   '+r['owner_before'],'Owner data after    '+r['owner_after'],
            'Checkpoint          '+r['checkpoint'],'Final state         '+r['after'],''])
    lines+=['Review evidence','https://github.com/transcendentsoftware-jd/JiboExperiments/commit/'+HEAD,
            'https://github.com/transcendentsoftware-jd/JiboExperiments/blob/'+HEAD+'/OpenJibo/docs/robot-build-and-ota-plan.md',
            'https://github.com/transcendentsoftware-jd/JiboExperiments/blob/'+HEAD+'/OpenJibo/docs/feature-backlog.md#L1414']
    save(REPORT,'\n'.join(lines))
    return results,archive

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--refresh',action='store_true',help='Read public upstream metadata and rerun the offline cases')
    args=p.parse_args()
    meta=refresh() if args.refresh else cached()
    rows,archive=review(meta)
    print(archive,meta['status'] if meta else 'Offline baseline',len(rows),'cases')
    if not all(x['passed'] for x in rows) or not archive.startswith('Verified'):raise SystemExit(1)
    if meta and meta['status']!='Matches baseline':raise SystemExit(2)
