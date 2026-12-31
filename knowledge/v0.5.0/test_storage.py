import copy,tempfile,unittest
from pathlib import Path
import storage as s
class PortableTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
  self.d=Path(self.temp.name);self.a=self.d/"a.sqlite";self.b=self.d/"b.md";self.c=self.d/"c.sqlite"
  self.old=s.init("test-scope","Project","init-1");s.write(self.a,"sqlite",self.old)
  self.new=copy.deepcopy(self.old);self.new["passport"].update(knowledgeVersion=2,predecessor=1)
  self.new["L2"].append(dict(id="record-1",content="שלום — задача\n```json",applicability="current",archived=False,useRestricted=True,author="test",provenance={"source":"synthetic"}))
  self.new["L3"].append(dict(eventId="event-2",operationId="op-2",version=2,action="create"))
 def test_roundtrip(self):
  self.assertEqual(s.candidate(self.a,self.b,"md",s.file_sha(self.a),self.new,"op-2"),"PREPARED")
  self.assertEqual(s.read(self.b),self.new)
  s.write(self.c,"sqlite",s.read(self.b));self.assertEqual(s.digest(s.read(self.c)),s.digest(self.new))
  self.assertEqual(s.read(self.a),self.old)
 def test_sqlite_candidate(self):
  self.assertEqual(s.candidate(self.a,self.c,"sqlite",s.file_sha(self.a),self.new,"op-2"),"PREPARED")
  self.assertEqual(s.read(self.c),self.new)
  self.assertEqual(s.read(self.a),self.old)
 def test_markdown_candidate(self):
  s.write(self.b,"md",self.old);p=self.d/"next.md"
  self.assertEqual(s.candidate(self.b,p,"md",s.file_sha(self.b),self.new,"op-2"),"PREPARED")
  self.assertEqual(s.read(p),self.new)
 def test_restriction_preserved(self):
  s.write(self.b,"md",self.new);n=copy.deepcopy(self.new)
  n["passport"].update(knowledgeVersion=3,predecessor=2)
  n["L2"][0]["useRestricted"]=False
  n["L3"].append(dict(eventId="event-3",operationId="op-3",version=3,action="change"))
  with self.assertRaises(ValueError):s.candidate(self.b,self.c,"sqlite",s.file_sha(self.b),n,"op-3")
 def test_stale(self):
  with self.assertRaises(ValueError):s.candidate(self.a,self.b,"md","0"*64,self.new,"op-2")
  self.assertFalse(self.b.exists())
 def test_no_overwrite(self):
  with self.assertRaises(FileExistsError):s.write(self.a,"sqlite",self.new)
  self.assertEqual(s.read(self.a),self.old)
 def test_history_immutable(self):
  self.new["L3"][0]["action"]="changed"
  with self.assertRaises(ValueError):s.candidate(self.a,self.b,"md",s.file_sha(self.a),self.new,"op-2")
 def test_duplicate(self):
  self.new["L2"].append(self.new["L2"][0])
  with self.assertRaises(ValueError):s.validate(self.new)
 def test_no_change(self):
  self.new["L2"]=[]
  with self.assertRaises(ValueError):s.candidate(self.a,self.b,"md",s.file_sha(self.a),self.new,"op-2")
 def test_four_profiles(self):
  for i,kind in enumerate(s.KINDS):
   p=self.d/("profile-"+str(i)+".md");b=s.init("scope-"+str(i),kind,"init-"+str(i));s.write(p,"md",b);self.assertEqual(s.read(p),b)
 def test_retry(self):
  s.write(self.b,"md",self.new)
  self.assertEqual(s.candidate(self.b,self.c,"sqlite",s.file_sha(self.b),self.new,"op-2"),"ALREADY_APPLIED")
  self.assertFalse(self.c.exists())
 def test_wrong_scope(self):
  self.new["passport"]["scopeKey"]="wrong"
  with self.assertRaises(ValueError):s.candidate(self.a,self.b,"md",s.file_sha(self.a),self.new,"op-2")
if __name__=="__main__":unittest.main()
