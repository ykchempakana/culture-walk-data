import unittest
from bs4 import BeautifulSoup
from collector import dates,toyama,heading_events,merge,structured,TODAY
import datetime as dt
class Tests(unittest.TestCase):
 def test_dates(self):
  self.assertEqual([(a,b) for a,b,_ in dates('令和8年11月11日(水)～令和9年4月18日(日)')],[('2026-11-11','2027-04-18')])
  self.assertEqual([(a,b) for a,b,_ in dates('2026/12/01〜2027/01/31')],[('2026-12-01','2027-01-31')])
 def test_toyama(self):
  a=TODAY.isoformat().replace('-','/');b=(TODAY+dt.timedelta(days=5)).isoformat().replace('-','/');s=BeautifulSoup(f'<ul><li>{a}〜{b}<a href="/exhibition/test/">花と緑の作品展</a>（富山県中央植物園）</li></ul>','html.parser');r=toyama(s,'https://museums.toyamaken.jp/exhibition/',[{'id':'plant','name':'富山県中央植物園'}]);self.assertEqual(len(r),1);self.assertEqual(r[0]['facilityId'],'plant');self.assertEqual(r[0]['url'],'https://museums.toyamaken.jp/exhibition/test/');e=[];merge(e,r);merge(e,r);self.assertEqual(len(e),1)
 def test_heading(self):
  a=TODAY.isoformat().replace('-','/');b=(TODAY+dt.timedelta(days=5)).isoformat().replace('-','/');s=BeautifulSoup(f'<h3>展覧会案内</h3><h4>企画展「花の美術」</h4><p>{a}～{b}</p>','html.parser');self.assertEqual(len(heading_events(s,'https://example.org/','daisetz')),1)
 def test_unchanged_id(self):
  a=TODAY.isoformat(); e=[dict(id='old',facilityId='21',title='第76回美術展',start=a,end=a,kind='展覧会',free=True)];merge(e,[dict(facilityId='21',title='第７６回美術展',start=a,end=a,kind='展覧会',free=False)]);self.assertEqual(len(e),1);self.assertEqual(e[0]['id'],'old')
class ExtraSourcesTests(unittest.TestCase):
 def setUp(self):
  self.a=TODAY.isoformat();self.b=(TODAY+dt.timedelta(days=10)).isoformat();self.span=f'{self.a} ～ {self.b}';self.fac=[{'id':'nakamura','name':'金沢市立中村記念美術館'},{'id':'saisei','name':'室生犀星記念館'},{'id':'kama','name':'九谷焼窯跡展示館'}]
 def soup(self,x):return BeautifulSoup(x,'html.parser')
 def test_manabi_summary(self):
  from collector import manabi_summary
  s=self.soup(f'<h2>中村記念美術館</h2><h3>【企画展「工芸の美」】</h3><p>会場：中村記念美術館</p><p>開催日：{self.span}</p><h3>毎日の実演</h3><p>会場：中村記念美術館</p><p>開催日：毎日３回</p><h3>別の展示</h3><p>会場：未登録施設</p><p>開催日：{self.span}</p>')
  r=manabi_summary(s,'https://example.org/',self.fac);self.assertEqual(len(r),1);self.assertEqual(r[0]['facilityId'],'nakamura');self.assertEqual(r[0]['end'],self.b)
 def test_manabi_detail(self):
  from collector import manabi_detail
  s=self.soup(f'<h1>企画展「犀星の書」</h1><h2>開催期間</h2><p>{self.span}<br>休館日：火曜</p><h2>会場</h2><p>室生犀星記念館</p><h2>参加費</h2><p>310円</p>')
  self.assertEqual(manabi_detail(s,'https://example.org/',self.fac)[0]['facilityId'],'saisei')
 def test_association(self):
  from collector import association
  s=self.soup(f'<h3>展覧会</h3><p>特別展「歴史と文化」</p><p>説明</p><ul><li>開催期間：{self.span}</li></ul><h3>展覧会</h3><p>日付なしの展覧会</p>')
  self.assertEqual(len(association(s,'https://example.org/','honda')),1)
 def test_kaga(self):
  from collector import kaga
  s=self.soup(f'<h2>九谷焼窯跡展示館</h2><h3>■秋期企画展 九谷焼の歴史</h3><h4>【会期】</h4><p>{self.span}</p><h4>【場所】</h4><p>展示棟</p>')
  self.assertEqual(len(kaga(s,'https://example.org/',self.fac)),1)
 def test_dated_link(self):
  from collector import dated_links
  s=self.soup(f'<a href="/exhibition/exhibition/archives/1">開催予定 美術の歴史展 {self.span}</a><a href="/news/archives/1">更新日 {self.a}</a>')
  self.assertEqual(len(dated_links(s,'https://example.org/','fukuiart',r'/exhibition/.*/archives/')),1)
 def test_flex(self):
  from collector import flexible
  self.assertEqual([(a,b) for a,b,_ in flexible('2027.1/23（土）～2027.3/22（月）')],[('2027-01-23','2027-03-22')]);self.assertEqual([(a,b) for a,b,_ in flexible('令和8年12月4日～12月25日')],[('2026-12-04','2026-12-25')]);self.assertFalse(flexible('毎週日曜3回',single=True));self.assertFalse(flexible('12月4日～12月25日'))
 def test_kanazu(self):
  from collector import kanazu
  y=TODAY.year if TODAY.month>=4 else TODAY.year-1
  s=self.soup(f'<h2>{y}年4月〜{y+1}年3月</h2><h3>自然と光の美術展</h3><p>{TODAY.month}月{TODAY.day}日～{TODAY.month}月{TODAY.day}日</p><p>会場：美術館</p><h2>イベント・他</h2>')
  self.assertEqual(len(kanazu(s,'https://example.org/')),1)
 def test_natural(self):
  from collector import natural_detail
  s=self.soup(f'<h2>企画展「自然の歴史」</h2><h2>開催期間</h2><p>{self.span}</p><h2>会場</h2><p>福井市自然史博物館</p>');self.assertEqual(len(natural_detail(s,'https://example.org/')),1)
 def test_komatsu(self):
  from collector import komatsu_detail
  s=self.soup(f'<h1>【企画展】宮本三郎 景色を望む</h1><p>【日時】</p><p>{self.span}</p><p>【入場料】</p><p>300円</p>');self.assertEqual(len(komatsu_detail(s,'https://example.org/')),1)
 def test_merge_prefix(self):
  e=[dict(id='original',facilityId='21',title='花と緑の作品展',start=self.a,end=self.b,kind='展覧会',free=False)]
  merge(e,[dict(facilityId='21',title='企画展「花と緑の作品展」',start=self.a,end=self.b,kind='展覧会',free=False)]);self.assertEqual(len(e),1);self.assertEqual(e[0]['id'],'original')
