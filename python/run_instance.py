"""Solve one authentic benchmark with a configurable time limit."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import platform
import json
import scipy
import numpy
from hhcrsp import load_instance, solve, dump, validate

ROOT = Path(__file__).resolve().parents[1]

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', choices=[f'A{i}' for i in range(1,11)]+['B1'], default='A1')
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--incumbent', type=Path, help='Validated static solution JSON for objective-based time bounds')
    args = parser.parse_args()
    if args.seconds <= 0:
        parser.error('--seconds must be positive')
    size, number = (25,1) if args.instance == 'B1' else (10,int(args.instance[1:]))
    path = ROOT / f'data/InstanzCPLEX_HCSRP_{size}_{number}.txt'
    if not path.exists():
        parser.error('Benchmark missing. Run python python/download_data.py first.')
    print(f'Solving {args.instance} with a {args.seconds:g}-second limit.', flush=True)
    ins = load_instance(path)
    cutoff = None
    if args.incumbent:
        previous = json.loads(args.incumbent.read_text(encoding='utf8'))
        if previous.get('origins') != [0]*ins['k'] or previous.get('available') != [0.]*ins['k']:
            parser.error('The incumbent must be a static depot-origin solution.')
        measured = validate(ins, previous)
        cutoff = sum(measured[:3])/3
        print(f'Validated incumbent objective for bounding: {cutoff:.6f}', flush=True)
    ans = solve(ins, limit=args.seconds, baseline_cutoff=cutoff)
    ans['run_metadata'] = dict(instance=args.instance, limit_seconds=args.seconds,
        timestamp_utc=datetime.now(timezone.utc).isoformat(), python=platform.python_version(),
        scipy=scipy.__version__, numpy=numpy.__version__, platform=platform.platform())
    suffix = '_bounded' if args.incumbent else ''
    destination = args.output or ROOT / f'results/{args.instance}_{args.seconds:g}s{suffix}.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    dump(destination, ans)
    print(f'Status: {ans["status"]}. Validated: {ans["validated"]}. Saved: {destination}')
    if ans['validated']:
        print(f'Objective: {sum(ans["metrics"][:3])/3:.6f}. Lower bound: {ans["lower_bound"]:.6f}. Relative gap: {ans["gap"]:.6%}.')
    else:
        raise SystemExit(2)

if __name__ == '__main__':
    main()
