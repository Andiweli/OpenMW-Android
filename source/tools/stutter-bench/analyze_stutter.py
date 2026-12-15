import re, sys
import os
S = os.environ.get('BENCH_LOG_DIR', '.')
labels = sys.argv[1:]
keys = ['route1', 'weather1', 'vfx1', 'route2', 'weather2', 'vfx2']
print(f"{'run':14} {'phase':9} {'fps':>5} {'p50':>6} {'p99':>6} {'max':>7} {'>50':>4} {'>100':>4} {'>200':>4} {'stutter_ms':>10}")
for L in labels:
    try:
        text = open(f'{S}/openmw_{L}.log', encoding='latin-1').read()
    except FileNotFoundError:
        continue
    for m in re.finditer(r'BENCH SUMMARY (\S+) frames=(\d+) secs=([\d.]+) fps=([\d.]+) p50=([\d.]+) p95=([\d.]+) p99=([\d.]+) max=([\d.]+) >50ms=(\d+) >100ms=(\d+) >200ms=(\d+) stutter_ms=(\d+)', text):
        ph = m.group(1)
        if ph not in keys and not ph.startswith('tp'):
            continue
        print(f"{L:14} {ph:9} {m.group(4):>5} {m.group(5):>6} {m.group(7):>6} {m.group(8):>7} {m.group(9):>4} {m.group(10):>4} {m.group(11):>4} {m.group(12):>10}")
    spikes = re.findall(r'BENCH SPIKE (\S+) t=([\d.]+) frame=(\d+)ms', text)
    big = [(p, float(t), int(f)) for p, t, f in spikes if int(f) >= 150 and not p.startswith(('tp', 'settle'))]
    print(f"  spikes >=150ms ({L}): " + ', '.join(f"{p}@{t:.1f}s:{f}" for p, t, f in big))
