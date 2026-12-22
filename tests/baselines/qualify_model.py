"""One optional offline model call with synthetic instructions and no user content."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'mcp-servers/baseline-mcp'))


def generate(executable,model):
    grammar="""root ::= "{\\"items\\":[" first "," second "]}"
first ::= "{\\"line\\":1,\\"requirement\\":" rule "}"
second ::= "{\\"line\\":2,\\"requirement\\":" rule "}"
rule ::= "\\"Require SSH version 2\\"" | "\\"Require SSH version 1\\"" | "\\"Disable HTTP\\"" | "\\"Clarify\\""
"""
    instructions="""Read each of the following two requirements and select the matching rule for that line.
Choose from Require SSH version 2, Require SSH version 1, Disable HTTP or Clarify.
Return JSON with two items. Use the original line number for each.
1. Management SSH connections must use version two.
2. Turn off the plain HTTP server.
Answer in JSON only. /no_think"""
    with tempfile.TemporaryDirectory() as private:
        args=[executable,'--offline','-m',str(model),'--no-conversation','--no-warmup',
              '--no-display-prompt','--seed','17','--temp','0','-c','1024','-n','96',
              '-t','4','-ngl','0','--grammar',grammar,'-p',instructions+'\n']
        run=subprocess.run(args,cwd=private,stdin=subprocess.DEVNULL,capture_output=True,timeout=150,
                           env={'HOME':private,'PATH':'/usr/bin:/bin','LC_ALL':'C','NO_COLOR':'1'})
    if run.returncode or len(run.stdout)>8192:
        raise RuntimeError('local model invocation failed')
    return json.loads(run.stdout.strip().removesuffix(b' [end of text]'))


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--gguf',type=Path,required=True)
    args=parser.parse_args()
    exe=shutil.which('llama-completion')
    if not exe or not args.gguf.is_absolute() or not args.gguf.is_file():
        parser.error('Specify an installed, trusted local GGUF and llama-completion')
    result=generate(exe,args.gguf)
    from baselines.policy import model_candidate
    row=model_candidate('management','synthetic-doc',dict(result,model='local-gguf'))
    assert row['state']=='draft' and not row['questions']
    assert [(r['fact'],r['value']) for r in row['definition']['rules']]==[('ssh.version',2),('http.enabled',False)]
    print('Two correct suggestions, draft only. One local model call. No active policy or device access.')


if __name__=='__main__':
    main()
