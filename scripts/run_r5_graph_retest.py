"""Execute the explicitly authorized same-ten-dev-item graph retest once, never full R5."""
import argparse
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
BASE = ROOT / 'outputs/eval/r5/batch2-20261215'
OUT = BASE / 'graph_retest_10'
os.environ.update(HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1', TOKENIZERS_PARALLELISM='false', OMP_NUM_THREADS='4', MKL_NUM_THREADS='4')

from backend.infrastructure.ai import chat_models  # noqa: E402
from scripts.run_controlled_qa import main as run_workflow  # noqa: E402


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    global OUT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out-dir', type=Path, default=OUT)
    parser.add_argument('--graph-protocol', type=Path, default=BASE / 'protocols/common.json')
    parser.add_argument('--neo4j-uri', default='bolt://127.0.0.1:7687')
    parser.add_argument('--review-entry', default='AI-R5-004')
    args = parser.parse_args()
    OUT = args.out_dir.resolve()
    args.graph_protocol = args.graph_protocol.resolve()
    assert OUT.is_dir() and not (OUT / 'run').exists(), 'authorized graph retest must not be repeated'
    source = BASE / 'cost_pilot_10/benchmark.jsonl'
    items = [json.loads(line) for line in source.read_text().splitlines()]
    assert [r['id'] for r in items] == ['A007', 'A013', 'B004', 'B013', 'C001', 'C002', 'D001', 'D002', 'E012', 'E013']
    assert all(r['split'] == 'dev' for r in items)
    benchmark = OUT / 'benchmark.jsonl'
    benchmark.write_bytes(source.read_bytes())
    original_review = json.loads((BASE / 'cost_pilot_10/item_review.json').read_text())
    item_review = OUT / 'item_review.json'
    item_review.write_text(json.dumps(original_review, ensure_ascii=False, indent=2) + chr(10))
    review = json.loads((BASE / 'cost_pilot_10/review.json').read_text())
    review.update(reviewed_at=datetime.now().astimezone().isoformat(),
                  audit={'path': str(item_review), 'sha256': sha(item_review)})
    signoff = OUT / 'review.json'
    signoff.write_text(json.dumps(review, ensure_ascii=False, indent=2) + chr(10))
    (OUT / 'prices.json').write_bytes((BASE / 'cost_pilot_10/prices.json').read_bytes())
    protocol = {
        'authorization': 'User explicitly authorized repair and same-ten-question retest; full execution still requires confirmation.',
        'original_benchmark_sha256': sha(source), 'benchmark_sha256': sha(benchmark),
        'selected_ids': [r['id'] for r in items], 'split': 'dev', 'system': 's4',
        'question_changes': 0, 'rubric_changes': 0, 'full_run_authorized': False,
        'query_rewrite': {'max_tokens': 256, 'disable_thinking': True},
        'graph_lookup': {'template': 'source_record_lookup', 'unknown_conditions_match': False, 'gold_imported': 0},
        'budget_cap_CNY': 139, 'review_entry': args.review_entry,
        'design_protocol': 'execution_protocol_v3.json',
        'design_protocol_sha256': sha(BASE / 'execution_protocol_v3.json'),
        'planner': {'max_tokens': 1500, 'disable_thinking': True, 'schema': 'PlanSchema', 'max_subtasks': 3},
        'judge': {'max_tokens': 1200, 'disable_thinking': True, 'native_json_schema': True, 'untrusted_data_boundary': 'JSON-encoded answer/evidence values; embedded instructions never govern judge output', 'schema': 'score, Chinese reason <=30 chars (hard limit80), evidence_ids, optional failure_type'},
        'other_chat': {'max_tokens': 8192, 'timeout': 180, 'stream_usage': True, 'sdk_max_retries': 0},
        'text2cypher': {'client_lifetime': 'one request, same loop for open and close', 'timeout': 120, 'max_tokens': 4096, 'sdk_max_retries': 0},
        'quality_reporting': 'mechanism qualitative only; no mechanism rate or inclusion in total quality rates',
        'no_additional_retest_or_full_run': True,
        'bound_graph_protocol': str(args.graph_protocol),
        'bound_graph_protocol_sha256': sha(args.graph_protocol),
    }
    (OUT / 'protocol.json').write_text(json.dumps(protocol, ensure_ascii=False, indent=2) + chr(10))
    from langchain_core.callbacks import BaseCallbackHandler
    class JudgeResponseRecorder(BaseCallbackHandler):
        raise_error = True
        def __init__(self):
            self.position = 0
        def on_llm_end(self, response, **kwargs):
            self.position += 1
            directory = OUT / 'judge_responses'
            directory.mkdir(exist_ok=True)
            payload = [g.text for group in response.generations for g in group]
            (directory / f'{self.position:04d}.json').write_text(json.dumps(payload, ensure_ascii=False, indent=2) + chr(10))
    recorder = JudgeResponseRecorder()
    original = chat_models.init_chat_model
    def bounded_model(*args, **kwargs):
        kwargs.setdefault('max_tokens', 8192)
        kwargs.setdefault('timeout', 180)
        kwargs.setdefault('stream_usage', True)
        kwargs.setdefault('max_retries', 0)
        if kwargs.get('max_tokens') == 1200:
            kwargs['callbacks'] = [recorder]
        return original(*args, **kwargs)
    chat_models.init_chat_model = bounded_model
    auth = dict(line.split('=', 1) for line in (ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env').read_text().splitlines())
    user, password = auth['NEO4J_AUTH'].split('/', 1)
    os.environ.update(NEO4J_USER=user, NEO4J_PASSWORD=password, NEO4J_URI=args.neo4j_uri)
    print('retest_selected=' + ','.join(r['id'] for r in items), flush=True)
    print('planner_max_tokens=1500; judge_max_tokens=1200; rewrite_max_tokens=256; thinking=false; full_run_authorized=false', flush=True)
    return run_workflow(['--protocol', str(args.graph_protocol), '--recipe', 's4',
        '--out-dir', str(OUT / 'run'), '--benchmark', str(benchmark), '--benchmark-review', str(signoff),
        '--split', 'dev', '--qualitative-mechanism', '--run-with-model-calls'])


if __name__ == '__main__':
    raise SystemExit(main())
