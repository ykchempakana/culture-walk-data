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
if __name__=='__main__':unittest.main()
