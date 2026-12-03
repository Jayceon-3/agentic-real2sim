"""Join immutable quality evidence with recorded asset-phase cost components."""
import argparse
from datetime import datetime, timezone
import importlib.util
from pathlib import Path
import shutil

from cost_evaluate import frozen, checked_hashes, write_csv
from cost_place import ROOT, read, write, sha, relative

FIELDS = ('input_tokens', 'cached_input_tokens', 'output_tokens', 'reasoning_output_tokens', 'total_tokens')


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def token_totals(receipts):
    known = [r['usage']['tokens'] for r in receipts if r.get('usage') is not None]
    for tokens in known:
        if tokens['total_tokens'] != tokens['input_tokens'] + tokens['output_tokens']:
            raise ValueError('Inclusive token total differs from input plus output')
        for subset, parent in [('cached_input_tokens', 'input_tokens'), ('reasoning_output_tokens', 'output_tokens')]:
            if tokens.get(subset) is not None and tokens[subset] > tokens[parent]:
                raise ValueError('Token subset exceeds inclusive parent')
    totals = {k: sum(r[k] for r in known) if known and all(r.get(k) is not None for r in known) else None for k in FIELDS}
    return dict(observed=totals, metered_tasks=len(known), missing_usage_tasks=len(receipts)-len(known),
                all_listed_tasks_have_usage=bool(receipts) and len(known)==len(receipts))


def asset_components(values):
    """Explicit non-overlapping clocks; accounted_active_seconds is a check only."""
    a = values['A-author-002'] + values['A-recovery-001'] + values['A-support-review-001'] + values['A-support-recovery-001']
    return dict(A=a+values['A-author-001']+values['A-native-001']+values['A-review-001'],
                B=sum(values[k] for k in ['B-dispatch-001', 'B-dispatch-002', 'B-generation-001', 'B-native-001', 'B-review-001']))


