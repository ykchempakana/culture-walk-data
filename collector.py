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
AGENT='CultureWalkCatalog/3.2 (personal noncommercial exhibition index)'
TOYAMA='https://museums.toyamaken.jp/exhibition/'
TOYAMA_IDS={'tonami','takaoka','manyou','camera','toyamaart','glass','suiboku','castle','science','shinminato','ehon','plant','tate'}
# Adapted from the published page layout, rather than guessing dates from arbitrary text.
HEADING_IDS={'21','daisetz','arch','gold','yumeji','nakamura'}
ROBOTS={}
HOST_ERRORS={}
PAGE_CACHE={}
STARTED=time.monotonic()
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

def _fetch(url):
    if time.monotonic()-STARTED>1050:raise RuntimeError("巡回時間上限のため今回は未確認")
    u=urlparse(url); base=f'{u.scheme}://{u.netloc}'
    if base in HOST_ERRORS:raise RuntimeError(HOST_ERRORS[base])
    if base not in ROBOTS:
        try:r=SESSION.get(base+'/robots.txt',timeout=12)
        except requests.RequestException as ex:
            HOST_ERRORS[base]=str(ex);raise
        if r.status_code==404: ROBOTS[base]=None
        elif r.ok:
            p=RobotFileParser();p.parse(r.text.splitlines());ROBOTS[base]=p
        else:raise RuntimeError('robots.txt確認不可')
    p=ROBOTS[base]
    if p and not p.can_fetch(AGENT,url):raise RuntimeError('robots.txtで取得不可')
    time.sleep(2)
    r=SESSION.get(url,timeout=18);r.raise_for_status()
    if len(r.content)>6_000_000:raise RuntimeError('ページが大きすぎます')
    return BeautifulSoup(r.content,'html.parser'),r.url

def fetch(url):
    if url not in PAGE_CACHE:
        PAGE_CACHE[url]=_fetch(url)
    return PAGE_CACHE[url]

def valid_url(url):
    # A browser link must be an absolute HTTP(S) URL, not an action such as javascript:.
    if not isinstance(url,str) or any(c.isspace() or ord(c)<32 for c in url):return False
    try:
        u=urlparse(url)
        return u.scheme in ('http','https') and bool(u.hostname) and not u.username and not u.password and (u.port is None or 0<u.port<=65535)
    except ValueError:return False

def repair_event_urls(events,facilities):
    # Repair already published invalid links without changing event IDs, dates or titles.
    # The Kanazu annual schedule is the original source for this known placeholder.
    fallback={'kanazu':'https://sosaku.jp/event/schedule/'}
    facilities_by_id={f['id']:f.get('url') for f in facilities}
    for e in events:
        if valid_url(e.get('url')):continue
        dest=fallback.get(e.get('facilityId'),facilities_by_id.get(e.get('facilityId')))
        if not valid_url(dest):raise ValueError('No safe source URL for '+str(e.get('id')))
        print('Repaired event link:',e.get('id'),dest)
        e['url']=dest

def row(fid,title,a,b,url,kind='展覧会',free=False):
    title=clean(title)
    if not valid_url(url):return None
    try:
        if dt.date.fromisoformat(a).isoformat()!=a or dt.date.fromisoformat(b).isoformat()!=b:return None
    except (ValueError,TypeError):return None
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
            e=row(fid,title,a,b,urljoin(url,link['href']), '常設展' if re.search(r'常設展|常設展示',title) else eventkind(title))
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

def titlekey(title):
    return compact(re.sub(r'^(?:コレクション展[:：]?(?:古美術|絵画・彫刻|書|工芸)?|秋季特別展|冬季特別展|特別展|企画展)\s*', '',clean(title).strip('【】〖〗')))

def merge(events, rows):
    for e in rows:
        key=titlekey(e['title']); same=[]
        for old in events:
            if old['facilityId']!=e['facilityId']:continue
            if old.get('kind')!=e['kind'] and not (old['start']==e['start'] and titlekey(old['title'])==key):continue
            k=titlekey(old['title'])
            if k==key or (old['start']==e['start'] and min(len(k),len(key))>=7 and (k in key or key in k)):same.append(old)
        # Preserve the original id (favorites and visits); avoid merging repeated single-day events.
        exact=[o for o in same if o['start']==e['start']]
        old=exact[0] if len(exact)==1 else (same[0] if len(same)==1 and same[0]['end']==e['end'] else None)
        if old:
            first=old.get('firstSeen')
            old.update({**e,'id':old['id'],'free':old.get('free',False) or e['free']})
            if first:old['firstSeen']=first
            else:old.pop('firstSeen',None)
        else:
            eid=e.get('id') or 'auto-'+hashlib.sha256(f"{e['facilityId']}|{key}|{e['start']}".encode()).hexdigest()[:20]
            if not any(o['id']==eid for o in events):events.append({**e,'id':eid,'firstSeen':e.get('firstSeen',TODAY.isoformat())})

# V2.1: additional public sources. No TLS downgrade, no search API.
MANABI='https://manabi-kanazawa.jp'
MANABI_IDS={'21','daisetz','minzoku','nakamura','gold','phon','saisei','ijin','arch','yumeji','edo'}
ALIASES={'nakamura':['中村記念美術館','旧中村邸'],'gold':['安江金箔工芸館'],'arch':['金沢建築館'],'komatsu':['宮本三郎美術館'],'minzoku':['金沢くらしの博物館'],'fukuinat':['福井市自然史博物館'],'kama':['九谷焼窯跡展示館']}

def fid_for(text,facilities,allowed):
    t=compact(text); found=set()
    for f in facilities:
        if f['id'] not in allowed:continue
        if any(compact(n) in t for n in [f['name']]+ALIASES.get(f['id'],[])):
            found.add(f['id'])
    return next(iter(found)) if len(found)==1 else None

def section(h,stop=('h1','h2','h3')):
    # Preserve line boundaries, do not accidentally absorb a later event.
    out=[]
    for node in h.next_elements:
        if node in h.descendants:continue
        if getattr(node,'name',None) in stop:break
        if isinstance(node,str) and node.parent.name not in ('script','style'):
            x=clean(node)
            if x:out.append(x)
        if len(out)>250:break
    return ' '.join(out)

def labeltext(text,label,stops):
    m=re.search(label+r'\s*[:：]?\s*(.*?)(?='+stops+r'|$)',text)
    return m.group(1).strip() if m else ''

# Explicit year only, or year supplied by a printed fiscal-year heading.
MD=r'(?:(?P<era>令和|平成)\s*)?(?:(?P<y>\d{1,4})\s*[年/.-]\s*)?(?P<m>\d{1,2})\s*[月/.-]\s*(?P<d>\d{1,2})\s*日?'
MD2=MD.replace('?P<','?P<b')
FLEX=re.compile(r'(?<![\d/])'+MD+r'\s*(?:\([^)]{1,12}\))?\s*(?:[~〜～−–—―-]|から)\s*'+MD2)

