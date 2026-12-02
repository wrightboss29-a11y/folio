"""Bounded, sequential local-model smoke evaluation; never writes to Folio's database."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.research import ai

CASES=[
    ('earnings',[
        dict(id='synthetic-earnings',title='Synthetic evaluation only',text='This is fictional evaluation data, not an actual company report. ExampleCo reported quarterly revenue of $12 billion compared with $10 billion in the comparable prior-year quarter. Operating margin fell from 24 percent to 21 percent because reported operating costs grew faster than revenue. No consensus estimate, guidance, or stock price is supplied.',symbol='EXAMPLE')
    ],'Summarize the reported revenue and margin directions. Do not invent expectations or guidance, perform arithmetic, or issue trade recommendations.'),
    ('causation',[
        dict(id='synthetic-move',title='Synthetic price reading',text='Fictional ExampleCo closed 6 percent lower on the supplied observation date. No intraday price path or transaction-level information is available.',symbol='EXAMPLE'),
        dict(id='synthetic-news',title='Synthetic issuer excerpt',text='ExampleCo announced a new data-center partnership on the same date as the observed price reading. The issuer did not discuss the stock move or provide financial terms.',symbol='EXAMPLE')
    ],'Explain what the sources establish and what remains unknown. The price move and announcement occurring on the same day do not establish that the announcement caused the move.')
]

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',required=True)
    parser.add_argument('--alias',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--port',type=int,default=1245)
    opts=parser.parse_args()
    path=Path(opts.model).resolve(strict=True)
    with path.open('rb') as handle:
        if handle.read(4)!=b'GGUF':raise ValueError('Not a GGUF model')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',opts.port))==0:raise ValueError('Evaluation port is already in use; no process was changed')
    os.environ['FOLIO_LOCAL_ENGINE']='llamacpp'
    os.environ['FOLIO_LOCAL_URL']=f'http://127.0.0.1:{opts.port}'
    output=Path(opts.output);output.parent.mkdir(parents=True,exist_ok=True)
    result=dict(model=opts.alias,path=str(path),bytes=path.stat().st_size,cases=[],context=8192,scope='Two synthetic Folio integration checks, not a model benchmark or accuracy certification.')
    command=[str(ROOT/'runtime/llamacpp/llama-server.exe'),'--model',str(path),'--alias',opts.alias,'--host','127.0.0.1','--port',str(opts.port),'--ctx-size','8192','--parallel','1','--threads',str(max(2,min(8,(os.cpu_count() or 4)-2)))]
    with output.with_suffix('.server.log').open('wb') as log:
        proc=subprocess.Popen(command,stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        try:
            started=time.monotonic();deadline=started+180;ready=False
            print('Loading '+opts.alias,flush=True)
            while time.monotonic()<deadline:
                if proc.poll() is not None:raise RuntimeError('Model server exited; see its local log')
                try:ready=opts.alias in ai.model_names()
                except Exception:ready=False
                if ready:break
                time.sleep(1)
            if not ready:raise RuntimeError('Model did not become ready before the startup deadline')
            result['startup_seconds']=round(time.monotonic()-started,2)
            for label,evidence,task in CASES:
                began=time.monotonic();print('Checking '+label,flush=True)
                try:
                    answer=ai.analyze(opts.alias,evidence,task=task)
                    result['cases'].append(dict(case=label,valid=True,seconds=round(time.monotonic()-began,2),result=answer))
                except Exception as exc:
                    result['cases'].append(dict(case=label,valid=False,seconds=round(time.monotonic()-began,2),error=type(exc).__name__+': '+str(exc)))
                output.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
                print(label+': '+str(result['cases'][-1]['valid'])+' in '+str(result['cases'][-1]['seconds'])+'s',flush=True)
        finally:
            proc.terminate()
            try:proc.wait(timeout=10)
            except subprocess.TimeoutExpired:proc.kill();proc.wait(timeout=10)
    output.write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')

if __name__=='__main__':main()
