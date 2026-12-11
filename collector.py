"""Weekly public exhibition catalog. No API keys, private data or AI calls."""
import calendar, datetime as dt, hashlib, json, re, sys, time, unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlencode, urlparse
from urllib.robotparser import RobotFileParser
import requests
from bs4 import BeautifulSoup

ROOT=Path(__file__).resolve().parent
JST=dt.timezone(dt.timedelta(hours=9))
TODAY=dt.datetime.now(JST).date()
AGENT='CultureWalkCatalog/2.0 (personal noncommercial exhibition index)'
TOYAMA='https://museums.toyamaken.jp/exhibition/'
TOYAMA_IDS={'tonami','takaoka','manyou','camera','toyamaart','glass','suiboku','castle','science','shinminato','ehon','plant','tate'}
# Adapted from the published page layout, rather than guessing dates from arbitrary text.
HEADING_IDS={'21','daisetz','arch','gold','yumeji','nakamura'}
ROBOTS={}
SESSION=requests.Session(); SESSION.headers['User-Agent']=AGENT

def norm(s): return unicodedata.normalize('NFKC',str(s)).strip()
def compact(s): return re.sub(r'[\W_]+','',norm(s)).casefold()
def clean(s): return re.sub(r'\s+',' ',norm(s)).strip()
def date(y,m,d):
    try:return dt.date(int(y),int(m),int(d)).isoformat()
    except (ValueError,TypeError): return None
D=r'(?:(?P<era>令和|平成)\s*)?(?P<y>\d{1,4})\s*[年/.-]\s*(?P<m>\d{1,2})\s*[月/.-]\s*(?P<d>\d{1,2})\s*日?'
D2=D.replace('?P<','?P<b')
RANGE=re.compile(D+r'\s*(?:\([^)]{1,12}\))?\s*(?:[~〜～−–—-]|から)\s*'+D2)
def dates(text):
    for m in RANGE.finditer(norm(text)):
        def one(p):
            y=int(m[p+'y']); era=m[p+'era']; y+=2018 if era=='令和' else 1988 if era=='平成' else 0
            return date(y,m[p+'m'],m[p+'d']) if 2000<=y<=2100 else None
        a,b=one(''),one('b')
        if a and b and a<=b:yield a,b,m

def fetch(url):
    u=urlparse(url); base=f'{u.scheme}://{u.netloc}'
    if base not in ROBOTS:
        r=SESSION.get(base+'/robots.txt',timeout=20)
        if r.status_code==404: ROBOTS[base]=None
        elif r.ok:
            p=RobotFileParser();p.parse(r.text.splitlines());ROBOTS[base]=p
        else:raise RuntimeError('robots.txt確認不可')
    p=ROBOTS[base]
    if p and not p.can_fetch(AGENT,url):raise RuntimeError('robots.txtで取得不可')
    time.sleep(2)
    r=SESSION.get(url,timeout=25);r.raise_for_status()
    if len(r.content)>6_000_000:raise RuntimeError('ページが大きすぎます')
    return BeautifulSoup(r.content,'html.parser'),r.url

def row(fid,title,a,b,url,kind='展覧会',free=False):
    title=clean(title)
    if not (5<=len(title)<=200 and a and b and a<=b and b>=TODAY.isoformat() and a<= (TODAY+dt.timedelta(days=370)).isoformat()):return None
    if re.search(r'休館日|開館時間|展示替え休館|年間展示スケジュール|開催中/開催予定の|これまでの展覧会',title):return None
    return dict(facilityId=fid,title=title,start=a,end=b,url=url,kind=kind,free=free,checked=TODAY.isoformat())

def toyama(soup,url,facilities):
    rows=[]
    names={compact(f['name']):f['id'] for f in facilities if f['id'] in TOYAMA_IDS}
    names[compact('富山市郷土博物館･富山市佐藤記念美術館')]='castle'
    for li in soup.find_all('li'):
        t=clean(li.get_text(' ',strip=True)); ms=list(dates(t))
        if len(ms)!=1:continue
        a,b,m=ms[0]
        if m.start()>2:continue
        links=[x for x in li.find_all('a',href=True) if '/exhibition/' in urljoin(url,x['href']) and clean(x.get_text(' ',strip=True))]
        for link in links:
            title=clean(link.get_text(' ',strip=True)); tail=t[m.end():].strip()
            if tail.startswith(title):tail=tail[len(title):].strip()
            else:continue
            if not (tail.startswith('(') and tail.endswith(')')):continue
            fid=names.get(compact(tail[1:-1]));
            if not fid:continue
            e=row(fid,title,a,b,urljoin(url,link['href']))
            if e:rows.append(e)
            break
    return rows