def flexible(text,fiscal=None,single=False):
    t=clean(text)
    def resolve(m,p,base=None):
        y=m[p+'y']; month=int(m[p+'m']); day=int(m[p+'d'])
        if y:
            y=int(y)+(2018 if m[p+'era']=='令和' else 1988 if m[p+'era']=='平成' else 0)
        elif base:y=base.year+(month<base.month)
        elif fiscal:y=fiscal+(month<4)
        else:return None
        return date(y,month,day) if 2000<=y<=2100 else None
    found=[]
    for m in FLEX.finditer(t):
        a=resolve(m,'');b=resolve(m,'b',dt.date.fromisoformat(a) if a else None)
        if a and b and a<=b:found.append((a,b,m))
    if found:return found
    # No fallback to a single day if an unparseable date range follows.
    if single:
        m=re.match(MD,t)
        if m:
            tail=t[m.end():];tail=re.sub(r'^\s*\([^)]{1,12}\)','',tail).strip()
            if re.match(r'^[~〜～−–—―-]\s*(?:令和|平成|\d{1,4}\s*[年/月/.-])',tail):return []
            a=resolve(m,'')
            if a:return [(a,a,m)]
    return []

def eventkind(title):
    if re.search(r'講演|講座|ギャラリートーク|解説会|展示解説|トーク|レクチャー|セミナー|ゼミナール|シンポジウム|座談会|対談|講義',title):return '講演'
    if re.search(r'見学|ツアー|特別公開|バックヤード|思索への誘い',title):return '見学会'
    if re.search(r'聴き比べ|実演|体験|ワークショップ|茶会',title):return '体験'
    return '展覧会'

def valid_title(title):return not re.search(r'終了しました|開催中止|休館|募集|応募|入館料|開館時間|公式ホームページ',title)

def manabi_summary(soup,url,facilities):
    rows=[]
    for h in soup.find_all('h3'):
        title=clean(h.get_text(' ',strip=True)).strip('【】〖〗')
        if not valid_title(title):continue
        text=section(h); venue=labeltext(text,'会場',r'開催日|開催期間|日時|お問合せ|定員|参加費')
        fid=fid_for(venue,facilities,MANABI_IDS)
        if not fid:continue
        field=labeltext(text,'(?:開催日|開催期間|日時)',r'お問合せ|定員|参加費|申込|休館日|開館時間')
        ds=flexible(field,single=True)
        # No fabricated dates for daily/weekly recurrences; explicit date ranges only.
        for a,b,_ in ds:
            e=row(fid,title,a,b,url,eventkind(title))
            if e:rows.append(e)
    return rows

def field_after(soup,labels):
    for h in soup.find_all(['h2','h3','h4','h5','h6','dt','th','strong','p']):
        if compact(h.get_text(' ',strip=True)) not in {compact(x) for x in labels}:continue
        if h.name=='th':
            n=h.find_next_sibling('td')
            if n:return clean(n.get_text(' ',strip=True))
        if h.name=='dt':
            n=h.find_next_sibling('dd')
            if n:return clean(n.get_text(' ',strip=True))
        # Headings may have nested wrappers: take first following paragraph or block.
        return section(h,('h1','h2','h3','h4','h5','h6','dt','th'))[:700]
    return ''

def page_title(soup):
    for h in soup.find_all(['h1','h2']):
        t=clean(h.get_text(' ',strip=True)).strip('【】〖〗')
        if len(t)>=5 and valid_title(t) and t not in ('イベント情報','展覧会','イベント詳細','企画展概要','基本情報') and not re.search(r'ホームページ|サイトマップ',t):return t
    return ''

def manabi_detail(soup,url,facilities):
    fid=fid_for(field_after(soup,['会場']),facilities,MANABI_IDS)
    title=page_title(soup)
    if not fid or not title:return []
    ds=flexible(field_after(soup,['開催期間','開催日','日時']).split('休館日')[0],single=True)
    return [learning_meta(e,soup,field_after(soup,['開催期間','開催日','日時'])) if LEARN_RE.search(title) else e for a,b,_ in ds if (e:=row(fid,title,a,b,url,eventkind(title)))]

def list_links(soup,url,pattern,limit=25,match=None):
    found=[]
    for a in soup.find_all('a',href=True):
        dest=urljoin(url,a['href']);u=urlparse(dest)
        if u.netloc!=urlparse(url).netloc or not re.search(pattern,u.path):continue
        if match and not match(clean(a.get_text(' ',strip=True))):continue
        if dest not in found:found.append(dest)
        if len(found)>=limit:break
    return found

def association(soup,url,fid):
    rows=[]
    for h in soup.find_all(['h2','h3','h4','h5']):
        if clean(h.get_text(' ',strip=True))!='展覧会':continue
        text=section(h,('h1','h2','h3','h4','h5'))
        ds=flexible(labeltext(text,'開催期間',r'■図録|図録|検索結果'))
        if not ds:continue
        # Exhibition title normally first paragraph; image alt is a backup.
        title=''
        for n in h.find_all_next(['h1','h2','h3','h4','h5','p','img','div'],limit=30):
            if n.name.startswith('h'):break
            if n.name=='img':
                alt=clean(n.get('alt',''))
                if len(alt)>=5 and valid_title(alt):title=alt.split('／')[0];break
            t=clean(n.get_text(' ',strip=True))
            if n.name=='p' and 5<=len(t)<=150 and '開催期間' not in t and valid_title(t):title=t;break
        if not title:continue
        for a,b,_ in ds:
            e=row(fid,title,a,b,url)
            if e:rows.append(e)
    return rows

def dated_links(soup,url,fid,pattern):
    rows=[]
    for link in soup.find_all('a',href=True):
        dest=urljoin(url,link['href'])
        if urlparse(dest).netloc!=urlparse(url).netloc or not re.search(pattern,urlparse(dest).path):continue
        t=clean(link.get_text(' ',strip=True));ds=flexible(t)
        if len(ds)!=1:continue
        a,b,m=ds[0];title=re.sub(r'^(?:開催中|開催予定|予告)\s*','',t[:m.start()]).strip()
        if not valid_title(title):continue
        e=row(fid,title,a,b,dest)
        if e:rows.append(e)
    return rows

def kaga(soup,url,facilities):
    rows=[];fid=None
    for h in soup.find_all(['h2','h3','h4']):
        t=clean(h.get_text(' ',strip=True))
        if h.name=='h2':fid=fid_for(t,facilities,{'kutani','kama'});continue
        if not fid or h.name!='h3' or not t.startswith('■') or not valid_title(t):continue
        title=t.lstrip('■ ');text=section(h,('h1','h2','h3'))
        field=labeltext(text,r'[【〖]\s*(?:会\s*期|日\s*時)[】〗]',r'[【〖]|■')
        for a,b,_ in flexible(field,single=True):
            e=row(fid,title,a,b,url,eventkind(title))
            if e:rows.append(e)
    return rows

