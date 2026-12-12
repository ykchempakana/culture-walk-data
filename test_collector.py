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
class V31Tests(unittest.TestCase):
 def setUp(self):
  from unittest.mock import patch
  self.p=patch('collector.TODAY',dt.date(2026,12,12));self.p.start();self.addCleanup(self.p.stop)
 def soup(self,x):return BeautifulSoup(x,'html.parser')
 def test_ishibi_learning(self):
  from collector import learn_list
  from unittest.mock import patch
  index=self.soup('<a href="/event/event-18890-2/">2027年1月23日（土） 開催 展覧会関連 前田家の茶道具 ギャラリートーク</a>')
  detail=self.soup('<table><tr><th>開催日時</th><td>1月23日（土）13時30分～14時</td></tr><tr><th>講師</th><td>当館学芸員</td></tr></table><p>申込不要</p>')
  with patch('collector.fetch',return_value=(detail,'https://example.org/event/event-18890-2/')):
   r=learn_list(index,'https://example.org/event/','ishibi','ishibi')
  self.assertEqual(len(r),1);self.assertEqual(r[0]['learningType'],'curator');self.assertEqual(r[0]['start'],'2027-01-23');self.assertEqual(r[0]['speaker'],'当館学芸員');self.assertEqual(r[0]['timeText'],'13時30分~14時');self.assertIn('申込不要',r[0]['registrationText'])
 def test_guest_and_deadline(self):
  from collector import learn_list
  from unittest.mock import patch
  index=self.soup('<a href="/data_list.php?d=2366&amp;g=25">ゲストによる特別講演会 2027年1月16日(土) 開催予定 レクチャー・トーク 説明</a>')
  detail=self.soup('<h5>期間：</h5><p>2027年1月16日(土) 14:00〜16:00</p><h5>申込期間：</h5><p>2026年12月15日～2027年1月10日</p><h5>申込方法</h5><p>公式サイトで申し込み</p>')
  with patch('collector.fetch',return_value=(detail,'https://example.org/data_list.php?d=2366&g=25')):
   r=learn_list(index,'https://example.org/event/','21','21')
  self.assertEqual(len(r),1);self.assertEqual(r[0]['registrationDeadline'],'2027-01-10');self.assertEqual(r[0]['registrationStart'],'2026-12-15');self.assertEqual(r[0]['timeText'],'14:00〜16:00')
 def test_series_no_fake_dates(self):
  from collector import learn_list
  from unittest.mock import patch
  index=self.soup('<a href="/exhibition-event/20693">トーク・セミナー TADアート・レクチャー（全5回） 2026年9月6日、10月31日、11月28日、2027年2月7日、3月13日</a>')
  with patch('collector.fetch',side_effect=RuntimeError('offline')):
   r=learn_list(index,'https://example.org/exhibition-event/','toyamaart','tad')
  self.assertEqual([e['start'] for e in r],['2027-02-07','2027-03-13']);self.assertTrue(all(e['start']==e['end'] for e in r))
 def test_skip_ambiguous_and_cancelled(self):
  from collector import learn_list
  from unittest.mock import patch
  index=self.soup('<a href="/data_list.php?d=1&amp;g=25">講演会 2027年1月16日(土)〜1月20日(水) 開催予定</a><a href="/data_list.php?d=2&amp;g=25">講演会 2027年1月16日(土) 開催中止</a>')
  with patch('collector.fetch') as f:
   self.assertEqual(learn_list(index,'https://example.org/event/','21','21'),[]);f.assert_not_called()
 def test_preserve_id_and_first_seen(self):
  from collector import merge
  old=dict(id='old',facilityId='21',title='ギャラリートーク',start='2027-01-16',end='2027-01-16',kind='見学会',free=False,firstSeen='2026-12-01');e=[old]
  merge(e,[dict(facilityId='21',title='ギャラリートーク',start='2027-01-16',end='2027-01-16',kind='講演',free=False,learningType='curator')]);self.assertEqual(len(e),1);self.assertEqual(e[0]['id'],'old');self.assertEqual(e[0]['firstSeen'],'2026-12-01')

