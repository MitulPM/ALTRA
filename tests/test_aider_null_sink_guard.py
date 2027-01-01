"""Pure regression fixtures for the narrow Linux null sink audit rule."""
import importlib.util
import os
from pathlib import Path
import stat
import types
import unittest
from unittest.mock import patch

SPEC=importlib.util.spec_from_file_location('aider_guard',Path(__file__).with_name('qualify_aider_local.py'))
guard=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(guard)

class NullSinkTests(unittest.TestCase):
    def test_literal_expected_device_and_mode(self):
        st=types.SimpleNamespace(st_mode=stat.S_IFCHR|0o666,st_rdev=os.makedev(1,3))
        with patch.object(guard.os,'lstat',return_value=st) as probe:
            self.assertTrue(guard.allowed_null_sink_open('/dev/null',os.O_RDWR))
            self.assertTrue(guard.allowed_null_sink_open(b'/dev/null',os.O_RDWR|os.O_CLOEXEC))
            self.assertEqual(probe.call_count,2)
            probe.assert_called_with('/dev/null')
            for path in ('/dev/zero','/dev/tty','/dev/../dev/null','/tmp/null',b'/dev/null/',3):
                self.assertFalse(guard.allowed_null_sink_open(path,os.O_RDWR),path)
            for flags in (os.O_RDONLY,os.O_WRONLY,os.O_RDWR|os.O_CREAT,os.O_RDWR|os.O_TRUNC,os.O_RDWR|os.O_APPEND,os.O_RDWR|os.O_EXCL):
                self.assertFalse(guard.allowed_null_sink_open('/dev/null',flags),flags)
            self.assertEqual(probe.call_count,2,'refuse before probing unrelated device paths')
    def test_wrong_identity_or_unavailable_fails_closed(self):
        for st in (types.SimpleNamespace(st_mode=stat.S_IFCHR|0o666,st_rdev=os.makedev(1,5)),
                   types.SimpleNamespace(st_mode=stat.S_IFREG|0o666,st_rdev=os.makedev(1,3)),
                   types.SimpleNamespace(st_mode=stat.S_IFLNK|0o777,st_rdev=os.makedev(1,3))):
            with patch.object(guard.os,'lstat',return_value=st):
                self.assertFalse(guard.allowed_null_sink_open('/dev/null',os.O_RDWR))
        with patch.object(guard.os,'lstat',side_effect=OSError):
            self.assertFalse(guard.allowed_null_sink_open('/dev/null',os.O_RDWR))