class LinkSafetyTests(unittest.TestCase):
 def test_reject_non_web_links(self):
  from collector import row,valid_url
  a=TODAY.isoformat()
  for url in ["javascript:alert('Coming This Winter');",'data:text/html,abc','//example.org','https://','https://example.org:99999','https://user:pass@example.org/']:
   self.assertFalse(valid_url(url));self.assertIsNone(row('kanazu','自然と光の美術展',a,a,url))
  self.assertTrue(valid_url('https://sosaku.jp/event/schedule/'))
 def test_kanazu_placeholder(self):
  from collector import kanazu
  y=TODAY.year if TODAY.month>=4 else TODAY.year-1
  s=BeautifulSoup(f"""<h2>{y}年4月〜{y+1}年3月</h2><h3><a href="javascript:alert('Coming This Winter');">akari image - あかり‘と’ 光の森 LIGHT IN NATURE</a></h3><p>{TODAY.month}月{TODAY.day}日～{TODAY.month}月{TODAY.day}日</p><p>会場：美術館</p>""",'html.parser')
  r=kanazu(s,'https://sosaku.jp/event/schedule/');self.assertEqual(len(r),1);self.assertEqual(r[0]['url'],'https://sosaku.jp/event/schedule/')
 def test_repair_existing(self):
  from collector import repair_event_urls
  e={'id':'auto-8c5a0f75a984648bf898','facilityId':'kanazu','title':'akari image - あかり‘と’ 光の森 LIGHT IN NATURE','start':'2027-01-16','end':'2027-03-07','url':"javascript:alert('Coming This Winter');"}
  expected={**e,'url':'https://sosaku.jp/event/schedule/'}
  repair_event_urls([e],[]);self.assertEqual(e,expected)
 def test_repair_general(self):
  from collector import repair_event_urls
  es=[{'id':'x','facilityId':'f','url':'#'},{'id':'y','facilityId':'f','url':'https://example.org/event'}]
  repair_event_urls(es,[{'id':'f','url':'https://example.org/'}]);self.assertEqual(es[0]['url'],'https://example.org/');self.assertEqual(es[1]['url'],'https://example.org/event')
 def test_invalid_date(self):
  from collector import row
  self.assertIsNone(row('kanazu','自然と光の美術展','2027-02-30','2027-03-07','https://example.org/'))
class V3Tests(unittest.TestCase):
 def test_lecture_fiscal_year(self):
  from unittest.mock import patch
  from collector import rek_lectures
  s=BeautifulSoup('<h3>令和8年度</h3><table><tr><td>8</td><td>1月16日（土）</td><td>学芸員</td><td>板碑にみる中世能登の宗教文化</td></tr></table>','html.parser')
  with patch('collector.TODAY',dt.date(2026,12,12)):
   r=rek_lectures(s,'https://example.org/');self.assertEqual(r[0]['start'],'2027-01-16');self.assertEqual(r[0]['kind'],'講演')
 def test_closure(self):
  from unittest.mock import patch
  from collector import closure_rows
  s=BeautifulSoup('<h3>休館日</h3><h4>今年度の休館日</h4><ul><li>2026年12月29日(火)～2027年1月3日(日)</li></ul><h3>観覧料</h3>','html.parser')
  with patch('collector.TODAY',dt.date(2026,12,12)):
   r=closure_rows(s,'https://example.org/','ishibi');self.assertEqual(len(r),1);self.assertEqual(r[0]['end'],'2027-01-03')
 def test_seed_keeps_old(self):
  from collector import extend_facilities
  d={'facilities':[{'id':'original','name':'旧施設'}],'events':[]};seed={'facilities':[{'id':'v3-001','name':'追加施設'}]}
  extend_facilities(d,seed);extend_facilities(d,seed);self.assertEqual(len(d['facilities']),2);self.assertEqual(d['facilities'][0]['id'],'original')
if __name__=='__main__':unittest.main()
