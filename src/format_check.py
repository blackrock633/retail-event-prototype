"""Apply the spreadsheet runtime's native print and calculation defaults after JS export."""
import argparse,subprocess,sys
from pathlib import Path
from common import ROOT, read_csv
p=argparse.ArgumentParser()
p.add_argument("skill",type=Path,help="Path to the spreadsheet skill containing container_tools")
p.add_argument("--root",type=Path,default=ROOT)
a=p.parse_args()
file=a.root/'legacy/Retail_Events.xlsx'
end=8+len(read_csv(a.root/'legacy/events.csv'))
def run(tool,*args):
    subprocess.run([sys.executable,a.skill/'container_tools'/tool,file,*args],check=True)
sheet="Event Planner and Tracker"
opts=["--middle","--print-input",sheet,"--print-output","Fall Recap","--print-output","Weekly Results"]
run("set_default_font.py",*opts)
# Canonicalize print-title name order after the first creation of defined names.
run("set_default_font.py",*opts)
for title,span,header in [(sheet,"B2:AD2","B8:AD8"),("Fall Recap","B2:M2","B10:M10"),("Weekly Results","B2:M2","B10:M10")]:
    opts.extend(["--title",title+"!"+span,"--gutter",title+"!A","--neutral-header",title+"!"+header])
run("check_style.py",*opts)
run("check_formulas.py",
    "--business-rule",f"{sheet}!J9:J{end}","Only inclusive durations with two dates are defined.",
    "--business-rule",f"{sheet}!AA9:AA{end}","A filed numeric zero must be distinguished from missing revenue.",
    "--business-rule",f"{sheet}!AB9:AB{end}","An undated event cannot be assigned to a reporting week.",
    "--subtotal","Weekly Results!D8:I8","--subtotal","Weekly Results!K8:M8",
    "--subtotal","Fall Recap!E8:J8","--subtotal","Fall Recap!L8")
run("check_worksheet_order.py")
