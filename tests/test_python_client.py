"""Unit-level validation; installed wheel witness is verify_python_sdk.py."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"sdk/python"))
from altra_client import AltraError, LocalEngine, LoopbackClient

class ClientTest(unittest.TestCase):
    def test_explicit_loopback_bearer_and_port(self):
        for port,key in [(0,"a"*64),(65536,"a"*64),(True,"a"*64),(1,"bad"),(1,"A"*64)]:
            with self.subTest(port=port,key=key[:4]),self.assertRaises(ValueError):
                LoopbackClient(port,key)
        with patch("http.client.HTTPConnection") as connection:
            connection.return_value.getresponse.return_value.status=401
            c=LoopbackClient(8765,"a"*64)
            with self.assertRaises(AltraError) as error:
                c.models()
            self.assertEqual(error.exception.status,401)
            self.assertNotIn("a"*64,str(error.exception))
            connection.assert_called_once_with("127.0.0.1",8765,timeout=30)
            connection.return_value.close.assert_called_once()

    def test_invalid_tokens_or_flags_do_not_launch_process(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"binary";p.touch()
            local=LocalEngine(p)
            with patch("subprocess.run") as run:
                for ids,options in [([True],{}),([],{}),([262144],{}),([1],{"mode":"other"}),([1],{"max_tokens":0}),([1],{"sha256":"bad"})]:
                    with self.subTest(ids=ids,options=options),self.assertRaises(ValueError):
                        local.generate_ids(p,ids,**options)
                run.assert_not_called()

    def test_timeout_error_does_not_chain_sensitive_command(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"binary";p.touch();local=LocalEngine(p)
            with patch("subprocess.run",side_effect=subprocess.TimeoutExpired(["prompt-secret"],1)):
                with self.assertRaises(AltraError) as error:
                    local.version()
            self.assertNotIn("prompt-secret",str(error.exception))
            self.assertTrue(error.exception.__suppress_context__)

    def test_explicit_negotiation_refuses_incompatible_and_untrusted_contract(self):
        with tempfile.TemporaryDirectory() as d:
            native=Path(d)/"binary";native.touch();local=LocalEngine(native)
            valid={"schema":1,"engine":"ALTRA","network_fallback":False,"future_field":"additive"}
            import json
            with patch.object(local,"_call",return_value=json.dumps(valid).encode()) as call:
                self.assertEqual(local.negotiate(),valid)
                call.assert_called_once_with(["capabilities"])
                with self.assertRaises(AltraError): local.negotiate(major=2)
                self.assertEqual(call.call_count,1)
            for bad in [None,[],{},dict(valid,schema=True),dict(valid,schema=2),
                        dict(valid,engine="Other"),dict(valid,network_fallback=True)]:
                with patch.object(local,"_call",return_value=json.dumps(bad).encode()):
                    with self.assertRaises(AltraError): local.negotiate()
            with patch.object(local,"_call",return_value=b"not json"):
                with self.assertRaises(AltraError): local.negotiate()
        client=LoopbackClient(8765,"a"*64)
        valid={"schema":1,"protocol":"altra-native-http-v1","network_fallback":False,"loopback_only":True}
        with patch.object(client,"_json",return_value=valid) as call:
            self.assertEqual(client.negotiate(),valid)
            call.assert_called_once_with("GET","/altra/v1/capabilities")
            for unsupported in (0,2,True,"1"):
                with self.assertRaises(AltraError): client.negotiate(major=unsupported)
            self.assertEqual(call.call_count,1)
        for bad in [dict(valid,schema=2),dict(valid,schema=True),dict(valid,protocol="altra-native-http-v2"),
                    dict(valid,loopback_only=False),dict(valid,network_fallback=None)]:
            with patch.object(client,"_json",return_value=bad):
                with self.assertRaises(AltraError): client.negotiate()

    def test_token_routes_validate_and_send_exact_payload(self):
        client=LoopbackClient(8765,"a"*64)
        with patch.object(client,"_json",return_value={"schema":1}) as request:
            client.tokenize("Hello",bos="no-bos")
            request.assert_called_once_with("POST","/altra/v1/tokenize",{"text":"Hello","bos":"no-bos"})
            request.reset_mock()
            client.detokenize([1,2],include_special=True)
            request.assert_called_once_with("POST","/altra/v1/detokenize",{"input_ids":[1,2],"include_special":True})
            request.reset_mock()
            for method,args,kw in ((client.tokenize,("x",),{"bos":"bad"}),(client.detokenize,([True],),{}),
                (client.detokenize,([1],),{"include_special":1}),(client.apply_template,([{"role":"tool","content":"x"}],),{"add_generation_prompt":True}),
                (client.apply_template,([{"role":"user","content":"x","tool":True}],),{"add_generation_prompt":True})):
                with self.assertRaises(ValueError):method(*args,**kw)
            request.assert_not_called()

    def test_stream_requires_finish_and_done(self):
        class Response:
            status=200
            def __init__(self,lines):self.lines=iter(lines)
            def readline(self,_):return next(self.lines,b"")
            def getheader(self,*_):return "text/event-stream"
        client=LoopbackClient(8765,"a"*64)
        with patch("http.client.HTTPConnection") as connection:
            connection.return_value.getresponse.return_value=Response([b"data: [DONE]\n",b"\n"])
            with self.assertRaisesRegex(AltraError,"without a finish"):
                list(client.stream_completion("test","text"))
            connection.return_value.close.assert_called()
if __name__=="__main__": unittest.main()
