"""The observation retry must not promote a genuine cancellation failure."""
import copy,unittest
from verify_cancel import clean_loading_window_miss
class CancelObservation(unittest.TestCase):
    def test_only_exact_clean_phase_miss_can_retry(self):
        row={"stage_requested":"loading","signal":"SIGTERM","sent":True,"exit":143,"tokens":[],
             "stdout_hex":"","status":"unqualified","stderr":
             "ALTRA status=running phase=loading committed_count=0\n"
             "ALTRA status=running phase=prefill committed_count=0\n"
             "ALTRA status=cancelled reason=sigterm phase=prefill committed_count=0 resume=not_supported\n"
             "ALTRA status=released phase=cleanup committed_count=0\n"}
        self.assertTrue(clean_loading_window_miss(row))
        for key,value in (("exit",1),("signal","SIGINT"),("sent",False),("tokens",[263]),
                          ("stdout_hex","61"),("stage_requested","prefill"),("status","cooperative_cancel")):
            altered=copy.copy(row);altered[key]=value
            self.assertFalse(clean_loading_window_miss(altered),key)
        for a,b in (("released","release_failed"),("reason=sigterm","reason=deadline"),
                    ("phase=prefill committed_count=0 resume","phase=decode committed_count=0 resume"),
                    ("status=running phase=loading","status=running phase=configuration")):
            altered=copy.copy(row);altered["stderr"]=row["stderr"].replace(a,b)
            self.assertFalse(clean_loading_window_miss(altered),a)
if __name__=="__main__":unittest.main()
