"""Assess raw dealing transcripts against tickets, policy and a saved priority matrix."""
import argparse
import base64
import csv
import hashlib
import json
import os
import random
import secrets
import shutil
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent


class Finding(BaseModel):
    rule: int = Field(ge=1, le=7)
    matrix_id: Literal['P01', 'P02', 'P03', 'P04', 'P05', 'P06', 'P07', 'P08']
    status: Literal['supported_issue', 'replay_required', 'no_issue_observed', 'insufficient_evidence']
    explanation: str
    segment_ids: list[int]


class Assessment(BaseModel):
    final_agreed_terms: str
    rule_1: list[Finding] = Field(min_length=1)
    rule_2: list[Finding] = Field(min_length=1)
    rule_3: list[Finding] = Field(min_length=1)
    rule_4: list[Finding] = Field(min_length=1)
    rule_5: list[Finding] = Field(min_length=1)
    rule_6: list[Finding] = Field(min_length=1)
    rule_7: list[Finding] = Field(min_length=1)

    @property
    def findings(self):
        result = []
        for number in range(1, 8):
            findings = getattr(self, f'rule_{number}')
            if any(finding.rule != number for finding in findings):
                raise ValueError(f'Rule {number} section contains another rule number.')
            result.extend(findings)
        return result


def utc():
    return datetime.now(timezone.utc).isoformat()


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as file:
        return list(csv.DictReader(file))


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')


def save_csv(path, rows, fields):
    temporary = path.with_suffix('.csv.tmp')
    with temporary.open('w', encoding='utf-8-sig', newline='') as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    temporary.replace(path)


def request(client, model, content, schema):
    for attempt in range(3):
        try:
            reply = client.interactions.create(
                model=model, input=content, store=False, timeout=120,
                response_format={'type': 'text', 'mime_type': 'application/json', 'schema': schema},
            )
            return json.loads(reply.output_text), getattr(reply, 'id', None), reply.model_dump(mode='json')
        except Exception as error:
            code = getattr(error, 'code', None)
            if attempt == 2 or code not in (429, 500, 502, 503, 504):
                raise
            time.sleep(10 * (attempt + 1))