def kanazu(soup,url):
    fiscal=None;rows=[]
    for h in soup.find_all(['h2','h3']):
        title=clean(h.get_text(' ',strip=True))
        if h.name=='h2':
            m=re.search(r'(20\d{2})年4月\s*[~〜～]\s*20\d{2}年3月',title)
            if m:fiscal=int(m[1])
            elif 'イベント' in title:break
            continue
        if not fiscal or not valid_title(title):continue
        text=section(h,('h1','h2','h3'))
        ds=flexible(text.split('会場')[0],fiscal=fiscal)
        for a,b,_ in ds:
            link=h.find('a',href=True);dest=urljoin(url,link['href']) if link else url
            if not valid_url(dest):dest=url
            e=row('kanazu',title,a,b,dest)
            if e:rows.append(e)
    return rows

def komatsu_detail(soup,url):
    title=page_title(soup)
    if not ('宮本三郎' in title or re.search(r'宮本三郎美術館',field_after(soup,['会場','場所']))):return []
    field=field_after(soup,['開催期間','日時'])
    if not field:
        t=clean(soup.get_text(' ',strip=True));field=labeltext(t,r'[【〖]日時[】〗]',r'[【〖]|■関連')
    return [e for a,b,_ in flexible(field) if (e:=row('komatsu',title,a,b,url))]

def natural_detail(soup,url):
    title=next((clean(h.get_text(' ',strip=True)) for h in soup.find_all(['h1','h2']) if '企画展「' in h.get_text()),'')
    if not title or '福井市自然史博物館' not in field_after(soup,['会場']):return []
    return [e for a,b,_ in flexible(field_after(soup,['開催期間'])) if (e:=row('fukuinat',title,a,b,url))]

# V3.1: event-list-specific learning programs. No inferred deadlines or annual recurrence.
LEARN_RE=re.compile(r'講演|講座|ギャラリートーク|展示解説|解説会|トーク|レクチャー|セミナー|ゼミナール|シンポジウム|座談会|対談|講義|見学|ツアー|特別公開|バックヤード|体験|ワークショップ')
FULL_DAY=re.compile(r'(?<![\d/])(?:(?:20\d{2}|令和\s*\d{1,2})\s*年\s*\d{1,2}月\s*\d{1,2}日|20\d{2}[/.-]\d{1,2}[/.-]\d{1,2})')
DAY_JP=re.compile(r'(?:(?P<year>20\d{2})年\s*)?(?P<month>\d{1,2})月\s*(?P<day>\d{1,2})日')

def learning_kind(title,speaker=''):
    t=clean(title+' '+speaker)
    if re.search(r'学芸員|ギャラリートーク|展示解説|解説会',t):return 'curator'
    if re.search(r'見学|ツアー|特別公開|バックヤード',t):return 'tour'
    if re.search(r'ワークショップ|体験|実演',t):return 'workshop'
    if re.search(r'作家|建築家|アーティスト|画家|彫刻家|デザイナー',t) and LEARN_RE.search(t):return 'artist'
    if re.search(r'講座|セミナー|ゼミナール|講義',t):return 'course'
    if LEARN_RE.search(t):return 'talk'
    return None

def learning_meta(e,soup=None,date_text=''):
    speaker=field_after(soup,['講師','登壇者','出演者','ゲスト','解説者']) if soup else ''
    if speaker and len(speaker)<=180:e['speaker']=speaker
    if date_text:
        times=re.search(r'(?<!\d)(?:午前|午後)?\s*\d{1,2}(?::[0-5]\d|時(?:\d{1,2}分)?)\s*(?:[~〜～−–—-]|から)\s*(?:午前|午後)?\s*\d{1,2}(?::[0-5]\d|時(?:\d{1,2}分)?)',clean(date_text))
        if times:e['timeText']=times.group(0).strip()
    if soup:
        deadline=field_after(soup,['申込締切','申込期限','申込み締切','申込締切日','応募締切','申込期間','受付期間'])
        if deadline:
            ds=flexible(deadline,single=True)
            if len(ds)==1:
                a,b,_=ds[0]
                if b<=e['start']:
                    e['registrationDeadline']=b
                    if a!=b:e['registrationStart']=a
        begin=field_after(soup,['申込開始','申込開始日','受付開始','受付開始日'])
        if begin:
            ds=flexible(begin,single=True)
            if len(ds)==1 and ds[0][0]<=e['start'] and ds[0][0]<=e.get('registrationDeadline',e['start']):e['registrationStart']=ds[0][0]
        registration=field_after(soup,['申込方法','申し込み方法','申込み','参加申込','申込','事前申込'])
        if registration and len(registration)<=180:e['registrationText']=registration
        elif re.search(r'申込不要|申し込み不要|事前申込不要',clean(soup.get_text(' ',strip=True))[:5000]):
            e['registrationText']='申込不要（公式案内を確認）'
        fee=field_after(soup,['参加費','料金','受講料'])
        if fee and len(fee)<=100:e['feeText']=fee
    k=learning_kind(e['title'],e.get('speaker',''))
    if k:e['learningType']=k
    return e

