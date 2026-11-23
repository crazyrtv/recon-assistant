"""Test isolation: every test run uses throw-away folders, no scheduler thread, no log file."""
import os
import tempfile

os.environ.setdefault("RECON_WORKSPACES", tempfile.mkdtemp(prefix="recon-test-"))
os.environ.setdefault("RECON_INBOX", tempfile.mkdtemp(prefix="recon-inbox-"))
os.environ.setdefault("RECON_ARCHIVE", tempfile.mkdtemp(prefix="recon-archive-"))
os.environ["RECON_SCHEDULER"] = "0"
os.environ.setdefault("RECON_TEAM_MODE", "1")   # most tests exercise roles and separation of duties
os.environ["RECON_LOG_FILE"] = ""
os.environ["RECON_AI_SESSION"] = "0"       # tests never call the real Claude session...
os.environ.pop("ANTHROPIC_API_KEY", None)  # ...or the real Claude API
