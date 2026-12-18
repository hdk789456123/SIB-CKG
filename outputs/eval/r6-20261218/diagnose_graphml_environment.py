"""Compare XML backends on synthetic carriage returns; do not rerun pytest or alter envs."""
import json,os,shutil,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218'
fixture=Path('/private/var/folders/nt/8ssvb6w968x4r1llv9r06kjc0000gn/T/pytest-of-houdengke/pytest-590/test_graphml_replaces_xml_ille0')
saved=OUT/'graphml_failed_test_fixture';saved.mkdir(exist_ok=False)
for name in ['graph.graphml','nodes.jsonl','edges.jsonl']:shutil.copy2(fixture/name,saved/name)
code="""import importlib.metadata as m,json,networkx as nx,sys
from pathlib import Path
p=Path(sys.argv[1]);g=nx.MultiDiGraph();q='quote\\t\\n\\r';g.add_edge('source','target',quote=q)
nx.write_graphml(g,p);actual=next(iter(nx.read_graphml(p,force_multigraph=True).edges(data=True)))[2]['quote']
try:lxml=m.version('lxml')
except m.PackageNotFoundError:lxml=None
print(json.dumps({'python':sys.executable,'networkx':m.version('networkx'),'lxml':lxml,'expected_codepoints':[ord(x) for x in q],'actual_codepoints':[ord(x) for x in actual],'roundtrip_equal':actual==q,'raw_contains_CR_entity':b'&#13;' in p.read_bytes(),'raw_contains_CR_byte':b'\\r' in p.read_bytes()}))
"""
results={}
for envname in ['sib-rag-clean-20261218','sib-rag-py311']:
 p=subprocess.run([f'/opt/anaconda3/envs/{envname}/bin/python','-c',code,str(OUT/f'graphml_probe_{envname}.graphml')],capture_output=True,text=True,check=True,env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
 results[envname]=json.loads(p.stdout)
report={'review_entry':'AI-R6-002','synthetic_probe_only':True,'production_code_changed':False,'package_installation_changed_for_probe':False,'results':results,'conclusion':'same NetworkX 3.6.1; clean declared extras have no lxml and scalar CR normalizes to LF on GraphML read; old environment includes lxml 6.1.3 and preserves CR via entity; original edge quote JSONL untouched','response':'do not install extra undeclared package or change code/test in this step; record OQ-R6-003 and retain failed clean-environment gate'}
(OUT/'graphml_environment_comparison.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
for name,result in results.items():print(name+': '+json.dumps(result))
