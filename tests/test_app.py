import os
import unittest
from unittest.mock import patch
import chromadb
from streamlit.testing.v1 import AppTest
import workflow as w
import posting


class Pipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client=chromadb.EphemeralClient()
        cls.analyze,cls.write=w.build(cls.client,w.Preview())

    def test_jsonld(self):
        html='<nav>Wrong</nav><script type="application/ld+json">{"@graph":[{"@type":"JobPosting","description":"<p>Build pipelines</p>","title":"Analyst","hiringOrganization":{"name":"Aster"}}]}</script>'
        self.assertEqual(posting.parse_page(html),'Aster\nAnalyst\nBuild pipelines')

    def test_public_url(self):
        for url in ('file:///secret','http://example.org','https://127.0.0.1/','https://[::1]/'):
            with self.assertRaises(ValueError):
                posting.public_target(url)

    def test_url_to_retrieval(self):
        job=w.EXAMPLES['Healthcare']
        with patch('posting.public_target',return_value=(posting.urlsplit('https://example.org/job'),'8.8.8.8')), \
             patch('posting.robots_allows',return_value=True), \
             patch('posting.http.client.HTTPSConnection') as conn, \
             patch('posting.socket.create_connection'), patch('posting.ssl.create_default_context'):
            page=conn.return_value.getresponse.return_value
            page.status=200
            page.getheader.return_value='text/html'
            page.headers.get_content_charset.return_value='utf-8'
            page.read.return_value=('<nav>Ignore me</nav><main>'+job.replace('\n','<br>')+'</main>').encode()
            text=posting.fetch('https://example.org/job')
        self.assertEqual(text,job)
        out=self.analyze.invoke(dict(posting=text,domain='All'))
        self.assertEqual(out['matches'][0]['id'],'HC1')

    def test_robots(self):
        url='https://example.org/jobs/1'
        target=(posting.urlsplit(url),'8.8.8.8')
        cases=[((200,'text/plain','utf-8',b'User-agent: *\nDisallow: /jobs/'),False),
               ((200,'text/plain','utf-8',b'User-agent: *\nDisallow: /admin/'),True),
               ((200,'text/plain','utf-8',b'User-agent: ContextMail\nDisallow: /'),False),
               ((404,'text/html','utf-8',b''),True),
               ((500,'text/html','utf-8',b''),False)]
        for reply,expected in cases:
            with patch('posting.public_target',return_value=target),patch('posting._get',return_value=reply):
                self.assertEqual(posting.robots_allows(url),expected,reply)
        with patch('posting.public_target',return_value=target),patch('posting._get',side_effect=OSError):
            self.assertFalse(posting.robots_allows(url))

    def test_fetch_blocked_by_robots(self):
        with patch('posting.robots_allows',return_value=False),patch('posting._get') as get:
            with self.assertRaises(ValueError):
                posting.fetch('https://example.org/jobs/1')
            get.assert_not_called()

    def test_model_contract(self):
        import json
        with patch('workflow.ollama') as call:
            model=w.Models()
            call.return_value={'embeddings':[[0.1,0.2]]}
            self.assertEqual(model.embed(['OCR'],True),[[0.1,0.2]])
            call.assert_called_once_with('embed',model='nomic-embed-text',input=['search_query: OCR'])
            draft={'subject':'Test','body':'Hello'}
            call.return_value={'message':{'content':json.dumps(draft)}}
            self.assertEqual(model.generate('Write',{},list(draft)),draft)
            self.assertEqual(call.call_args.kwargs['model'],'llama3.1:8b')

    def test_redirect(self):
        from unittest.mock import MagicMock
        connection=MagicMock()
        response=connection.return_value.getresponse.return_value
        response.status=302
        response.getheader.return_value='https://127.0.0.1/private'
        with patch('posting.socket.getaddrinfo',side_effect=[[(0,0,0,'',('8.8.8.8',443))],[(0,0,0,'',('127.0.0.1',443))]]),patch('posting.http.client.HTTPSConnection',connection),patch('posting.socket.create_connection'),patch('posting.ssl.create_default_context'),patch('posting.robots_allows',return_value=True):
            with self.assertRaises(ValueError):
                posting.fetch('https://example.org/job')
            self.assertEqual(connection.call_count,1)

    def test_three_domains(self):
        for domain,expected in [('Healthcare','HC1'),('Retail','RT1'),('Manufacturing','MF1')]:
            r=self.analyze.invoke({'posting':w.EXAMPLES[domain],'domain':domain})
            self.assertEqual(r['matches'][0]['id'],expected)
            self.assertTrue(all(x['domain']==domain for x in r['matches']))

    def test_isolation(self):
        for domain in ('Retail','Healthcare'):
            r=self.analyze.invoke({'posting':(w.EXAMPLES[domain]+' ')*12,'domain':'All'})
        self.assertGreater(r['count'],1)
        self.assertNotIn('Juniper',' '.join(r['passages']))

    def test_prompt_selection(self):
        opts=dict(sender='Alex',recipient='Kim',cta='Can we talk?',words=100,tone='Warm',language='German')
        brief=dict(company='Oak',role='Analyst',needs='Analysis')
        with patch('workflow.ollama',return_value={'message':{'content':'{"subject":"Test","body":"Hallo Kim"}'}}) as model:
            _,write=w.build(self.client,w.Models())
            write.invoke(dict(options=opts,brief=brief,choices=['HC1'],matches=w.PORTFOLIO))
            payload=model.call_args.kwargs
            self.assertEqual(payload['model'],'llama3.1:8b')
            prompt=payload['messages'][1]['content']
            self.assertIn('HC1',prompt)
            self.assertIn('German',prompt)
            self.assertNotIn('HC2',prompt)

    def test_discovery(self):
        result=self.write.invoke(dict(options=dict(sender='S',recipient='T',cta='Hello?',words=100),
            brief=dict(company='Oak',role='Analyst',needs='Forecasting'),choices=[],matches=w.PORTFOLIO))
        self.assertIn('No portfolio',result['warnings'][0])
        self.assertNotIn('Demand planning',result['email']['body'])

    def test_ui(self):
        a=AppTest.from_file(str(w.ROOT/'app.py'),default_timeout=30).run()
        a.radio[1].set_value('Sample').run()
        a.button[0].click().run()
        a.button[1].click().run()
        a.checkbox[0].check().run()
        a.button[-1].click().run()
        self.assertFalse(a.exception)
        self.assertIn('Referral intake',a.text_area[-1].value)
        a.text_area[0].set_value('different job').run()
        self.assertEqual(len(a.checkbox),0)

    @unittest.skipUnless(os.getenv('LIVE_OLLAMA'),'requires local models')
    def test_live_models(self):
        analyze,write=w.build(self.client,w.Models())
        for domain,text in w.EXAMPLES.items():
            r=analyze.invoke(dict(posting=text,domain=domain))
            out=write.invoke(dict(brief=r['brief'],matches=r['matches'],choices=[r['matches'][0]['id']],
                options=dict(sender='Sam',recipient='Lee',language='English',tone='Warm',words=100,cta='Can we talk?')))
            self.assertTrue(out['email']['body'])
