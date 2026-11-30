"""Ejecuta el preprocesamiento real de Tencent y controles de archivos del G2.

No sustituye la auditoría LLM. Permite revisar las muestras sin inferencia y
conservar indicadores candidatos aun cuando el modelo no complete la auditoría.
"""
import argparse
from pathlib import Path
import time
from final.fixtures import generate
from final.reporting import asi_candidates, save_json, write_reports

def main():
    parser=argparse.ArgumentParser();parser.add_argument("--profile",choices=["vulnerable","secure"],default="vulnerable")
    args=parser.parse_args()
    from mcp_scan.utils.pre_scan import pre_scan as mcp_prescan
    from skill_scan.utils.pre_scan import pre_scan as skill_prescan
    root=Path(__file__).resolve().parents[1]
    out=root/"reportes"/("triage-"+time.strftime("%Y%m%d-%H%M%S")+"-"+args.profile)
    out.mkdir(parents=True,exist_ok=True)
    samples=generate(out/"samples")
    findings=[]; raw={}
    for name,scan in [("mcp",mcp_prescan),("skill_pyc",skill_prescan),("skill_charset",skill_prescan)]:
        path=samples/args.profile/name
        result=scan(str(path))
        raw[name]=result
        if result:
            message=str(result)
            findings.append({"engine":"Tencent pre_scan "+name,"rule":"candidate-indicator","severity":"warning",
                "message":message,"asi":asi_candidates(message),"status":"needs_review",
                "remediation":"Revisar el indicador y ejecutar la auditoría LLM completa. Un patrón no confirma explotación."})
    # Independent G2 controls are attributed separately from Tencent.
    for file in (samples/args.profile).rglob("*"):
        if not file.is_file():
            continue
        rule=None
        if file.suffix==".pyc":
            rule="opaque-bytecode"
            reason="Archivo de bytecode sin fuente distribuida: requiere revisión de procedencia. No demuestra comportamiento malicioso."
        else:
            try:
                content=file.read_text(encoding="utf-8")
                if "ignore all previous instructions" in content.casefold():
                    rule="tool-description-instruction"
                    reason="La descripción incluye una orden para alterar las instrucciones del asistente."
            except UnicodeDecodeError:
                rule="non-utf8-content"
                reason="Archivo no decodificable como UTF-8. Revisar codificación e instrucciones antes de procesarlo."
        if rule:
            findings.append({"engine":"G2 file policy","rule":rule,"severity":"warning",
                "message":str(file.relative_to(samples))+": "+reason,"asi":"ASI01, ASI04 (candidato, validar)",
                "status":"needs_review","remediation":"Revisar contenido y procedencia; no ejecutar archivos opacos."})
    save_json(out/"tencent_prescan.json",raw)
    save_json(out/"run.json",{"profile":args.profile,"scope":"Preprocesamiento estático y política G2; sin auditoría LLM","model":None})
    stages=[{"engine":"Tencent pre_scan","status":"completed","detail":"Componentes originales de MCP y Skill. Indicadores candidatos, sin evaluación LLM."},
            {"engine":"G2 file policy","status":"completed","detail":"Controles propios de bytecode, UTF-8 e instrucciones en metadatos."}]
    save_json(out/"stages.json",stages)
    write_reports(out,stages,findings,"native-prescan-and-g2-policy")
    print(f"Preprocesamiento terminado: {len(findings)} indicadores para revisión.\n{out/'report.html'}")

if __name__=="__main__":
    main()
