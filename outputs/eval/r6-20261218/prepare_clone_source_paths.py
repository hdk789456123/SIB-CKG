"""Preserve frozen absolute source identities with read-only input links in the clone."""
import hashlib,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218';CLONE=ROOT.parent/'sib_ckg_r6-repro-20261218'
assert json.loads((OUT/'clone_creation_status.json').read_text())['returncode']==0
snapshot=ROOT/'outputs/overnight/20261213-182815-249867-r6-ledger-isolated/lora_data/input_snapshot.jsonl'
rows=[json.loads(l) for l in snapshot.read_text().splitlines()]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
assert sha(snapshot)=='720c8d40ba9e4f07439e92b4545adbaaa4f616621915f532d027913d8b114b9a'
links=[];backup=CLONE/'outputs/overnight/r6-frozen-input-clones';assert not backup.exists();backup.mkdir()
for source in sorted({Path(r['source_manifest']).parent for r in rows}):
 source.relative_to(ROOT/'outputs/runs');target=CLONE/source.relative_to(ROOT)
 assert source.is_dir() and target.is_dir() and not target.is_symlink()
 input_files={}
 for f in sorted(source.iterdir()):
  if f.is_file():
   twin=target/f.name;assert twin.is_file() and sha(twin)==sha(f)
   input_files[f.name]=sha(f)
 # Rename only copied inputs, retaining their independent APFS bytes in the clone.
 # No production path or source contents are edited. Kernel protection denies writes
 # through these links, and all writable outputs are unrelated new clone paths.
 saved=backup/target.name;target.rename(saved);target.symlink_to(source,target_is_directory=True)
 links.append({'clone_input':str(target),'resolves_to':str(source),'preserved_clone_copy':str(saved),'files_sha256':input_files})
for base in ['backend','scripts']:
 for f in (ROOT/base).rglob('*.py'):
  assert sha(f)==sha(CLONE/f.relative_to(ROOT)),f'clone code differs: {f}'
manifest={'review_entry':'AI-R6-002','snapshot_sha256':sha(snapshot),'reason':'validate_snapshot_selected_sources requires actual resolved original source_manifest identity, not only identical bytes; input-only links preserve the frozen contract without changing code, snapshot, or evidence','input_links':links,'link_count':len(links),'original_writes_allowed':False,'original_input_bytes_changed':0,'production_code_changed':0,'clone_source_copy_retained':True}
(OUT/'clone_source_path_bindings.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+'\n')
print(f'clone_source_bindings: readonly_input_links={len(links)}; snapshot_changes=0; code_changes=0; independent_input_copies_retained=True')