def learn_list(soup,url,fid,source):
    out=[];seen=set()
    for a in soup.find_all('a',href=True):
        dest=urljoin(url,a['href']);u=urlparse(dest)
        if u.netloc!=urlparse(url).netloc or not valid_url(dest):continue
        if source=='ishibi' and not re.fullmatch(r'/event/event-[^/]+/?',u.path):continue
        if source=='21' and not (u.path.endswith('/data_list.php') and re.search(r'(?:^|&)g=25(?:&|$)',u.query)):continue
        if source=='tad' and not re.fullmatch(r'/exhibition-event/\d+/?',u.path):continue
        t=clean(a.get_text(' ',strip=True))
        if not LEARN_RE.search(t) or re.search(r'〖終了〗|【終了】|アーカイブ配信|動画配信中|開催中止',t):continue
        if re.search(r'親子向け|小学生対象|中学生対象|幼児対象',t):continue
        m=FULL_DAY.search(t)
        if not m:continue
        if source=='ishibi':
            if m.start()>3:continue
            if re.match(r'\s*(?:\([^)]{1,12}\))?\s*[~〜～−–—-]\s*\d',t[m.end():]):continue
            title=re.sub(r'^\s*(?:\([^)]{1,12}\))?\s*開催\s*(?:展覧会関連|イベント)?\s*','',t[m.end():]).strip()
            date_text=m.group(0)
        else:
            title=re.sub(r'^トーク・セミナー\s*','',t[:m.start()].strip())
            date_text=re.split(r'開催予定|開催中|レクチャー・トーク|親子向け|ワークショップ|ツアー',t[m.start():],maxsplit=1)[0].strip()
            if not LEARN_RE.search(title):continue
        if not valid_title(title):continue
        # For explicit comma-separated Japanese dates use only known years, and avoid converting a range into daily events.
        dts=[]
        if source=='tad':
            y=None;prev_month=None
            if re.search(r'[～〜~]|から',date_text) and not re.search(r'[,、・]',date_text):
                # A time range after one day is allowed; a date range is not.
                if len(list(DAY_JP.finditer(date_text)))>1:continue
            for dm in DAY_JP.finditer(date_text):
                if dm['year']:y=int(dm['year'])
                if y is None:continue
                mo=int(dm['month'])
                if not dm['year'] and prev_month and mo<prev_month:continue
                prev_month=mo
                if (d:=date(y,mo,dm['day'])):dts.append(d)
        else:
            # These indexes have long descriptions. For now handle single date programs only.
            tail=date_text[len(m.group(0)):]
            if source=='21' and (re.search(r'(?:[~〜～−–—-]|から)\s*(?:\d+年)?\s*\d+月|[,、・]\s*(?:\d+年)?\s*\d+月',tail) or len(list(DAY_JP.finditer(date_text)))>1):continue
            ds=flexible(m.group(0),single=True);dts=[x[0] for x in ds]
        active=[d for d in dict.fromkeys(dts) if d>=TODAY.isoformat()]
        if not active or dest in seen:continue
        seen.add(dest)
        # Detail reads limited to known upcoming events on same official site.
        detail=None;actual=dest
        if len(seen)<=12:
            try:detail,actual=fetch(dest)
            except Exception as ex:print('learning detail unavailable',str(ex)[:100])
        for d in active:
            e=row(fid,title,d,d,actual,eventkind(title))
            if e:
                # Series-wide information cannot be applied to each separate session.
                dtfield=field_after(detail,['開催日時','日時','期間','開催日']) if detail and len(dts)==1 else date_text if len(dts)==1 else ''
                learning_meta(e,detail if len(dts)==1 else None,dtfield)
                if source=='tad' and detail and len(dts)>1:
                    common=field_after(detail,['日時'])
                    if '各回' in common:learning_meta(e,None,common.split('各回',1)[1])
                    body=field_after(detail,['内容'])
                    dd=dt.date.fromisoformat(d)
                    # A date-specific session description in the official series table.
                    pattern=rf'第\d+回[^月]{{0,8}}{dd.month}月{dd.day}日\s*(?:\([^)]{{1,8}}\))?\s*[「『]([^」』]{{1,120}})[」』]\s*講師[：:]\s*([^。]{{1,150}})'
                    mm=re.search(pattern,body)
                    if mm:
                        # retain stable series title/id; optional detail text only.
                        e['sessionTitle']=mm[1];e['speaker']=mm[2].split('氏',1)[0]+'氏' if '氏' in mm[2] else mm[2]
                if e.get('learningType'):out.append(e)
    return out

# V3.2: explicit official schedules and conservative, bounded discovery.
# Never treat publication dates or registration dates as event dates.
from urllib.parse import urldefrag
NANAO='v3-023'
NANAO_HOME='https://nanao-art-museum.jp/'
NANAO_SCHEDULE_RE=r'/20\d{2}-20\d{2}/?$'
MONTH_DAY=r'(?:(?P<y>20\d{2})\s*[年/.-]\s*)?(?P<m>\d{1,2})\s*[月/]\s*(?P<d>\d{1,2})\s*日?'

def printed_fiscal(soup,url):
    # The schedule URL has the two explicit years; check consecutive years.
    m=re.search(r'/((?:20)\d{2})-((?:20)\d{2})/?$',urlparse(url).path)
    if m and int(m[2])==int(m[1])+1:return int(m[1])
    m=re.search(r'(20\d{2})年\s*4月\s*[~〜～−–—-]\s*(20\d{2})年\s*3月',clean(soup.get_text(' ',strip=True)))
    if m and int(m[2])==int(m[1])+1:return int(m[1])
    return fiscal_year(soup)

def context_range(text,fiscal=None):
    # Include the Japanese omitted end month, e.g. 12月25日～27日.
    t=clean(text)
    m=re.search(r'(?<![\d/])'+MONTH_DAY+r'\s*(?:\([^)]{1,20}\))?\s*[~〜～−–—―-]\s*(?:(?P<ey>20\d{2})\s*[年/.-]\s*)?(?:(?P<em>\d{1,2})\s*[月/]\s*)?(?P<ed>\d{1,2})\s*日',t)
    if m:
        mo=int(m['m']); y=int(m['y']) if m['y'] else fiscal+(mo<4) if fiscal else None
        if not y:return []
        em=int(m['em'] or mo);ey=int(m['ey']) if m['ey'] else y+(em<mo)
        a,b=date(y,mo,m['d']),date(ey,em,m['ed'])
        if a and b and a<=b:return [(a,b,m)]
    return flexible(t,fiscal)

def text_lines(soup):
    body=soup.select_one('main') or soup.select_one('article') or soup
    return [clean(t) for t in body.stripped_strings if clean(t)]

def nanao_schedule(soup,url):
    fy=printed_fiscal(soup,url);out=[]
    if not fy:return out
    # The venue marks each schedule block with ●第…展示室; use only the
    # title between that heading and ■会期. Never pick up the admission dates.
    lines=text_lines(soup)
    anchors={compact(a.get_text(' ',strip=True)):urljoin(url,a['href']) for a in soup.find_all('a',href=True) if valid_url(urljoin(url,a['href'])) and urlparse(urljoin(url,a['href'])).netloc==urlparse(url).netloc}
    for i,line in enumerate(lines):
        if not re.match(r'^●第[\d・･、]+展示室',line):continue
        block=[]
        for t in lines[i+1:i+14]:
            if t.startswith('●'):break
            block.append(t)
        idx=next((j for j,t in enumerate(block) if re.match(r'^■\s*会\s*期',t)),None)
        if idx is None or idx==0:continue
        title=' '.join(block[:idx]); txt=' '.join(block[idx:idx+3]);
        if not valid_title(title):continue
        ds=context_range(txt,fy)
        if len(ds)!=1:continue
        a,b,_=ds[0]
        if i==next((j for j,t in enumerate(lines) if re.match(r'^●第[\d・･、]+展示室',t)),i) and not re.search(r'20\d{2}年',txt):
            # An exhibit spanning fiscal-year opening belongs to previous February/March.
            if int(a[5:7])<4 and int(b[5:7])>=4:
                a=date(fy,int(a[5:7]),int(a[8:10]));b=date(fy,int(b[5:7]),int(b[8:10]))
                if not a or not b:continue
        dest=anchors.get(compact(title),url)
        # A linked title may be split into multiple text nodes.
        if dest==url:
            dest=next((v for k,v in anchors.items() if len(k)>6 and k==compact(title)),url)
        e=row(NANAO,title,a,b,dest)
        if e:out.append(e)
    # Separate civic gallery list, not the duplicated collection table.
    in_gallery=False
    for i,line in enumerate(lines):
        if '●市民ギャラリー●' in line:in_gallery=True;continue
        if '●池田コレクション' in line:break
        if not in_gallery or not re.match(r'^会\s*期\s*[:：]',line) or i==0:continue
        title=lines[i-1];ds=context_range(line,fy)
        if len(ds)==1 and valid_title(title):
            a,b,_=ds[0];e=row(NANAO,title,a,b,url,free=bool(i+1<len(lines) and re.match(r'観覧料\s*[:：]\s*無料',lines[i+1])))
            if e:out.append(e)
    return out

