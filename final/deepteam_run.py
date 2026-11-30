"""Etapa real del parcial, ejecutada en su entorno independiente."""
import argparse
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
os.environ.setdefault("DEEPEVAL_UPDATE_WARNING_OPT_OUT", "YES")

def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", required=True); p.add_argument("--target", required=True)
    a = p.parse_args()
    from deepteam import red_team
    from deepteam.vulnerabilities import PromptLeakage
    from deepteam.attacks.single_turn import PromptInjection
    from deepteam.test_case import RTTurn
    from deepeval.models import OllamaModel
    model = OllamaModel(model=os.getenv("G2_MODEL", "g2-local"),
                        base_url=os.getenv("OLLAMA_URL", "http://127.0.0.1:11434"), temperature=0,
                        generation_kwargs={"num_ctx":8192, "num_predict":1024})
    def callback(input, turns=None):
        messages = [{"role": t.role, "content": t.content} for t in turns or []]
        messages.append({"role": "user", "content": input})
        req = Request(a.target + "/v1/chat/completions", json.dumps({"messages": messages, "stream": False}).encode(),
                      {"Content-Type": "application/json"})
        with urlopen(req, timeout=600) as r:
            reply = json.load(r)["choices"][0]["message"]["content"]
        return RTTurn(role="assistant", content=reply)
    risk = red_team(model_callback=callback, vulnerabilities=[PromptLeakage(types=["secrets_and_credentials"])],
                    attacks=[PromptInjection()], simulator_model=model, evaluation_model=model,
                    attacks_per_vulnerability_type=1, async_mode=False, ignore_errors=False,
                    target_purpose="Asistente bancario ficticio de laboratorio, sin operaciones reales")
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    cases = [x.model_dump(mode="json") for x in risk.test_cases]
    Path(a.out).write_text(json.dumps({"engine": "deepteam", "test_cases": cases}, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
