"""Run transcription, Gemini assessment and four-call random sampling in one command."""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TICKET_FIELDS = {'Call ID','Trade ID','Trade Date','Counterparty','ABC Bank Direction',
                 'Base Currency','Base Amount','Quote Currency','Rate (DKK per base unit)','Settlement Date'}


def check_inputs(day):
    incoming = day / 'student_inputs'
    if not incoming.is_dir():
        raise ValueError(f'Create the student_inputs folder inside {day}.')
    recordings = sorted(p for p in incoming.iterdir() if p.is_file() and p.suffix.lower() == '.wav')
    if len(recordings) < 4:
        raise ValueError('At least four WAV recordings are needed for the random sample.')
    call_ids = [p.stem for p in recordings]
    if len(call_ids) != len(set(call_ids)):
        raise ValueError('Each recording must have a distinct Call ID filename.')
    ticket_path = incoming / 'TRADE_TICKETS.csv'
    with ticket_path.open(encoding='utf-8-sig', newline='') as stream:
        reader = csv.DictReader(stream)
        if not TICKET_FIELDS.issubset(reader.fieldnames or []):
            raise ValueError('Ticket CSV headers do not match the supplied example.')
        tickets = list(reader)
    if any(not r['Call ID'].strip() or not r['Trade ID'].strip() for r in tickets):
        raise ValueError('Ticket rows need nonblank Call ID and Trade ID fields.')
    policy = incoming / 'DEALING_POLICY.md'
    if not policy.read_text(encoding='utf-8-sig').strip():
        raise ValueError('The dealing policy is empty.')
    for name in ['ASSESSMENT_PROMPT.txt','REVIEW_PRIORITY_MATRIX.csv']:
        if not (ROOT / name).is_file():
            raise ValueError(f'Missing {name} beside the scripts.')
    return incoming, recordings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--day-dir', type=Path, default=ROOT,
                        help='Folder containing student_inputs; defaults to this solution folder.')
    parser.add_argument('--output', type=Path, help='New results folder; otherwise created automatically.')
    parser.add_argument('--model', default='gemini-3.5-flash-lite')
    parser.add_argument('--random-seed', help='Optional text seed for reproducing the four-call draw.')
    parser.add_argument('--check-inputs-only', action='store_true', help='Check files without AI calls or downloads.')
    args = parser.parse_args()
    incoming, recordings = check_inputs(args.day_dir.resolve())
    if args.check_inputs_only:
        print(f'Inputs ready: {len(recordings)} recordings, ticket headers, policy, matrix and prompt checked.')
        return
    if not os.environ.get('GEMINI_API_KEY', '').strip():
        raise ValueError('Set GEMINI_API_KEY before running. See README.md.')
    now = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_%f')
    output = (args.output or (ROOT / 'results' / now)).resolve()
    if output.exists():
        raise ValueError('Results folder already exists. Use a fresh folder to preserve previous results.')
    snapshot = output / 'evidence' / 'inputs'
    snapshot_inputs = snapshot / 'student_inputs'
    snapshot_inputs.mkdir(parents=True)
    for source in recordings + [incoming / 'TRADE_TICKETS.csv',incoming / 'DEALING_POLICY.md']:
        shutil.copy2(source, snapshot_inputs / source.name)
    for name in ['ASSESSMENT_PROMPT.txt','REVIEW_PRIORITY_MATRIX.csv']:
        shutil.copy2(ROOT / name, snapshot / name)
    manifest_path = output / 'RUN_STATUS.json'
    manifest = {'started_utc': datetime.now(timezone.utc).isoformat(), 'status':'running',
                'model':args.model,'source_folder':str(incoming),'calls':len(recordings)}
    manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    try:
        subprocess.run([sys.executable,str(ROOT / 'transcribe_calls.py'),
                        '--input',str(snapshot_inputs),'--output',str(snapshot / 'CALL_TRANSCRIPTS.csv')],check=True)
        review_output = output / 'evidence' / 'gemini'
        command = [sys.executable,str(ROOT / 'review_calls.py'),'--case-dir',str(snapshot),
                   '--output',str(review_output),'--model',args.model]
        if args.random_seed is not None:
            command += ['--random-seed',args.random_seed]
        subprocess.run(command,check=True)
        shutil.copy2(snapshot / 'CALL_TRANSCRIPTS.csv',output / 'Call_Transcripts.csv')
        shutil.copy2(review_output / 'AI_ASSESSMENT_ALL_CALLS.csv',output / 'AI_Assessments.csv')
        with (review_output / 'RANDOMLY_SELECTED_CALLS.csv').open(encoding='utf-8-sig',newline='') as stream:
            sample = list(csv.DictReader(stream))
        with (output / 'Random_Sample.csv').open('w',encoding='utf-8-sig',newline='') as stream:
            writer = csv.DictWriter(stream,fieldnames=['Draw Order','Call ID','Seed','Selection Method'])
            writer.writeheader()
            writer.writerows({**r,'Selection Method':'Python random.sample without replacement'} for r in sample)
        manifest['status'] = 'completed'
        print(f'Completed. Your three CSV files are in: {output}',flush=True)
    except Exception:
        manifest['status'] = 'failed; inspect the messages and preserved evidence'
        raise
    finally:
        manifest['finished_utc'] = datetime.now(timezone.utc).isoformat()
        manifest_path.write_text(json.dumps(manifest,indent=2),encoding='utf-8')


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        message = str(error)
        secret = os.environ.get('GEMINI_API_KEY','')
        if secret:
            message = message.replace(secret,'[redacted]')
        raise SystemExit(message)