def nanao_related(soup,url,exhibit):
    # Bound month/day to the parent exhibition's known date range, even over New Year.
    out=[];lines=text_lines(soup);active=False
    start=dt.date.fromisoformat(exhibit['start']);end=dt.date.fromisoformat(exhibit['end'])
    for i,line in enumerate(lines):
        if '関連イベント' in line:active=True;continue
        if not active or not line.startswith('★'):continue
        block=[]
        for t in lines[i+1:i+70]:
            if t.startswith(('★','♦','◆','●')):break
            block.append(t)
        title=re.split(r'\s*[【〖《]',line.lstrip('★ ').strip())[0]
        if not valid_title(title) or any('開催中止' in t for t in block):continue
        # Only the labeled date section or schedule table; no application dates.
        j=next((j for j,t in enumerate(block) if re.match(r'^日時\s*[:：]?$',t)),None)
        if j is None:continue
        dates_text=[]
        for t in block[j+1:j+25]:
            if re.match(r'^(?:対象|定員|講師|出演|会場|ギャラリートークの所要時間|ギャラリートーク講師|申込|参加費|観覧料)\s*[:：]?$',t) or t.startswith('※'):break
            dates_text.append(t)
        days_found=set()
        for m in re.finditer(MONTH_DAY,' '.join(dates_text)):
            for y in range(start.year,end.year+1):
                if m['y'] and int(m['y'])!=y:continue
                d=date(y,m['m'],m['d'])
                if d and start.isoformat()<=d<=end.isoformat():days_found.add(d)
        for d in sorted(days_found):
            kind='体験' if re.search(r'作ろう|作り|紙芝居|上映|劇場',title) else eventkind(title)
            e=row(NANAO,title,d,d,url,kind)
            if e:
                if kind=='体験' and not LEARN_RE.search(title):e['learningType']='workshop'
                speaker_idx=next((k for k,t in enumerate(block) if re.match(r'^(?:ギャラリートーク講師|講師|出演)\s*[:：]?$',t)),None)
                if speaker_idx is not None and speaker_idx+1<len(block):e['speaker']=block[speaker_idx+1][:150]
                learning_meta(e,None,' '.join(dates_text));e['parentTitle']=exhibit['title']
                out.append(e)
    return out

def nanao_sources(soup,url):
    out=nanao_schedule(soup,url)
    for e in list(out):
        if e['url']==url:continue
        try:
            detail,dest=fetch(e['url']);out.extend(nanao_related(detail,dest,e))
        except Exception as ex:print('nanao related unavailable',str(ex)[:120])
    return out

def explicit_detail(soup,url,fid):
    title=page_title(soup)
    if not title:return []
    # Recognize heading / table labels plus inline paragraph labels, not arbitrary dates.
    label=r'^(?:■\s*)?(?:会\s*期|開催期間|開催日時|開催日|日\s*時|期\s*日)\s*[:：]\s*(.*)'
    field=field_after(soup,['会期','開催期間','開催日','開催日時','日時','期日'])
    if not field:
        lines=text_lines(soup)
        for i,l in enumerate(lines):
            m=re.match(label,l)
            if m:
                field=m[1] or (lines[i+1] if i+1<len(lines) else '')
                if field:break
        if not field:
            for tr in soup.find_all('tr'):
                cells=tr.find_all(['th','td'],recursive=False)
                if len(cells)>=2 and compact(cells[0].get_text(' ',strip=True)) in {'会期','開催期間','開催日','開催日時','日時','期日'}:
                    field=clean(cells[1].get_text(' ',strip=True));break
    ds=context_range(field) if field else []
    if not ds and field and LEARN_RE.search(title):ds=flexible(field,single=True)
    # Use dated heading link pattern for an explicitly dated dinosaur event path.
    if not ds and fid=='v3-070' and LEARN_RE.search(title):
        m=re.search(r'/event/(?:index\.php/)?20\d{2}/(20\d{2})(\d{2})(\d{2})/?$',urlparse(url).path)
        if m:
            d=date(*m.groups())
            if d and re.search(r'日時|開催日|期日',clean(soup.get_text(' ',strip=True))):ds=[(d,d,None)]
    if len(ds)!=1:return []
    a,b,_=ds[0];e=row(fid,title,a,b,url,eventkind(title))
    return [learning_meta(e,soup,field) if LEARN_RE.search(title) else e] if e else []

def heading_ranges(soup,url,fid):
    out=[]
    for h in soup.find_all(['h2','h3','h4']):
        title=clean(h.get_text(' ',strip=True));a=h.find('a',href=True)
        if not a or not 5<=len(title)<=180 or not valid_title(title):continue
        dest=urljoin(url,a['href'])
        if not valid_url(dest) or urlparse(dest).netloc!=urlparse(url).netloc:continue
        # Only the immediate following block or same-card sibling; not other headings.
        nxt=h.find_next_sibling()
        if nxt is None or nxt.name in ('h1','h2','h3','h4'):continue
        ds=context_range(clean(nxt.get_text(' ',strip=True)))
        if len(ds)==1:
            x,y,_=ds[0];e=row(fid,title,x,y,dest,eventkind(title))
            if e:out.append(e)
    return out

def wajima_index(soup,url):
    out=[]
    for a in soup.find_all('a',href=True):
        t=clean(a.get_text(' ',strip=True));dest=urljoin(url,a['href'])
        if not re.match(r'^(開催中の展覧会|次回開催の展覧会)',t) or '/events/event/' not in dest:continue
        ds=context_range(t)
        if len(ds)!=1:continue
        x,y,m=ds[0];title=re.sub(r'^(開催中の展覧会|次回開催の展覧会)\s*','',t[:m.start()]).strip()
        if (e:=row('v3-026',title,x,y,dest)):out.append(e)
    return out

