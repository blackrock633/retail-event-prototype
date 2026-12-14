"""Generate, optionally render Excel, then validate the bundle from an isolated run directory."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from common import ROOT, read_json
from generate import build

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--config",type=Path,default=ROOT/"config/scenario.json")
    parser.add_argument("--seed",type=int)
    parser.add_argument("--excel",action="store_true",help="Also run the spreadsheet runtime and recalculate a copy")
    parser.add_argument("--skill",type=Path,help="Spreadsheet skill directory for formatting and print checks")
    args=parser.parse_args()
    out=args.out.resolve()
    settings=read_json(args.config)
    if args.seed is not None:
        settings["seed"]=args.seed
    env=dict(os.environ,EVENT_BUNDLE=str(out),PYTHON=sys.executable,PYTHONDONTWRITEBYTECODE="1")
    env.pop("DATA_ONLY",None)
    runtime=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node"
    if args.excel:
        if runtime.is_dir():
            env["PATH"]=str(runtime/"bin")+os.pathsep+env["PATH"]
            env["NODE_PATH"]=str(runtime/"node_modules")
        if args.skill is None:
            skills=sorted(Path.home().glob(".codex/plugins/cache/openai-primary-runtime/spreadsheets/*/skills/spreadsheets"))
            args.skill=skills[-1] if skills else None
        if not args.skill or not (args.skill/"container_tools/check_style.py").exists():
            parser.error("Use --skill with the spreadsheet runtime directory or omit --excel for data only")
    elif (out/"legacy/Retail_Events.xlsx").exists():
        parser.error("Use a separate --out for data-only runs so an existing workbook cannot go stale")
    build(out,settings)
    run=[sys.executable,"-m","unittest","discover","-s",str(ROOT/"tests"),"-v"]
    extra=""
    if args.excel:
        # Resolve @oai/artifact-tool using the runtime or the local workspace link.
        subprocess.run(["node","--max-old-space-size=6144",ROOT/"src/workbook.mjs",out],env=env,check=True)
        subprocess.run([sys.executable,ROOT/"src/format_check.py",args.skill,"--root",out],env=env,check=True)
        result=subprocess.run(["node","--max-old-space-size=6144",ROOT/"tests/recalculate.mjs",out],
                              env=env,check=True,text=True,stdout=subprocess.PIPE)
        extra="\nRecalculation on a copy in the spreadsheet runtime\n"+result.stdout
    else:
        run+=["-p","test_model.py"]
    result=subprocess.run(run,env=env,text=True,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    log=result.stdout+extra
    (out/"reports/validation.txt").write_text(log,encoding="utf-8")
    print(log)
    result.check_returncode()
    print("Output",out)

if __name__=="__main__":
    main()
