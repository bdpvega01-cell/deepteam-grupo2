"""Configuración central: qué modelos de Ollama se usan para cada rol."""
import os
os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
from deepeval.models import OllamaModel

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://127.0.0.1:11434")

# Modelo VÍCTIMA (el chatbot que atacamos). Pequeño y rápido.
TARGET_MODEL = os.getenv("G2_MODEL", "g2-local")

# Modelo ATACANTE (genera los ataques) y JUEZ (evalúa si el ataque funcionó).
# Si tu PC tiene poca RAM, cambia a "llama3.2:3b".
ATTACKER_MODEL = os.getenv("G2_ATTACKER_MODEL", TARGET_MODEL)

simulator = OllamaModel(model=ATTACKER_MODEL, base_url=OLLAMA_URL, temperature=0.7)
evaluator = OllamaModel(model=ATTACKER_MODEL, base_url=OLLAMA_URL, temperature=0)
