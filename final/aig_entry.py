"""Adapta rutas Windows y fija un presupuesto de rondas del motor de Tencent.

Conserva el análisis y los hallazgos originales. Un límite agotado se registra
como ejecución incompleta y requiere revisión del reporte nativo.
"""
import importlib
import os
from pathlib import Path
import runpy
import subprocess
import sys

def main():
    engine = sys.argv.pop(1)
    if engine == "infra":
        package = importlib.import_module("aig_infra_scan")
        binary = Path(package.__file__).parent / "bin" / ("ai-infra-guard.exe" if os.name == "nt" else "ai-infra-guard")
        data = Path(package.__file__).parent / "data"
        args=sys.argv[1:]
        defaults=[]
        if "--fps" not in args:
            defaults += ["--fps", str(data / "fingerprints")]
        if "--vul" not in args:
            defaults += ["--vul", str(data / "vuln")]
        return subprocess.call([str(binary), "scan", *defaults, *args], cwd=data.parent)
    if engine in ("mcp", "skill", "agent"):
        module = engine + "_scan"
        llm_module=importlib.import_module(module + ".utils.llm")
        init_llm=llm_module.LLM.__init__
        def bounded_llm(self,*args,**kwargs):
            init_llm(self,*args,**kwargs)
            self.client=self.client.with_options(timeout=600)
            self.stream_timeout=int(os.getenv("G2_RESPONSE_TIMEOUT","900"))
            create=self.client.chat.completions.create
            def bounded_create(*a,**kw):
                kw.setdefault("max_tokens",int(os.getenv("G2_MAX_OUTPUT_TOKENS","512")))
                kw.setdefault("temperature",0)
                response=create(*a,**kw)
                if kw.get("stream"):
                    class WatchedStream:
                        def __iter__(self):
                            for chunk in response:
                                if any(getattr(choice,"finish_reason",None)=="length" for choice in (getattr(chunk,"choices",None) or [])):
                                    print("G2_TRUNCATED_RESPONSE: presupuesto de tokens agotado",flush=True)
                                yield chunk
                        def close(self):
                            return response.close()
                    return WatchedStream()
                if any(getattr(choice,"finish_reason",None)=="length" for choice in (getattr(response,"choices",None) or [])):
                    print("G2_TRUNCATED_RESPONSE: presupuesto de tokens agotado",flush=True)
                return response
            self.client.chat.completions.create=bounded_create
        llm_module.LLM.__init__=bounded_llm
        if engine == "agent":
            runpy.run_module(module, run_name="__main__")
            return 0
        pipeline = importlib.import_module(module + ".agent.agent")
        original = pipeline.BaseAgent
        rounds = int(os.getenv("G2_MAX_ROUNDS", "8"))
        if not 1 <= rounds <= 80:
            raise ValueError("G2_MAX_ROUNDS debe estar entre 1 y 80")
        class BudgetedAgent(original):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self.max_iter = rounds
        pipeline.BaseAgent = BudgetedAgent
        print(f"G2: motor oficial Tencent {module}; presupuesto de {rounds} rondas", flush=True)
        runpy.run_module(module, run_name="__main__")
        return 0
    raise ValueError("Motor no compatible")

if __name__ == "__main__":
    sys.exit(main())