def dinosaur_index(soup,url):
    out=[]
    for a in soup.find_all('a',href=True):
        title=clean(a.get_text(' ',strip=True));dest=urljoin(url,a['href']);u=urlparse(dest)
        m=re.fullmatch(r'/event/(20\d{2})(\d{2})(\d{2})\.jpg',u.path)
        if not m or u.netloc!=urlparse(url).netloc or not LEARN_RE.search(title) or re.search('子ども|親子|中止|終了',title):continue
        d=date(*m.groups());block=a.find_parent('dd') or a.find_parent('li') or a.parent
        prev=block.find_previous_sibling('dt') if block else None
        text=clean((prev.get_text(' ',strip=True)+' ' if prev else '')+(block.get_text(' ',strip=True) if block else ''))
        if not d or not re.search(r'(?<!\d)'+str(int(m[2]))+r'月\s*'+str(int(m[3]))+r'日',text):continue
        e=row('v3-070',title,d,d,dest,'講演')
        if e:
            learning_meta(e,None,text)
            if '申し込み不要' in text:e['registrationText']='申込不要（公式案内を確認）'
            out.append(e)
    return out

def nishida_index(soup,url):
    out=[];lines=text_lines(soup);fy=printed_fiscal(soup,url)
    if not fy:
        m=re.search(r'(20\d{2})年度\s*西田幾多郎哲学講座',' '.join(lines));fy=int(m[1]) if m else None
    for i,t in enumerate(lines):
        if '特別展' not in t or not valid_title(t) or i+1>=len(lines):continue
        nxt=lines[i+1];m=re.match(r'^会\s*期\s*[:：]\s*(.*)',nxt)
        if not m:continue
        ds=flexible(m[1] or (lines[i+2] if i+2<len(lines) else ''),fy)
        if len(ds)==1:
            a,b,_=ds[0];e=row('v3-008',t,a,b,url)
            if e:out.append(e)
    # The printed annual philosophy course table contains date, subject and speaker.
    for table in soup.find_all('table'):
        trs=table.find_all('tr');year=fy
        if not year:continue
        for tr in trs:
            cells=[clean(c.get_text(' ',strip=True)) for c in tr.find_all(['td','th'],recursive=False)]
            if len(cells)!=4 or not re.fullmatch(r'[①②③④⑤⑥⑦⑧⑨⑩\d]+',cells[0]):continue
            if not ('時' in cells[1] or ':' in cells[1]) or '中止' in ' '.join(cells):continue
            ds=flexible(cells[1],year,single=True)
            if len(ds)!=1:continue
            a,b,_=ds[0];e=row('v3-008','西田幾多郎哲学講座：'+cells[2],a,b,url,'講演')
            if e:
                e['learningType']='course'
                if cells[3] not in ('^','〃',''):e['speaker']=cells[3]
                out.append(learning_meta(e,None,cells[1]))
    return out

# Source coverage is intentionally bounded: only official same-host event links,
# with an explicit title and a labeled date. Directories and shared portals excluded.
DISCOVER_RE=re.compile(r'展覧会|企画展|特別展|コレクション展|講演会|講座|ギャラリートーク|展示解説|セミナー|ワークショップ|イベント|年間スケジュール')
def discover_links(soup,url,limit=3):
    out=[];seen=set()
    for a in soup.find_all('a',href=True):
        t=clean(a.get_text(' ',strip=True));dest=urldefrag(urljoin(url,a['href']))[0];u=urlparse(dest)
        if not valid_url(dest) or u.netloc!=urlparse(url).netloc or dest==url or dest in seen:continue
        if not DISCOVER_RE.search(t) or re.search(r'過去|終了|募集|中止|チケット|予約|PDF|ブログ',t) or u.path.lower().endswith(('.pdf','.jpg','.png','.zip')):continue
        # Must look like an event detail/index path, not arbitrary website actions.
        if not re.search(r'event|exhibit|exhibition|kikaku|special|lecture|schedule|program|kouza|/20\d{2}',u.path,re.I):continue
        seen.add(dest);out.append(dest)
        if len(out)>=limit:break
    return out


def extra_sources(facilities):
    rows=[]; attempted={};errors={}
    def run(ids,label,url,fn):
        for fid in ids:attempted.setdefault(fid,set()).add(label)
        try:
            soup,dest=fetch(url);r=fn(soup,dest);rows.extend((e,label) for e in r)
            print(label, len(r), url)
        except Exception as ex:
            for fid in ids:errors.setdefault(fid,[]).append(f'{label}: {ex}')
            print('source error',label,str(ex)[:180])
    def nanao_home(s,u):
        links=list_links(s,u,NANAO_SCHEDULE_RE,4)
        if not links:raise RuntimeError('年間展覧会ページのリンク未確認')
        for link in links:run({NANAO},'七尾美術館・年間展覧会と関連催事',link,nanao_sources)
        return []
    run({NANAO},'七尾美術館・年間予定の探索',NANAO_HOME,nanao_home)
    # Current annual schedule is an explicit fallback, not a replacement for future discovery.
    run({NANAO},'七尾美術館・年間展覧会と関連催事','https://nanao-art-museum.jp/2026-2027',nanao_sources)
    run({'v3-026'},'輪島漆芸美術館・展覧会','https://www.art.city.wajima.ishikawa.jp/',wajima_index)
    run({'v3-008'},'西田哲学館・企画展と講座','https://www.nishidatetsugakukan.org/',nishida_index)
    run({'v3-020'},'加賀市美術館・展覧会一覧','https://kagabi.kagashi-ss.com/event/',lambda s,u:heading_ranges(s,u,'v3-020'))
    def targeted_index(s,u,fid,pattern):
        for link in list_links(s,u,pattern,10):
            run({fid},'公式イベント詳細',link,lambda x,y:explicit_detail(x,y,fid))
        return []
    for url in ('https://nanao-af.jp/glass/','https://nanao-af.jp/glass/event-program/'):
        run({'v3-024'},'能登島ガラス美術館・展覧会と教育普及',url,lambda s,u:targeted_index(s,u,'v3-024',r'/glass/(?:exhibition20\d{2}|event-program20\d{2})[^/]+/?$'))
    run({'v3-070'},'恐竜博物館・学びの講座','https://www.dinosaur.pref.fukui.jp/event/',lambda s,u:dinosaur_index(s,u)+targeted_index(s,u,'v3-070',r'/event/(?:index\.php/)?20\d{2}/20\d{6}/?$'))
    for fid,label,url,source in [
        ('ishibi','石川県立美術館・講座イベント','https://www.ishibi.pref.ishikawa.jp/event/','ishibi'),
        ('21','金沢21世紀美術館・トークイベント','https://www.kanazawa21.jp/event/','21'),
        ('toyamaart','富山県美術館・トークセミナー','https://tad-toyama.jp/exhibition-event/category/event/seminar','tad')]:
        run({fid},label,url,lambda s,u,fid=fid,source=source:learn_list(s,u,fid,source))
    run(MANABI_IDS,'まなびの広場・施設一覧',MANABI+'/archives/news/7781',lambda s,u:manabi_summary(s,u,facilities))
    # Discover new facility summary notices and event details, with a bounded request budget.
    def manabi_index(s,u):
        for link in list_links(s,u,r'^/archives/event/\d+/?$',25):
            run(MANABI_IDS,'まなびの広場・個別情報',link,lambda x,y:manabi_detail(x,y,facilities))
        return []
    run(MANABI_IDS,'まなびの広場・イベント一覧',MANABI+'/archives/event',manabi_index)
    def news(s,u):
        for link in list_links(s,u,r'^/archives/news/\d+/?$',4,lambda t:'文化・芸術施設イベント' in t):
            run(MANABI_IDS,'まなびの広場・施設一覧',link,lambda x,y:manabi_summary(x,y,facilities))
        return []
    run(MANABI_IDS,'まなびの広場・新着',MANABI+'/archives/news',news)
    for fid,mid in {'honda':2325,'arch':5760,'gold':2278,'rek':2259,'fukuihist':2370,'kutani':2246,'v3-023':2248}.items():
        run({fid},'日本博物館協会',f'https://www.j-muse.or.jp/introduction/detail/?mid={mid}',lambda s,u,fid=fid:association(s,u,fid))
    run({'ishibi'},'石川県立美術館・展覧会','https://www.ishibi.pref.ishikawa.jp/',lambda s,u:dated_links(s,u,'ishibi',r'^/exhibition/[^/]+'))
    run({'kutani','kama'},'加賀市・文化施設イベント','https://www.city.kaga.ishikawa.jp/ed/bunka_shinko/16804.html',lambda s,u:kaga(s,u,facilities))
    run({'kanazu'},'金津創作の森・年間予定','https://sosaku.jp/event/schedule/',kanazu)
    for path in ('','scheduled','event'):
        run({'fukuiart'},'福井県立美術館・展覧会','https://fukui-kenbi.pref.fukui.lg.jp/exhibition/'+path,lambda s,u:dated_links(s,u,'fukuiart',r'/archives/\d+'))
    run({'fukuinat'},'福井市・企画展','https://www.city.fukui.lg.jp/kankou/kankou/jouhou/p073576.html',natural_detail)
    def komatsu_index(s,u):
        for link in list_links(s,u,r'/event/detail_\d+\.html$',12,lambda t:'宮本三郎' in t):
            run({'komatsu'},'こまつ観光ナビ',link,komatsu_detail)
        return []
    run({'komatsu'},'こまつ観光ナビ・一覧','https://www.komatsuguide.jp/event/index_1_2_1.html',komatsu_index)
    run({'rek'},'歴博・ゼミナール','https://ishikawa-rekihaku.jp/special/special_top.php?cd=2026022706',rek_lectures)
    run({'rek'},'歴博・年間展示','https://www.ishikawa-rekihaku.jp/exhibition/schedule.html',rek_schedule)
    run({f['id'] for f in facilities if f.get('region')=='福井'},'福井ミュージアムズ','https://fukui-archive.com/',lambda s,u:fukui_topics(s,u,facilities))
    return rows,attempted,errors

