import unittest
from saw_all_god.pr_queue import classify_queue, read_queue, REPOSITORY

SHA='a'*40
BASE='b'*40
def pr(n=1, *, draft=False, base='main', author='ittepong92-prog', repo=REPOSITORY):
    return {'number':n,'title':'Example','state':'open','draft':draft,
        'user':{'login':author},'base':{'ref':base,'sha':BASE,'repo':{'full_name':REPOSITORY}},
        'head':{'ref':'dev/test','sha':SHA,'repo':{'full_name':repo}}}

class QueueTest(unittest.TestCase):
    def test_own_pr_never_reported_approved(self):
        r=classify_queue([pr()],actor='ittepong92-prog')
        self.assertEqual(r['items'][0]['status'],'review_required')
        self.assertTrue(r['items'][0]['same_author'])
        self.assertIn('self_review_unavailable',r['items'][0]['blockers'])
        self.assertFalse(r['items'][0]['merge_authorized'])
    def test_draft_fork_stacked_keep_separate(self):
        r=classify_queue([pr(3,draft=True),pr(2,repo='other/fork'),pr(4,base='dev/base'),pr(1,author='someone')],actor='ittepong92-prog')
        m={x['number']:x for x in r['items']}
        self.assertEqual(m[3]['status'],'draft')
        self.assertEqual(m[2]['status'],'external_head')
        self.assertEqual(m[4]['status'],'non_default_target')
        self.assertEqual(m[1]['status'],'review_required')
    def test_invalid_or_incomplete_api_fails_closed(self):
        for x in ([{'number':1}], [pr(),pr()], [dict(pr(),state='closed')]):
            with self.subTest(x=x),self.assertRaises(ValueError):classify_queue(x,actor='ittepong92-prog')
    def test_read_queue_only_fixed_get(self):
        class Fake:
            def __init__(self):self.calls=[]
            def request(self, method, path):
                self.calls.append((method,path))
                if path=='/user':return {'login':'ittepong92-prog'}
                return [pr()]
        f=Fake(); result=read_queue(f)
        self.assertEqual(f.calls,[('GET','/user'),('GET','/repos/'+REPOSITORY+'/pulls?state=open&per_page=100')])
        self.assertEqual(result['count'],1)
    def test_full_page_unknown_completion(self):
        r=classify_queue([pr(i) for i in range(1,101)],actor='ittepong92-prog')
        self.assertFalse(r['complete'])
    def test_untrusted_title_encoded_not_newlines(self):
        p=pr();p['title']='x\n\x1b[31m'
        r=classify_queue([p],actor='ittepong92-prog')
        self.assertNotIn('\n',r['items'][0]['title'])
        self.assertNotIn('\x1b',r['items'][0]['title'])
