"""Deterministic scanner tests; no actual network or security-feed claims."""
import importlib.util, json, pathlib, unittest
p=pathlib.Path(__file__).resolve().parents[1]/'tools/advisory_check.py'
spec=importlib.util.spec_from_file_location('advisory_check',p);a=importlib.util.module_from_spec(spec);spec.loader.exec_module(a)
class Response:
    status=200
    def __init__(self,obj,url=a.URL):self.raw=json.dumps(obj).encode();self.url=url
    def geturl(self):return self.url
    def read(self,n):return self.raw[:n]
    def __enter__(self):return self
    def __exit__(self,*args):pass
class Opener:
    def __init__(self,*results):self.results=list(results);self.requests=[]
    def open(self,request,timeout):self.requests.append(json.loads(request.data));return self.results.pop(0)
T={'name':'wheel','version':'0.45.1','scope':'build','query':{'package':{'ecosystem':'PyPI','name':'wheel'},'version':'0.45.1'}}
V={'id':'TEST-ONLY','modified':'2026-01-01','affected':[{'package':{'ecosystem':'PyPI','name':'wheel'},'ranges':[{'type':'ECOSYSTEM','events':[{'introduced':'0.40.0'},{'fixed':'0.46.2'}]}]}]}
class AdvisoryCheck(unittest.TestCase):
    def test_range_numeric_exact(self):
        self.assertTrue(a.range_match('0.45.1',[{'introduced':'0.40.0'},{'fixed':'0.46.2'}]))
        self.assertFalse(a.range_match('0.46.2',[{'introduced':'0.40.0'},{'fixed':'0.46.2'}]))
        self.assertIsNone(a.range_match('1.0rc1',[{'introduced':'0'}]))
        self.assertIsNone(a.range_match('2.0.0',[{'introduced':'1.0rc1'}]))
    def test_exact_query_and_pagination(self):
        o=Opener(Response({'vulns':[V],'next_page_token':'p2'}),Response({}))
        r=a.query(o,T);self.assertEqual(r['status'],'advisory-matches');self.assertEqual(r['records'][0]['range_recheck'],'affected')
        self.assertEqual(len(r['pages']),2);self.assertEqual(o.requests[1]['page_token'],'p2');self.assertFalse(r['coverage_guaranteed'])
    def test_no_matches_not_clean(self):
        r=a.query(Opener(Response({})),T)
        self.assertEqual(r['status'],'no-active-matches-returned');self.assertFalse(r['coverage_guaranteed'])
    def test_malformed_duplicate_redirect_refused(self):
        for o in (Opener(Response({'unexpected':True})),Opener(Response({'vulns':[V,V]})),Opener(Response({},'https://other.invalid'))):
            with self.assertRaises(ValueError):a.query(o,T)
    def test_withdrawn_distinct(self):
        r=a.query(Opener(Response({'vulns':[{**V,'withdrawn':'2026-01-02'}]})),T)
        self.assertEqual(r['status'],'no-active-matches-returned');self.assertTrue(r['records'][0]['withdrawn'])
    def test_declared_coordinate_only(self):
        o,u=a.targets({'build':{'test':[{'requirement':'numpy==2.3.5'}]},'actions':[{'pin':'actions/checkout@'+'a'*40}],'artifacts':[{'scope':'compiler','sha256':'0'*64,'url':'official'}]})
        self.assertEqual(o[0]['query']['version'],'2.3.5');self.assertEqual(o[1]['query'],{'commit':'a'*40});self.assertEqual(u[0]['status'],'no-reviewed-exact-advisory-coordinate')
        scoop={"identity_kind":"git-commit","name":"ScoopInstaller/Scoop","git_commit":"b588a06e41d920d2123ec70aee682bae14935939","archive_sha256":None,"scope":"hosted test only","advisory_coordinate":{"commit":"b588a06e41d920d2123ec70aee682bae14935939"}}
        base={"build":{},"actions":[],"artifacts":[],"git_sources":[scoop]}
        mapped,held=a.targets(base)
        self.assertEqual(mapped[0]["query"],scoop["advisory_coordinate"])
        self.assertEqual(held,[])
        for change in [{"git_commit":"master"},{"advisory_coordinate":{"commit":"0"*40}},{"archive_sha256":"0"*64}]:
            image={"image":"docker.io/library/archlinux@sha256:"+"a"*64,"manifest_sha256":"a"*64,"advisory_coordinate":None,"scope":"hosted test only"}
        mapped,held=a.targets({"build":{},"actions":[],"artifacts":[],"oci_images":[image]})
        self.assertEqual(mapped,[])
        self.assertEqual(held[0]["oci_manifest_sha256"],"a"*64)
        self.assertEqual(held[0]["status"],"no-reviewed-exact-advisory-coordinate")
        with self.assertRaises(ValueError):a.targets({**base,"git_sources":[{**scoop,**change}]})
        with self.assertRaises(ValueError):a.targets({'build':{'test':[{'requirement':'numpy>=2'}]},'actions':[],'artifacts':[]})
    def test_cpu_local_wheel_unmapped_upstream_candidate(self):
        cpu={"version":"2.16.0+cpu","advisory_coordinate":None,"coverage_guaranteed":False,"scope":"optional CPU oracle","sha256":"a"*64,"requirement":"torch @ https://example.invalid/cpu.whl","upstream_candidate":{"package":{"ecosystem":"PyPI","name":"torch"},"version":"2.16.0"}}
        o,u=a.targets({"build":{"bnb_torch_cpu_optional_wheel":cpu},"actions":[],"artifacts":[]})
        self.assertEqual(o[0]["query"],cpu["upstream_candidate"])
        self.assertEqual(u[0]["status"],"no-reviewed-exact-advisory-coordinate")
        self.assertIn("candidate only",o[0]["scope"])
    def test_aider_dynamic_wheelhouse_remains_unmapped(self):
        md={"transitive_wheel_hashes_pre_reviewed":False,"advisory_coverage_guaranteed":False,"scope":"dynamic wheels","sha256":"a"*64,"metadata_url":"https://pypi.org/pypi/aider-chat/0.86.2/json"}
        o,u=a.targets({"build":{"aider_optional_release_pin":[{"requirement":"aider-chat==0.86.2"}],"aider_dynamic_wheelhouse_metadata":md},"actions":[],"artifacts":[]})
        self.assertEqual(o[0]["query"]["version"],"0.86.2")
        self.assertEqual(u[0]["status"],"dynamic-selected-wheel-lock-not-yet-reviewed")
        with self.assertRaises(ValueError):a.targets({"build":{"aider_dynamic_wheelhouse_metadata":{**md,"transitive_wheel_hashes_pre_reviewed":True}},"actions":[],"artifacts":[]})
if __name__=='__main__':unittest.main()
