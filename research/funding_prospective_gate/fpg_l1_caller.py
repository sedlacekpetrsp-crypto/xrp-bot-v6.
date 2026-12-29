"""FPG-L1r2 data-only caller (PAPER, offline, not imported by any bot).
Inputs: frozen events extract (read-only SELECT) + collector run dir (A/B raw + meta). Ledger/gate code unchanged.
Usage: python -I fpg_l1_caller.py <events.json> <run_dir> <out_dir>"""
import hashlib, json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import gate, ledger, collector  # noqa: E402


def load_reads(run_dir):
    reads = {'A': {}, 'B': {}}
    for m in sorted(Path(run_dir).glob('*.meta.json')):
        meta = json.loads(m.read_text())
        raw = m.with_name(m.name[:-len('.meta.json')] + '.raw').read_bytes()
        assert hashlib.sha256(raw).hexdigest() == meta['sha256'], m
        tag, iid = meta['fetch_id'].split('-', 1)[0], meta['fetch_id'].split('-', 1)[1].rsplit('-', 1)[0]
        assert iid not in reads[tag], ('duplicate read', tag, iid)
        reads[tag][iid] = dict(meta, raw=raw)
    return reads


def main(events_path, run_dir, out_dir):
    ex = json.loads(Path(events_path).read_text())
    cohort_sha = hashlib.sha256(Path(events_path).read_bytes()).hexdigest()
    ic = ex['independent_counts']
    rec = ledger.reconcile(ex['events'], ex['start_ms'], ex['cut_ms'],
                           independent_close_count=ic['v3_close'] + ic['v4_close'], open_state_ids=[],
                           independent_open_count=ic['v3_open_in_window'] + ic['v4_open_in_window'] + ic['carry_in_open'])
    reads = load_reads(run_dir)
    rows = ledger.evaluate(rec, collector.inst_id, reads['A'], reads['B'])
    summ = ledger.coverage(rec, rows, required_bots={'V3', 'V4'})
    run_id = Path(run_dir).name
    p = ledger.write_ledger(out_dir, cohort_sha, run_id, rec, rows, summ)
    print(json.dumps(dict(summary=summ, cohort_sha=cohort_sha, ledger_file=str(p),
                          ledger_sha=hashlib.sha256(p.read_bytes()).hexdigest()), indent=1, default=str))


if __name__ == '__main__':
    main(*sys.argv[1:4])
