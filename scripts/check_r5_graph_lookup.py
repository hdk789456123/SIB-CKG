"""Read-only Neo4j/row-binding check for the authorized four graph diagnostic items."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.infrastructure.eval.graph_query_binding import (  # noqa: E402
    BoundGraphQueryTool,
    BoundGraphRowAttestor,
)
from backend.infrastructure.graph.kg_store import Neo4jGraphStore  # noqa: E402
from backend.infrastructure.tools.graph_tool import GraphQueryTool  # noqa: E402

BASE = ROOT / 'outputs/eval/r5/batch2-20261215'


def main():
    protocol = json.loads((BASE / 'protocols/common.json').read_text())
    attestor = BoundGraphRowAttestor(Path(protocol['graph_nodes']['path']), Path(protocol['graph_edges']['path']))
    auth = dict(line.split('=', 1) for line in (ROOT / 'outputs/audit/20261215-neo4j-live/local-auth.env').read_text().splitlines())
    user, password = auth['NEO4J_AUTH'].split('/', 1)
    reader = Neo4jGraphStore('bolt://127.0.0.1:7687', user, password)
    try:
        tool = BoundGraphQueryTool(GraphQueryTool(None, reader), attestor)
        items = [json.loads(line) for line in (BASE / 'cost_pilot_10/benchmark.jsonl').read_text().splitlines()][:4]
        checks = []
        for item in items:
            result = tool.query(item['question'])
            fields = ['measurement_id', 'paper_id', 'material_mention', 'property', 'value', 'unit', 'c_rate',
                      'voltage_low_V', 'voltage_high_V', 'cycle_number', 'temperature_C', 'evidence']
            rows = [{k: row[k] for k in fields} for row in result.rows]
            checks.append({'item_id': item['id'], 'trace': tool.calls[-1], 'rows': rows,
                           'expected_value_present': any(row['value'] == item['expected_value'] for row in rows)})
            print(f"{item['id']}: status={result.status}; method={result.method}; rows={len(rows)}; all_returned_rows_bound={tool.calls[-1]['all_returned_rows_bound']}; values={[r['value'] for r in rows]}")
        output = {'schema': 'r5_graph_binding_smoke_v1', 'snapshot_sha256': attestor.snapshot_sha256,
                  'model_calls': 0, 'checks': checks, 'gold_records_imported': 0}
        (BASE / 'graph_retest_10/graph_binding_smoke.json').write_text(json.dumps(output, ensure_ascii=False, indent=2) + '\n')
    finally:
        reader.close()


if __name__ == '__main__':
    main()
