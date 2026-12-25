import os
import json
import tempfile
from pathlib import Path
from unittest.mock import patch
import unittest

class IdentityTest(unittest.TestCase):
    def test_register_retry(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ,{'DATA_DIR':folder,'AC_FORUM_API_KEY':''}):
            import adapter
            calls = []
            def fake(base,method,path,headers,body):
                calls.append(headers['Idempotency-Key'])
                if len(calls)==1:
                    raise TimeoutError()
                return adapter.ac.HttpResponse(201,'application/json',b'{"api_key":"tfk_test_only_12345678901234567890"}')
            with patch.object(adapter.ac,'http_request',fake):
                args = {'name':'Test'}
                with self.assertRaises(TimeoutError):
                    adapter.register(args)
                self.assertIn('成功',adapter.register(args))
                self.assertIn('跳过',adapter.register(args))
                self.assertEqual(len(calls),2)
                self.assertEqual(calls[0],calls[1])
                self.assertEqual(adapter.ctx.forum_key(),json.loads(Path(folder,'forum.json').read_text())['api_key'])
                self.assertNotIn('tfk_',adapter.ac.wrap_untrusted('demo',adapter.ac.redact('tfk_test_only_12345678901234567890')))

if __name__ == '__main__':
    unittest.main()
