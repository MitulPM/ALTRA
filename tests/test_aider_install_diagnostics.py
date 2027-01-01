import unittest
from verify_aider_docker import classify_install_failure
class Diagnostics(unittest.TestCase):
 def test_categories_and_public_names_only(self):
  result=classify_install_failure(b'',b'No matching distribution found for public-pkg>=1.0; No matching distribution found for secret-name\nPermission denied /private/foo', ['public_pkg'])
  self.assertEqual(result['categories'],['missing-distribution','permission-or-readonly'])
  self.assertEqual(result['known_missing_selected_packages'],['public-pkg'])
  self.assertFalse(result['raw_error_disclosed'])
  self.assertNotIn('secret-name',str(result));self.assertNotIn('/private/foo',str(result))
 def test_storage_and_conflict(self):
  self.assertEqual(classify_install_failure(b'ResolutionImpossible',b'No space left on device',[])['categories'],['dependency-conflict','storage-capacity'])
 def test_unknown_hash(self):
  self.assertEqual(classify_install_failure(b'',b'raw secret',[])['categories'],['unclassified'])
if __name__=='__main__':unittest.main()