def heading_events(soup,url,fid):
    # Associate an explicitly dated range with the nearest preceding exhibit heading.
    # For Nakamura, the title is plain text, so use a quoted exhibit-title paragraph.
    rows=[]
    for h in soup.find_all(['h2','h3','h4','h5','h6','p','div','a']):
        title=clean(h.get_text(' ',strip=True)); tag=h.name
        if tag in ('p','div') and (not re.match(r'^(?:企画展|特別展|コレクション展)\s*[「『]',title) or len(title)>150 or list(dates(title))):continue
        if tag=='a' and fid!='21':continue
        if tag not in ('a','p','div') and fid in ('daisetz','gold','yumeji','arch','21') and tag not in {'daisetz':('h4',),'gold':('h4',),'yumeji':('h3',),'arch':('h5',),'21':('h4',)}[fid]:continue
        if fid=='nakamura' and tag not in ('p','div'):continue
        if tag=='a':
            ds=list(dates(title))
            if len(ds)!=1:continue
            a,b,m=ds[0]; name=title[:m.start()].strip(); dest=urljoin(url,h.get('href',''))
            if not h.get('href') or urlparse(dest).netloc!=urlparse(url).netloc:continue
            e=row(fid,name,a,b,dest)
            if e:rows.append(e)
            continue
        if not 5<=len(title)<=150 or title in {'展覧会案内','企画展・イベント','開催中の展覧会','次回の展覧会','展覧会情報','展覧会','企画展'}:continue
        if re.search(r'会期|開館|過去の|スケジュール|サイトメニュー|お問い合わせ|関連イベント',title):continue
        if list(dates(title)):continue
        # Walk following leaf blocks; stop at another heading or quoted title.
        for el in h.find_all_next(['h2','h3','h4','h5','h6','p','td','div','span','time'],limit=45):
            if el in h.descendants:continue
            if el.name.startswith('h') and el.name!='hr':break
            txt=clean(el.get_text(' ',strip=True))
            if len(txt)>350 or not txt:continue
            if re.match(r'^(?:企画展|特別展|コレクション展)\s*[「『]',txt) and not list(dates(txt)):break
            ds=list(dates(txt))
            if len(ds)==1:
                a,b,_=ds[0];e=row(fid,title,a,b,url)
                if e:rows.append(e)
                break
    return rows

def structured(soup,url,fid):
    result=[]
    def walk(x):
        if isinstance(x,list):
            for v in x:yield from walk(v)
        elif isinstance(x,dict):
            yield x
            for v in x.values():
                if isinstance(v,(dict,list)):yield from walk(v)
    for s in soup.find_all('script',type='application/ld+json'):
        try:data=json.loads(s.string or s.get_text())
        except (ValueError,TypeError):continue
        for o in walk(data):
            types=o.get('@type',[]);types=[types] if isinstance(types,str) else types
            if not isinstance(types,list) or not any(t in ('Event','ExhibitionEvent','EducationEvent','VisualArtsEvent') for t in types):continue
            if 'EventCancelled' in str(o.get('eventStatus','')):continue
            if not isinstance(o.get('name'),str):continue
            a=str(o.get('startDate',''))[:10];b=str(o.get('endDate',''))[:10]
            try:dt.date.fromisoformat(a);dt.date.fromisoformat(b)
            except ValueError:continue
            link=urljoin(url,o.get('url') or url)
            if urlparse(link).scheme not in ('http','https'):continue
            e=row(fid,o['name'],a,b,link,free=o.get('isAccessibleForFree') is True)
            if e:result.append(e)
    return result

def merge(events, rows):
    for e in rows:
        key=compact(e['title']); same=[]
        for old in events:
            if old['facilityId']!=e['facilityId'] or old.get('kind')!=e['kind']:continue
            k=compact(old['title'])
            if k==key or (old['start']==e['start'] and min(len(k),len(key))>=7 and (k in key or key in k)):same.append(old)
        # Preserve the original id (favorites and visits); avoid merging repeated single-day events.
        exact=[o for o in same if o['start']==e['start']]
        old=exact[0] if len(exact)==1 else (same[0] if len(same)==1 and same[0]['end']==e['end'] else None)
        if old:
            old.update({**e,'id':old['id'],'free':old.get('free',False) or e['free']})
        else:
            eid='auto-'+hashlib.sha256(f"{e['facilityId']}|{key}|{e['start']}".encode()).hexdigest()[:20]
            if not any(o['id']==eid for o in events):events.append({**e,'id':eid})

def main():
    path=ROOT/'catalog.json'; data=json.loads(path.read_text(encoding='utf-8')); facilities=data['facilities']; events=data['events']; status={}
    def note(fid,state,count=0,detail=''):
        status[fid]={'status':state,'count':count,'attempted':TODAY.isoformat(),'detail':detail[:160]}
    # Three calendar months; never infer missing events are absent.
    toy=[]; failures=[]
    for offset in range(3):
        year=TODAY.year+(TODAY.month-1+offset)//12;month=(TODAY.month-1+offset)%12+1
        query=urlencode({'exd':f'{year}/{month:02}/01-{year}/{month:02}/{calendar.monthrange(year,month)[1]:02}'})
        try:
            soup,url=fetch(TOYAMA+'?'+query); r=toyama(soup,url,facilities)
            toy.extend(r)
        except Exception as ex:failures.append(str(ex))
    merge(events,toy)
    for fid in TOYAMA_IDS:
        n=len({(e['title'],e['start']) for e in toy if e['facilityId']==fid});note(fid,'取得あり' if n else '取得エラー' if failures else '情報未確認',n,'富山県博物館協会（一部取得失敗）' if failures else '富山県博物館協会')
    for f in facilities:
        fid=f['id']
        if fid in TOYAMA_IDS:continue
        try:
            soup,url=fetch(f['url']);rs=structured(soup,url,fid)
            if fid in HEADING_IDS:rs+=heading_events(soup,url,fid)
            merge(events,rs);n=len({(e['title'],e['start']) for e in rs});note(fid,'取得あり' if n else '情報未確認',n,'公式ページ・対応形式のみ')
        except Exception as ex:note(fid,'取得エラー',detail=str(ex))
    # Even a failed run publishes diagnostics, but never replaces previous event data with an empty list.
    data['collection']={'attempted':dt.datetime.now(JST).isoformat(timespec='seconds'),'facilities':status,'method':'weekly-github-actions'}
    if any(x['status']=='取得あり' for x in status.values()):data['checked']=TODAY.isoformat()
    data['revision']=max(int(data.get('revision',2))+1,int(time.time()))
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)
    print(json.dumps({k:sum(v['status']==k for v in status.values()) for k in ('取得あり','情報未確認','取得エラー')},ensure_ascii=False))
if __name__=='__main__':main()
