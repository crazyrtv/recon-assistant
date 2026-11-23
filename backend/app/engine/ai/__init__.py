"""AI assist (see core.py for where and why it is used; providers.py for the pluggable back-ends)."""
from .core import ADVICE_SCHEMA, NICKNAMES, RULE_SCHEMA, SYSTEM_PROMPT, advise, propose_rule  # noqa: F401
from .providers import PROVIDERS, AIError, Provider  # noqa: F401