class V32Tests(unittest.TestCase):
 def setUp(self):
  import collector
  self.c=collector;self.old=collector.TODAY;collector.TODAY=dt.date(2026,12,1)
 def tearDown(self):self.c.TODAY=self.old
 def soup(self,x):return BeautifulSoup(x,'html.parser')
 def test_nanao_actual_layout(self):
  s=self.soup('<main><h1>2026展覧会スケジュール</h1><p>●展覧会のご案内●</p><p>2026年4月〜2027年3月</p><p>●第1・2展示室［所蔵品展］<br>七美コレクションダイアリー<br>■会期<br>2月21日(土)～5月24日(日)</p><p>●第1・2・3展示室［特別展］<br><a href="/2026blgnip">2026イタリア・ボローニャ<br>国際絵本原画展</a><br>■会期<br>11月7日(土)～12月13日(日)《会期中無休》<br>■観覧料<br>一般1,000円</p><p>●第1・2展示室［所蔵品展］<br>暮らしを彩る<br>■会期<br>12月19日(土)～2027年2月14日(日)</p><p>●第1・2展示室［所蔵品展］<br>新収蔵作品公開<br>■会期<br>2月26日(金)～4月18日(日)</p><p>●市民ギャラリー●</p><p>北國写真展 七尾展<br>会　期：12月25日(金)～27日(日)<br>観覧料：無料</p><p>●池田コレクション展示期間●</p></main>')
  r=self.c.nanao_schedule(s,'https://nanao-art-museum.jp/2026-2027');self.assertEqual(len(r),4);self.assertEqual(r[0]['start'],'2026-11-07');self.assertEqual(r[0]['url'],'https://nanao-art-museum.jp/2026blgnip');self.assertEqual(r[2]['end'],'2027-04-18');self.assertEqual(r[3]['end'],'2026-12-27');self.assertTrue(r[3]['free'])
 def test_related_is_separate_single_day(self):
  s=self.soup('<main><h2>～関連イベント～</h2><p>★おはなし鑑賞デー&ギャラリートーク</p><p>日時：<br>11/19(木)　※石川県民育児の日<br>12/6(日)</p><p>ギャラリートークの所要時間：<br>①10:00～10:30<br>②14:00～14:30</p><p>ギャラリートーク講師：<br>当館学芸員</p><p>会場：<br>展示室内</p><p>★展示解説（中止）</p><p>日時：<br>12/7(月)<br>開催中止</p></main>')
  r=self.c.nanao_related(s,'https://nanao-art-museum.jp/2026blgnip',{'start':'2026-11-07','end':'2026-12-13','title':'ボローニャ国際絵本原画展'});self.assertEqual(len(r),1);self.assertEqual(r[0]['start'],'2026-12-06');self.assertEqual(r[0]['learningType'],'curator');self.assertEqual(r[0]['speaker'],'当館学芸員')
 def test_glass_table_date(self):
  s=self.soup('<h1>石川のガラス、その現在地</h1><table><tr><td>会期</td><td>2026年10月３日(土)～2027年１月11日(月・祝)<br>※休館日：毎月第3火曜日</td></tr></table>');r=self.c.explicit_detail(s,'https://nanao-af.jp/glass/exhibition2026-2/','v3-024');self.assertEqual(len(r),1);self.assertEqual(r[0]['end'],'2027-01-11')
 def test_kaga_heading(self):
  s=self.soup('<h2><a href="/event/a">北國写真連盟加賀支部会員展</a></h2><p>2027年 1月7日(木) ～ 1月17日(日)</p>');self.assertEqual(self.c.heading_ranges(s,'https://kagabi.kagashi-ss.com/event/','v3-020')[0]['end'],'2027-01-17')
 def test_wajima(self):
  s=self.soup('<a href="/events/event/2718">開催中の展覧会 アジアの漆芸展―うるしの国々― 2026年7月25日(土)～2027年1月17日(日) 説明</a>');self.assertEqual(self.c.wajima_index(s,'https://www.art.city.wajima.ishikawa.jp/')[0]['end'],'2027-01-17')
 def test_discovery_excludes_external_archive(self):
  s=self.soup('<a href="/event/1">展覧会</a><a href="https://other.example/event/2">展覧会</a><a href="/event/past">過去の展覧会</a><a href="/event/3.pdf">展覧会PDF</a>');self.assertEqual(self.c.discover_links(s,'https://example.org/'),['https://example.org/event/1'])
 def test_no_news_date(self):
  s=self.soup('<h1>企画展のお知らせ</h1><p>2026年12月12日 更新</p><p>申込締切：2027年1月5日</p>');self.assertEqual(self.c.explicit_detail(s,'https://example.org/event/1','v3-023'),[])
 def test_dinosaur_flyer(self):
  s=self.soup('<dl><dt>1月17日</dt><dd>14:00〜15:00 <a href="/event/20270117.jpg">セミナーPLUS「フクイティタンの前肢と後肢を復元する」</a></dd></dl>');r=self.c.dinosaur_index(s,'https://www.dinosaur.pref.fukui.jp/event/');self.assertEqual(r[0]['start'],'2027-01-17');self.assertEqual(r[0]['timeText'],'14:00〜15:00')
 def test_nishida_course(self):
  s=self.soup('<h2>2026年度 西田幾多郎哲学講座</h2><table><tr><td>⑧</td><td>2027年 1月9日(土) 13時30分～15時30分</td><td>近代日本の美学①</td><td>小田部 胤久</td></tr><tr><td>⑨</td><td>1月10日(日) 10時～12時</td><td>近代日本の美学②</td><td>^</td></tr></table>');r=self.c.nishida_index(s,'https://www.nishidatetsugakukan.org/');self.assertEqual(len(r),2);self.assertEqual(r[1]['start'],'2027-01-10')

if __name__=='__main__':unittest.main()
