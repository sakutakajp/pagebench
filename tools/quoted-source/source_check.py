"""Second process re-extracts every local source from the sealed first document."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import base64,json
from svg_policy import source_proofs,MAX_LOCAL
def main():
    raw=sys.stdin.buffer.read(524289)
    if len(raw)>524288:return False
    data=json.loads(raw)
    doc=base64.b64decode(data['html'],validate=True)
    rows=data['images']
    return (len(doc)==data['size'] and 1<=len(rows)<=MAX_LOCAL and
            all(type(r['length']) is int and r['length']==len(body) for r,(body,form) in
                zip(rows,source_proofs(doc,[r['url'] for r in rows],sys.argv[1]))))
if __name__=='__main__':
    try:ok=main()
    except Exception:ok=False
    sys.exit(0 if ok else 1)
