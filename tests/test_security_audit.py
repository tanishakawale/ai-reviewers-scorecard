import unittest
from pathlib import Path
import subprocess
import tempfile
from backend.scorecard.security_audit import forbidden_path,secret_types,private_fields,preflight
from backend.scorecard.benchmarking.pilot import isolated_environment
class SecurityAuditTests(unittest.TestCase):
    def test_paths(self):
        for path in (".private/x.json","foo/.env.ticket","frontend/node_modules/a","x/.venv/a"):
            self.assertTrue(forbidden_path(path))
        self.assertFalse(forbidden_path(".env.example"))
        self.assertFalse(forbidden_path("reports/leaderboard.json"))
    def test_secret_redaction(self):
        secret=b"test-only-credential-"*3
        self.assertEqual(secret_types(secret,[secret]),["known local secret"])
        token=b"gsk_"+b"a"*40
        self.assertEqual(secret_types(token),["Groq API key"])
        self.assertNotIn(token.decode(),str(secret_types(token)))
    def test_private_fields(self):
        self.assertEqual(private_fields({"models":[{"metric":1,"raw_response":"hidden"}]}),{"raw_response"})
        self.assertFalse(private_fields({"models":[{"precision":1}]}))
    def test_isolated_environment(self):
        env=isolated_environment({"PATH":"path","SystemRoot":"windows","GROQ_API_KEY":"secret",
                                  "PYTHONPATH":"bad","OPENROUTER_API_KEY":"secret","HTTPS_PROXY":"proxy"},"local","db")
        self.assertEqual(env["PATH"],"path")
        self.assertEqual(env["SystemRoot"],"windows")
        self.assertEqual(env["TICKET_DB_PASSWORD"],"local")
        for k in ("GROQ_API_KEY","PYTHONPATH","OPENROUTER_API_KEY","HTTPS_PROXY"):
            self.assertNotIn(k,env)

    def test_git_index_and_history_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def git(*args):
                subprocess.run(["git",*args],cwd=root,check=True,capture_output=True)
            git("init")
            git("config","user.email","test@example.invalid")
            git("config","user.name","Test")
            (root/".gitignore").write_text(".private/\n.env*\n.venv/\nnode_modules/\n")
            (root/"README.md").write_text("Synthetic test repository")
            git("add",".gitignore","README.md")
            git("commit","-m","test")
            self.assertEqual(preflight(root),[])
            token="gsk_"+"a"*40
            (root/"secret.txt").write_text(token)
            git("add","secret.txt")
            (root/"secret.txt").unlink()
            errors=preflight(root)
            self.assertTrue(any("index: secret.txt: Groq API key" in err for err in errors))
            self.assertNotIn(token,str(errors))
            git("commit","-m","test fixture containing fake key")
            git("rm","--cached","secret.txt")
            git("commit","-m","remove fixture")
            self.assertIn("Git history: Groq API key",preflight(root))