def generate(root, alignment, evaluation, out):
    contract = frozen(evaluation)
    checked_hashes(evaluation, read(evaluation / 'completion.json')['files'])
    if (ROOT / contract['pair']).resolve() != alignment:
        raise ValueError('Quality evidence belongs to a different asset pair')
    usage_bridge = load('cost_summary_usage', ROOT / 'scripts/sam3d_objects/codex_usage.py')
    collector = load('cost_summary_ledger', ROOT / 'scripts/sam3d_objects/costs.py')
    ledger = collector.Ledger(root / 'ledger').events()
    policy = ledger[0]
    inputs, receipts, clocks, components = {}, {}, {}, []

    def source(path):
        path = path.resolve()
        inputs[relative(path)] = sha(path)
        return read(path)

    def component(condition, phase, label, path, key='wall_seconds', primary=True):
        data = source(path)
        seconds = data[key]
        if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds < 0:
            raise ValueError('Invalid measured component duration')
        components.append(dict(condition=condition, phase=phase, component=label, wall_seconds=seconds,
                               primary=primary, source=relative(path), field=key))
        return data

    for p in [Path(__file__), ROOT / 'scripts/sam3d_objects/codex_usage.py', ROOT / 'scripts/sam3d_objects/costs.py', root / 'ledger/events.jsonl', root / 'ledger/collector_snapshot.py']:
        inputs[relative(p)] = sha(p)
    for c, names in [('A', ['A-author-001', 'A-author-002', 'A-support-review-001', 'A-review-001']),
                     ('B', ['B-dispatch-001', 'B-dispatch-002', 'B-review-001'])]:
        for name in names:
            folder = root / name
            receipt = component(c, 'asset', name, folder / 'usage-receipt.json')
            checked_hashes(folder, receipt['artifacts'])
            for file in receipt['artifacts']:
                inputs[relative(folder / file)] = sha(folder / file)
            if receipt.get('usage') is not None:
                if usage_bridge.extract(folder / 'events.jsonl') != receipt['usage']:
                    raise ValueError('Recorded tokens differ from the actual terminal task summary')
            receipts[name] = receipt
            clocks[name] = receipt['wall_seconds']
    for name in ['A-recovery-001', 'A-support-recovery-001']:
        clocks[name] = component('A', 'asset', name, root / name / 'recovery-receipt.json')['wall_seconds']
    batch = component('B', 'asset', 'B-generation-001', root / 'B-generation-001/batch.json', 'total_wall_seconds')
    clocks['B-generation-001'] = batch['total_wall_seconds']
    if batch['status'] != 'completed' or len(batch['requests']) != 1 or batch['requests'][0]['reused']:
        raise ValueError('This report requires the actual single cold request, not a warm-batch estimate')
    report = source(root / 'B-generation-001/operator-chair/report.json')
    ledger_batch = next(e for e in ledger if e['event'] == 'sam_batch')
    if ledger_batch['batch']['sha256'] != sha(root / 'B-generation-001/batch.json'):
        raise ValueError('GPU batch differs from the original ledger')
    for c in 'AB':
        clocks[f'{c}-native-001'] = component(c, 'asset', f'{c}-native-001', root / f'{c}-native-001/tool-receipt.json')['wall_seconds']
        native = source(root / f'{c}-native-assets-freeze.json')
        glb = root / ('A-generation-001/object.glb' if c == 'A' else 'B-generation-001/operator-chair/object.glb')
        if sha(glb) != native['glb_sha256']:
            raise ValueError('Generated asset does not match the evaluated native freeze')
        inputs[relative(glb)] = sha(glb)
        if sha(root / f'{c}-review-001/usage-receipt.json') != native['review_usage_sha256']:
            raise ValueError('Wrong native review usage receipt')
    generated = source(root / 'A-generation-001/generation-receipt.json')
    if generated['author_usage_sha256'] != sha(root / 'A-author-002/usage-receipt.json'):
        raise ValueError('Wrong authoring receipt')
    for name, checksum in generated['files'].items():
        if sha(root / 'A-generation-001' / name) != checksum:
            raise ValueError('Changed native A generation evidence')
    active = sum(clocks[k] for k in ['A-author-002', 'A-recovery-001', 'A-support-review-001', 'A-support-recovery-001'])
    if abs(active-generated['external_recovery']['accounted_active_seconds']) > 1e-8:
        raise ValueError('Nested A accounting does not match the explicit non-overlapping components')
    for c in 'AB':
        for stage in ['export', 'import', 'render']:
            component(c, 'post', stage, alignment / c / 'logs' / f'{stage}-timing.json')
        component(c, 'post', 'alignment-fit', alignment / c / 'optimization/operator-chair.json')
        for stage in ['check', 'render']:
            component(c, 'evaluation', stage, evaluation / 'logs' / f'{c}-{stage}-timing.json')
    for name in ['paired-alignment-001', 'paired-alignment-002']:
        for path in sorted((root / name).glob('*/logs/*-timing.json')):
            component(path.parent.parent.name, 'post-diagnostic-attempt', name+'/'+path.stem, path, primary=False)
        for path in sorted((root / name).glob('*/optimization/operator-chair.json')):
            component(path.parent.parent.name, 'post-diagnostic-attempt', name+'/alignment-fit', path, primary=False)
    for path in sorted((root / 'evaluation-001/logs').glob('*-timing.json')):
        component(path.name[0], 'evaluation-diagnostic-attempt', path.stem, path, primary=False)
    quality = source(evaluation / 'metrics/scores.json')
    for path in [evaluation / 'completion.json', evaluation / 'evaluation-inputs-freeze.json', alignment / 'frozen-alignment-scenes.json']:
        source(path)
    if quality['input_freeze_sha256'] != sha(evaluation / 'evaluation-inputs-freeze.json'):
        raise ValueError('Quality scores are stale')
    tokens = {c: token_totals([r for name, r in receipts.items() if name.startswith(c+'-')]) for c in 'AB'}
    walls = asset_components(clocks)
    observed = {c: dict(asset_component_seconds=walls[c], tokens=tokens[c],
        post_component_seconds=sum(r['wall_seconds'] for r in components if r['condition']==c and r['phase']=='post'),
        evaluation_component_seconds=sum(r['wall_seconds'] for r in components if r['condition']==c and r['phase']=='evaluation'),
        post_diagnostic_measured_seconds=sum(r['wall_seconds'] for r in components if r['condition']==c and r['phase']=='post-diagnostic-attempt'),
        evaluation_diagnostic_measured_seconds=sum(r['wall_seconds'] for r in components if r['condition']==c and r['phase']=='evaluation-diagnostic-attempt')) for c in 'AB'}
    ta, tb = (tokens[c]['observed']['total_tokens'] for c in 'AB')
    uncached = {c: tokens[c]['observed']['total_tokens']-tokens[c]['observed']['cached_input_tokens'] for c in 'AB'}
    eligible = quality['quality_gate']['engineering_quality_eligible']
    result = dict(status='retrospective_component_audit_completed', created_at_utc=datetime.now(timezone.utc).isoformat(),
        case='operator-chair', quality=quality['comparison'], static_quality_gate=quality['quality_gate'],
        cost_scope='Observed non-overlapping asset-production components through native inspection/review; import/alignment/evaluation excluded.',
        observed=observed, comparison=dict(quality_eligible=eligible, B_over_A_time=walls['B']/walls['A'],
        A_over_B_time=walls['A']/walls['B'], measured_cold_time_win=eligible and walls['A']/walls['B'] >= policy['time_win_ratio'],
        time_win_ratio_threshold=policy['time_win_ratio'], recorded_task_token_reduction_fraction=1-tb/ta,
        recorded_task_token_win=eligible and tb < ta, uncached_input_plus_output=uncached,
        uncached_input_plus_output_reduction_fraction=1-uncached['B']/uncached['A'],
        complete_asset_phase_time_win=None, complete_asset_phase_token_win=None, monetary_savings=None),
        B_runtime=dict(deployment=report['gpu'], attempts=1, reused=False, startup_seconds=sum(report['timings_seconds'][k] for k in ['runtime_import','model_init']),
        timings_seconds=report['timings_seconds'], startup_already_included=True, observed_warm_request_seconds=None),
        components=components, missing_and_limits=[
        'No inclusive cross-host asset coordinator clock: sums exclude manual work, gaps, transfer/queue/environment/setup and supervising-agent tokens.',
        'A-author-001 and B-dispatch-001 preserve null token usage; failed setup/API requests are not silently assigned zero.',
        'No nested Blender tool duration, A accounted_active_seconds, B startup or B request duration is added again to an inclusive parent component.',
        'Cached input is a subset of input; reasoning output is a subset of output. Task totals are input plus output and are not monetary charges.',
        'Same configured model gpt-6.1-sol/high, but CLI version changed; A required external execution and metered support normalization.',
        'B dispatch returned ready=false after read-only validation failed; later generation/native validation proceeded externally. Retain this deviation.',
        'A Blender tools ran locally on Windows/WSL; B neural generation ran on cluster A40. This is a deployment observation, not hardware-independent speed.',
        'Post-stage compiler/report/scorer and coordinator review are not completely timed or token-metered. The interrupted A render in paired-alignment-003 has no completed outer timer.',
        'Earlier diagnostic attempt subtotals are additional observations, not hidden in generation cost or a complete total. Some checks ran concurrently.',
        'One known object and one cold SAM request; no measured warm request or independent new physical-object replication.'],
        inputs=inputs)
    out.mkdir(parents=True, exist_ok=False)
    write(out / 'summary.json', result)
    write_csv(out / 'components.csv', components)
    write_csv(out / 'comparison.csv', [dict(condition=c, **{k:v for k,v in observed[c].items() if k!='tokens'}, **tokens[c]['observed']) for c in 'AB'])
    for name in inputs:
        path = ROOT / name
        if path.suffix == '.json' and name.startswith(relative(root)+'/') and '/logs/' not in name:
            dest = out / 'receipts' / path.relative_to(root)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dest)
    shutil.copy2(Path(__file__), out / 'collector_snapshot.py')
    checked_hashes(ROOT, inputs)
    print('QUALITY_COST_COMPONENT_AUDIT_COMPLETED', out, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--alignment', type=Path, required=True)
    p.add_argument('--evaluation', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    a = p.parse_args()
    generate(a.root.resolve(), a.alignment.resolve(), a.evaluation.resolve(), a.out.resolve())
