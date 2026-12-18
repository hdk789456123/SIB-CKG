"""Scan a proposed commit without printing credentials or altering the index."""
import json,re,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3];OUT=ROOT/'outputs/eval/r6-20261218'
SENSITIVE_NAMES=re.compile(r'(?:SECRET|TOKEN|PASSWORD|API_KEY|ACCESS_KEY|PRIVATE_KEY)',re.I)
def values():
 secrets=[]
 for line in (ROOT/'.env').read_text().splitlines():
  if line.lstrip().startswith('#') or '=' not in line:continue
  key,value=line.split('=',1);value=value.strip().strip('\"').strip("'")
  if SENSITIVE_NAMES.search(key) and len(value)>=8 and not any(x in value.lower() for x in ['your_','your-','changeme','example','placeholder']):secrets.append(value.encode())
 return secrets
def scan(paths):
 secret_values=values();findings=[];checked=0
 for n in paths:
  p=ROOT/n
  if not p.is_file():continue
  if p.name in {'.env','local-auth.env'} or p.suffix in {'.pem','.key'}:findings.append({'file':n,'kind':'secret_file_name'});continue
  data=p.read_bytes();checked+=1
  for value in secret_values:
   if value in data:findings.append({'file':n,'kind':'matches_private_env_secret'});break
  if re.search(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',data):findings.append({'file':n,'kind':'private_key'})
  if re.search(rb'https?://[^\s/:]+:[^\s/@]+@',data):findings.append({'file':n,'kind':'url_embedded_credentials'})
 result={'review_entry':'AI-R6-002','checked_files':checked,'findings':findings,'secret_values_printed':False,'env_tracked':bool(subprocess.run(['git','ls-files','--','.env'],capture_output=True,text=True,check=True).stdout.strip()),'status':'pass' if not findings else 'fail'}
 print(json.dumps(result,ensure_ascii=False));assert not result['env_tracked'] and not findings,'candidate contains credential-like content; see redacted findings'
 return result
if __name__=='__main__':
 import sys
 scan(json.loads(Path(sys.argv[1]).read_text())['candidate_files'])