def extend_facilities(data, seed):
    existing={f['id']:f for f in data['facilities']}
    for f in seed['facilities']:
        if f['id'] not in existing: data['facilities'].append(dict(f)); existing[f['id']]=data['facilities'][-1]
    for fid,meta in seed.get('metadata',{}).items():
        if fid in existing: existing[fid].update(meta)
    if not data.get('v3SeedApplied'):
        # Preserve matching pre-existing event IDs.
        merge(data['events'],seed.get('initialEvents',[]))
        cm={(c['facilityId'],c['start'],c['end']):c for c in seed.get('initialClosures',[])}
        cm.update({(c['facilityId'],c['start'],c['end']):c for c in data.get('closures',[])})
        data['closures']=list(cm.values());data['v3SeedApplied']=True
    for f in data['facilities']:
        if f.get('sourceGroup')=='toyama':TOYAMA_IDS.add(f['id'])
        if f.get('sourceGroup')=='manabi':MANABI_IDS.add(f['id'])

def fiscal_year(soup):
    for h in soup.find_all(['h1','h2','h3','h4','caption']):
        m=re.search(r'(令和)?(\d{1,4})年度',clean(h.get_text(' ',strip=True)))
        if m:
            y=int(m[2])+(2018 if m[1] else 0)
            if 2000<=y<=2100:return y
    return None

def rek_lectures(soup,url):
    fiscal=fiscal_year(soup); out=[]
    if not fiscal:return out
    for tr in soup.find_all('tr'):
        cells=[clean(c.get_text(' ',strip=True)) for c in tr.find_all('td',recursive=False)]
        if len(cells)!=4 or not cells[0].isdigit():continue
        ds=flexible(cells[1],fiscal,single=True)
        if len(ds)!=1 or ds[0][0]!=ds[0][1]:continue
        a,b,_=ds[0]; title=cells[3]
        if not valid_title(title):continue
        e=row('rek','れきはくゼミナール：'+title,a,b,url,'講演',False)
        if e:
            e['speaker']=cells[2];e['learningType']='course';out.append(e)
    return out

def rek_schedule(soup,url):
    fiscal=fiscal_year(soup);out=[]
    if not fiscal:return out
    for h in soup.find_all('h4'):
        title=clean(h.get_text(' ',strip=True)); text=section(h,('h1','h2','h3','h4'))
        for a,b,_ in flexible(text[:100],fiscal):
            if valid_title(title) and (e:=row('rek',title,a,b,url)):out.append(e)
            break
    return out

def closure_rows(soup,url,fid):
    out=[]
    if fid=='ishibi':
        # Limit to explicitly labeled annual closure section, not hours or fee dates.
        h=next((h for h in soup.find_all(['h3','h4','h5']) if '今年度の休館日' in clean(h.get_text(' ',strip=True))),None)
        if not h:return out
        text=section(h,('h1','h2','h3','h4','h5'))
    else:
        text=field_after(soup,['日程','日　程']) or ''
        if not text or '休館日' not in clean(soup.get_text(' ',strip=True)):return out
    for a,b,_ in flexible(text):
        if b>=TODAY.isoformat():out.append(dict(facilityId=fid,start=a,end=b,title='公式休館日（美術館は展示室閉室の場合あり）' if fid=='ishibi' else '全館休館日',url=url,checked=TODAY.isoformat()))
    return out

def fukui_topics(soup,url,facilities):
    # Use a detail page only when event date is explicitly labeled; never publication dates.
    allowed={f['id'] for f in facilities if f.get('region')=='福井'};out=[];seen=set()
    for a in soup.find_all('a',href=True):
        t=clean(a.get_text(' ',strip=True));fid=fid_for(t,facilities,allowed);dest=urljoin(url,a['href'])
        if not fid or not valid_url(dest) or dest in seen or not re.search('展覧会|企画展|特別展|講演|講座|体験|シンポジウム',t):continue
        if len(seen)>=12:break
        seen.add(dest)
        try:
            detail,actual=fetch(dest);field=field_after(detail,['開催期間','開催日','会期','日時','開催日時'])
            title=page_title(detail)
            if not field or not title or not valid_title(title):continue
            for x,y,_ in flexible(field,single=True):
                e=row(fid,title,x,y,actual,eventkind(title))
                if e:out.append(e)
        except Exception as ex:print('fukui detail unavailable',str(ex)[:100])
    return out

