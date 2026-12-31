import importlib.util,json,pathlib,unittest
path=pathlib.Path(__file__).with_name('verify_opencode_hosted.py')
spec=importlib.util.spec_from_file_location('isolated_opencode',path)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class Structure(unittest.TestCase):
    def test_text_and_array_only_structure(self):
        rows,flat=m.message_diagnostics({'messages':[{'role':'system','content':'PRIVATE世界'},{'role':'user','content':[{'type':'text','text':'PRIVATE'},{'type':'text','text':'世界'}]}]})
        self.assertTrue(rows['pure_text_token_count_eligible'])
        self.assertEqual(rows['messages'][0]['utf8_bytes'],13)
        self.assertEqual(rows['messages'][1]['parts'][1]['text_utf8_bytes'],6)
        self.assertEqual(flat[3],'PRIVATE世界')
        self.assertNotIn('PRIVATE',json.dumps(rows))
    def test_untrusted_values_never_exposed(self):
        rows,flat=m.message_diagnostics({'messages':[{'role':'PRIVATE','content':[{'type':'PRIVATE','text':'PRIVATE','PRIVATE':3}],'PRIVATE':'secret'}]})
        self.assertFalse(rows['pure_text_token_count_eligible'])
        self.assertIsNone(flat)
        self.assertNotIn('PRIVATE',json.dumps(rows))
        self.assertEqual(rows['messages'][0]['unknown_message_fields_count'],1)
        self.assertEqual(rows['messages'][0]['parts'][0]['unknown_part_fields_count'],1)
    def test_oversized_diagnostics_bounded(self):
        rows,flat=m.message_diagnostics({'messages':[{'role':'user','content':'private'}]*65})
        self.assertTrue(rows['message_list_truncated'])
        self.assertEqual(len(rows['messages']),64)
        self.assertIsNone(flat)
if __name__=='__main__':unittest.main()
