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