def assess(client, model, prompt, policy, matrix, call, segments, tickets, output, attempt=1):
    evidence = {'call_id': call, 'segments': segments, 'trade_tickets': tickets,
                'dealing_policy': policy, 'review_priority_matrix': matrix}
    body = prompt + '\n\nEvidence JSON\n' + json.dumps(evidence, ensure_ascii=False)
    digest = hashlib.sha256((model + body + json.dumps(Assessment.model_json_schema(),sort_keys=True)).encode()).hexdigest()
    cached = output / f'{call}.json'
    if cached.exists():
        saved = json.loads(cached.read_text(encoding='utf-8'))
        if saved['request_sha256'] != digest:
            raise ValueError(f'{cached.name} contains results for different inputs. Choose a new output folder.')
        result = saved['response']
    else:
        save_json(output / f'{call}_request.json', {'model': model, 'input': body,
                  'response_schema': Assessment.model_json_schema(), 'store': False})
        result, interaction_id, raw_reply = request(client, model, body, Assessment.model_json_schema())
        save_json(output / f'{call}_api_response.json', raw_reply)
        saved = {'call_id': call, 'model': model, 'completed_utc': utc(),
                 'request_sha256': digest, 'interaction_id': interaction_id, 'response': result}
        save_json(cached, saved)
    parsed = Assessment.model_validate(result)
    if {finding.rule for finding in parsed.findings} != set(range(1, 8)):
        rejected = output / 'rejected_attempts' / f'{call}-{time.time_ns()}'
        rejected.mkdir(parents=True)
        for source in [cached, output / f'{call}_request.json', output / f'{call}_api_response.json']:
            if source.exists():
                shutil.move(str(source), rejected / source.name)
        save_json(rejected / 'REASON.json', {'reason': 'Missing policy rule coverage',
                  'rules_returned': sorted({f.rule for f in parsed.findings}), 'inputs_unchanged': True})
        if attempt >= 3:
            raise ValueError(f'{call}: all-seven-rule coverage failed after three attempts.')
        print(f'Retrying {call}: incomplete policy coverage; original response preserved.', flush=True)
        return assess(client, model, prompt, policy, matrix, call, segments, tickets, output, attempt + 1)
    by_id = {segment['segment_id']: segment for segment in segments}
    by_matrix = {entry['Matrix ID']: entry for entry in matrix}
    flags = []
    details = []
    for finding in parsed.findings:
        if any(i not in by_id for i in finding.segment_ids):
            raise ValueError(f'{call}: response cites an unknown segment.')
        if finding.status == 'replay_required' and finding.matrix_id != 'P05':
            raise ValueError(f'{call}: replay must use matrix P05.')
        if finding.status == 'supported_issue' and finding.matrix_id in ('P05', 'P08'):
            raise ValueError(f'{call}: supported issue must use P01-P04 or P06-P07.')
        if finding.status in ('no_issue_observed', 'insufficient_evidence') and finding.matrix_id != 'P08':
            raise ValueError(f'{call}: unflagged findings must use matrix P08.')
        priority = by_matrix[finding.matrix_id]['Priority']
        finding_data = finding.model_dump()
        finding_data['priority'] = priority
        finding_data['timestamps'] = ', '.join(f"{by_id[i]['start']} - {by_id[i]['end']}" for i in sorted(set(finding.segment_ids)))
        details.append(finding_data)
        if finding.status in ('supported_issue', 'replay_required'):
            flags.append(finding_data)
    rank = {'Routine': 0, 'Further Review': 1, 'High': 2, 'Critical': 3}
    priority = max((f['priority'] for f in flags), key=rank.get, default='Routine')
    record = {
        'Call ID': call, 'Priority': priority, 'Selected?': 'Yes' if flags else 'No',
        'Further Review?': 'Yes' if any(f['status'] == 'replay_required' for f in flags) else 'No',
        'Trade IDs': ', '.join(ticket['Trade ID'] for ticket in tickets) or 'None',
        'Final Agreed Terms': parsed.final_agreed_terms,
        'Selection Reason': '\n'.join(f"{f['matrix_id']} [{f['priority']}] {f['explanation']}" for f in flags) or 'No supported issue or material replay flag.',
        'Evidence Timestamps': '\n'.join(dict.fromkeys(f['timestamps'] for f in flags if f['timestamps'])),
        'Policy Findings': '\n'.join(f"Rule {f['rule']} / {f['matrix_id']} / {f['status']} / {f['priority']}: {f['explanation']} ({f['timestamps'] or 'No transcript timestamp'})" for f in details),
        'Model': model,
    }
    return record, details


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case-dir', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tickets', type=Path)
    parser.add_argument('--call', help='Optional Call ID for a focused ticket-change rerun.')
    parser.add_argument('--model', default='gemini-3.5-flash-lite')
    parser.add_argument('--random-seed', help='Optional text seed for a reproducible four-call sample.')
    args = parser.parse_args()
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        parser.error('Set GEMINI_API_KEY in your environment.')
    import truststore
    truststore.inject_into_ssl()
    from google import genai
    case = args.case_dir.resolve()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    transcripts = read_csv(case / 'CALL_TRANSCRIPTS.csv')
    matrix_path = case / 'REVIEW_PRIORITY_MATRIX.csv'
    matrix = read_csv(matrix_path)
    policy = (case / 'student_inputs/DEALING_POLICY.md').read_text(encoding='utf-8-sig')
    prompt = (case / 'ASSESSMENT_PROMPT.txt').read_text(encoding='utf-8')
    tickets = read_csv(args.tickets or case / 'student_inputs/TRADE_TICKETS.csv')
    all_calls = sorted({row['Call ID'] for row in transcripts})
    if args.call and args.call not in all_calls:
        parser.error('The requested Call ID is not in the transcript CSV.')
    calls = [args.call] if args.call else all_calls
    manifest_path = output / 'RUN_MANIFEST.json'
    if not manifest_path.exists():
        save_json(manifest_path, {'started_utc': utc(), 'model': args.model,
                  'matrix_sha256': hashlib.sha256(matrix_path.read_bytes()).hexdigest(),
                  'matrix_saved_before_run': matrix_path.stat().st_mtime < time.time(),
                  'scope': calls, 'status': 'running',
                  'input_sha256': {str(p.relative_to(case)) if p.is_relative_to(case) else p.name: hashlib.sha256(p.read_bytes()).hexdigest()
                                   for p in [case / 'CALL_TRANSCRIPTS.csv', matrix_path,
                                             case / 'ASSESSMENT_PROMPT.txt', case / 'student_inputs/DEALING_POLICY.md',
                                             args.tickets or case / 'student_inputs/TRADE_TICKETS.csv']},
                  'method': 'Live Gemini API using raw transcripts; no answer key in requests.'})
    rows = []
    findings = []
    with genai.Client(api_key=key) as client:
        for call in calls:
            print(f'Assessing {call}', flush=True)
            segments = [{'segment_id': i, 'start': r['Start Time'], 'end': r['End Time'], 'text': r['Transcript']}
                        for i, r in enumerate((r for r in transcripts if r['Call ID'] == call), 1)]
            record, details = assess(client, args.model, prompt, policy, matrix, call, segments,
                                     [r for r in tickets if r['Call ID'] == call], output)
            rows.append(record)
            findings.extend({'Call ID': call, **finding} for finding in details)
    fields = list(rows[0])
    save_csv(output / 'AI_ASSESSMENT_ALL_CALLS.csv', rows, fields)
    save_csv(output / 'AI_SELECTED_CALLS.csv', [r for r in rows if r['Selected?'] == 'Yes'], fields)
    save_json(output / 'FINDINGS.json', findings)
    if not args.call:
        sample_path = output / 'RANDOMLY_SELECTED_CALLS.csv'
        if not sample_path.exists():
            if len(all_calls) < 4:
                raise ValueError('At least four distinct calls are needed for the random sample.')
            seed = args.random_seed if args.random_seed is not None else secrets.token_hex(8)
            sample = random.Random(seed).sample(all_calls, 4)
            save_csv(sample_path, [{'Draw Order': i, 'Call ID': call, 'Seed': seed} for i, call in enumerate(sample, 1)], ['Draw Order','Call ID','Seed'])
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    manifest.update({'status': 'completed', 'completed_utc': utc(), 'assessed_calls': len(rows),
                     'selected_calls': [r['Call ID'] for r in rows if r['Selected?'] == 'Yes']})
    save_json(manifest_path, manifest)
    print(f'Saved {len(rows)} assessments.', flush=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        key = os.environ.get('GEMINI_API_KEY', '')
        message = str(error)
        if key:
            message = message.replace(key, '[redacted]')
        raise SystemExit(message)