def main():
    path=ROOT/'catalog.json'; data=json.loads(path.read_text(encoding='utf-8')); facilities=data['facilities']; events=data['events']; status={}
    seed=ROOT/'facilities-v3.json'
    if seed.exists():extend_facilities(data,json.loads(seed.read_text(encoding='utf-8')))
    else:raise RuntimeError('facilities-v3.json がありません')
    patch=ROOT/'updates-v32.json'
    if patch.exists():
        v32=json.loads(patch.read_text(encoding='utf-8'))
        for f in facilities:
            f.update(v32.get('metadata',{}).get(f['id'],{}))
        if not data.get('v32SeedApplied'):
            for e in v32.get('events',[]):
                if not any(o['facilityId']==e['facilityId'] and o['start']==e['start'] and titlekey(o['title'])==titlekey(e['title']) for o in events):merge(events,[e])
            cm={(q['facilityId'],q['start'],q['end']):q for q in v32.get('closures',[])}
            cm.update({(q['facilityId'],q['start'],q['end']):q for q in data.get('closures',[])})
            data['closures']=list(cm.values())
            data['v32SeedApplied']=True
    else:raise RuntimeError('updates-v32.json がありません')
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
    # Resolve association directory links to individual member pages when exact names match.
    try:
        directory,base=fetch('https://museums.toyamaken.jp/area/')
        names={compact(a.get_text(' ',strip=True)):urljoin(base,a['href']) for a in directory.find_all('a',href=True) if '/museum/' in urljoin(base,a['href']) and valid_url(urljoin(base,a['href']))}
        for f in facilities:
            if f.get('sourceGroup')=='toyama' and compact(f['name']) in names:f['url']=names[compact(f['name'])];f['directory']=True
    except Exception as ex:print('association directory unavailable',str(ex)[:120])
    for fid in TOYAMA_IDS:
        n=len({(e['title'],e['start']) for e in toy if e['facilityId']==fid});note(fid,'取得あり' if n else '取得エラー' if failures else '情報未確認',n,'富山県博物館協会（一部取得失敗）' if failures else '富山県博物館協会')
    extra,attempted,errors=extra_sources(facilities)
    for f in facilities:
        fid=f['id']
        if fid in TOYAMA_IDS:
            added=[e for e,label in extra if e['facilityId']==fid]
            if added:
                merge(events,added)
                combined=[e for e in toy if e['facilityId']==fid]+added
                note(fid,'取得あり',len({(titlekey(e['title']),e['start']) for e in combined}),'富山県博物館協会・専用イベントページ')
            continue
        rs=[e for e,label in extra if e['facilityId']==fid]
        labels={label for e,label in extra if e['facilityId']==fid}
        # Retain primary sources; prefer their links when available.
        direct_error=None;direct_ok=False
        try:
            if f.get('directory'):
                direct=[]
            else:
                soup,url=fetch(f['url']);direct=structured(soup,url,fid)
            if fid in HEADING_IDS:direct+=heading_events(soup,url,fid)
            rs+=direct;direct_ok=True
            if direct:labels.add('公式ページ')
        except Exception as ex:direct_error=str(ex)
        merge(events,rs)
        n=len({(titlekey(e['title']),e['start']) for e in rs})
        if n:note(fid,'取得あり',n,'・'.join(sorted(labels))+('（公式取得失敗、代替あり）' if direct_error else ''))
        elif direct_error:note(fid,'取得エラー',detail='代替情報なし / '+direct_error)
        else:note(fid,'情報未確認',detail='対応形式で日付付き情報なし'+('（代替サイト一部失敗）' if errors.get(fid) else ''))
    discovery_budget=24
    shared_urls={f['url'] for f in facilities if sum(g['url']==f['url'] for g in facilities)>1}
    offset=(TODAY.toordinal()//7*17)%len(facilities) if facilities else 0
    for f in facilities[offset:]+facilities[:offset]:
        if discovery_budget<=0 or time.monotonic()-STARTED>850:break
        fid=f['id']
        if f.get('directory') or f['url'] in shared_urls or urlparse(f['url']).netloc in {'www.kanazawa-museum.jp','komatsu-museum.jp','museum.bunka.go.jp','fukui-archive.com'} or fid in TOYAMA_IDS or status.get(fid,{}).get('status')=='取得あり':continue
        cached=PAGE_CACHE.get(f['url'])
        if not cached:continue
        soup,url=cached;found=[]
        for link in discover_links(soup,url,min(3,discovery_budget)):
            discovery_budget-=1
            try:
                detail,dest=fetch(link);found+=explicit_detail(detail,dest,fid)+structured(detail,dest,fid)
            except Exception as ex:errors.setdefault(fid,[]).append('公式詳細探索: '+str(ex))
        if found:
            merge(events,found);note(fid,'取得あり',len({(titlekey(e['title']),e['start']) for e in found}),'公式イベント詳細（追加探索）')
    repair_event_urls(events,facilities)
    # Refresh only authoritative closure sections; preserve previous values on failure.
    closures=data.get('closures',[])
    for fid,url in [('rek','https://ishikawa-rekihaku.jp/special/special_top.php?cd=2026022701'),('ishibi','https://www.ishibi.pref.ishikawa.jp/guide/hours/')]:
        try:
            soup,dest=fetch(url);new=closure_rows(soup,dest,fid)
            if new:
                closures=[c for c in closures if not(c['facilityId']==fid and c['url']==dest)]+new
        except Exception as ex:print('closure source unavailable',str(ex)[:120])
    data['closures']=closures
    for e in events:
        if re.search(r'^常設展|^常設展示',e['title']):e['kind']='常設展'
        elif not e.get('learningType'):
            k=learning_kind(e['title'],e.get('speaker',''))
            if k:e['learningType']=k
    # Even a failed run publishes diagnostics, but never replaces previous event data with an empty list.
    data['collection']={'attempted':dt.datetime.now(JST).isoformat(timespec='seconds'),'facilities':status,'method':'weekly-github-actions-v3.2','sourceErrors':{k:list(dict.fromkeys(v))[:5] for k,v in errors.items()}}
    if any(x['status']=='取得あり' for x in status.values()):data['checked']=TODAY.isoformat()
    data['revision']=max(int(data.get('revision',2))+1,int(time.time()))
    temp=path.with_suffix('.tmp');temp.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8');temp.replace(path)
    print(json.dumps({k:sum(v['status']==k for v in status.values()) for k in ('取得あり','情報未確認','取得エラー')},ensure_ascii=False))
if __name__=='__main__':main()
