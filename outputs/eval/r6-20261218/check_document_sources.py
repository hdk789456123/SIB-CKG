"""Read current frozen document facts; no inference, model or database calls."""
import collections,csv,hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def readcsv(name):
 with (ROOT/name).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
papers=readcsv('data/gold/papers.csv'); split={r['paper_id']:r['split'] for r in papers}
measurements=readcsv('data/gold/measurements.csv')
bench={s:[json.loads(l) for l in (ROOT/f'data/benchmark/v2/{s}.jsonl').read_text().splitlines() if l] for s in ['dev','test']}
graph=ROOT/'data/kg/v2.4-material-hygiene'
labels=collections.Counter(json.loads(l)['_label'] for l in (graph/'nodes.jsonl').open())
snapshot=ROOT/'outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl'
facts={'corpus':json.loads((ROOT/'data/processed/corpus_summary.json').read_text()),'gold':{'papers':len(papers),'paper_split':dict(collections.Counter(split.values())),'measurements':len(measurements),'measurement_split':dict(collections.Counter(split[r['paper_id']] for r in measurements))},'R5':{'split':{s:len(rows) for s,rows in bench.items()},'verified_all':all(r['verified']==1 for rows in bench.values() for r in rows)},'graph':{'labels':dict(labels),'nodes':sum(labels.values()),'edges':sum(1 for _ in (graph/'edges.jsonl').open()),'sha256':{n:sha(graph/n) for n in ['nodes.jsonl','edges.jsonl']}},'snapshot':{'path':str(snapshot.relative_to(ROOT)),'sha256':sha(snapshot),'papers':sum(1 for _ in snapshot.open())},'prompt_sha256':json.loads((ROOT/'outputs/eval/r4/repeat-20261218/text2cypher_execution_freeze.json').read_text())['prompt_sha256'],'R4_statistics':json.loads((ROOT/'outputs/eval/r4/repeat-20261218/repeat_summary.json').read_text())['descriptive_statistics_complete_rounds']}
(ROOT/'outputs/eval/r6-20261218/document_source_facts.json').write_text(json.dumps(facts,ensure_ascii=False,indent=2)+'\n')
print(f"document_sources: corpus={facts['corpus']['primary_papers']}; gold={len(papers)}/{len(measurements)}; R5={len(bench['dev'])}/{len(bench['test'])}; graph={sum(labels.values())}/{facts['graph']['edges']}/{labels['Measurement']}")
print('snapshot_sha256='+facts['snapshot']['sha256'])
