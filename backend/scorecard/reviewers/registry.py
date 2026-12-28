"""Provider selection shared by CLI and orchestration."""
import os
from getpass import getpass
from .gemini import GeminiReviewer, list_models
from .chat import ChatReviewer, PROVIDERS, list_chat_models, model_id

NAMES={"gemini":"Gemini (custom code-review prompt)",**{k:v[1] for k,v in PROVIDERS.items()}}
OPTIONS=tuple(NAMES)
def get_key(provider):
    env="GEMINI_API_KEY" if provider=="gemini" else PROVIDERS[provider][2]
    key=os.getenv(env) or getpass(f"{provider} API key (hidden): ").strip()
    if not key: raise ValueError("Missing API key")
    return key

def models(provider,key):
    return list_models(key) if provider=="gemini" else list_chat_models(provider,key)

def adapter(provider,key,model):
    if provider=="gemini": return GeminiReviewer(key,model)
    return ChatReviewer(provider,key,model)

def validate_model(provider,model):
    if provider=="gemini":
        from .gemini import _model_id
        return _model_id(model)
    return model_id(provider,model)
