"""Bind source/read/decision evidence to a current task and real artifacts.
This checks evidence consistency, not a model's private reasoning or artistic quality.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
try:
    from .intent_handoff import CREATIVE_CRAFT_KEYS
    from .offline_package_lint import _no_duplicate_pairs
    from .knowledge_catalog import validate_catalog
    from .knowledge_routes import check_read_evidence
    from ._common import stable_digest as task_fingerprint
except ImportError:
    from intent_handoff import CREATIVE_CRAFT_KEYS
    from offline_package_lint import _no_duplicate_pairs
    from knowledge_catalog import validate_catalog
    from knowledge_routes import check_read_evidence
    from _common import stable_digest as task_fingerprint

FEATURE_DOMAINS = {
    'camera': 'camera_space', 'segmented': 'camera_space', 'visual': 'assets', 'assets': 'assets',
    'sound': 'sound', 'silent': 'sound', 'no_dialogue': 'sound', 'look': 'look_lighting',
    'stylized': 'look_lighting', 'direction': 'story_direction', 'performance': 'performance',
    'motion': 'motion_physics', 'continuity': 'continuity', 'reverse': 'reverse', 'mirror': 'reverse',
    'fight': 'motion_physics', 'timing': 'editing_delivery', 'opening': 'story_direction',
    'prompting': 'editing_delivery', 'review': 'editing_delivery', 'maintenance': 'workflow_governance',
}

def artifact_fingerprint(artifacts):
    normalized = {name: value.decode('utf-8') if isinstance(value, bytes) else str(value) for name, value in artifacts.items()}
    return task_fingerprint(normalized)

def _text_values(value):
    """Literal excerpts belong to one string value, never to JSON syntax or keys."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, dict)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _text_values(item)

def _requirement_shots(task, expected):
    """Match plan_context's shot:field identifiers and explicit constraint targets."""
    if not task.get('intent_format'):
        return {}
    shots = {str(shot.get('id') or i) for i, shot in enumerate(task.get('shots', []))}
    scopes = {}
    for key in expected:
        shot, sep, field = key.rpartition(':')
        if sep and shot in shots and not (shot == 'decision' and field in task.get('decisions', {})):
            scopes[key] = {shot}
    for i, constraint in enumerate(task.get('constraints') or []):
        key = constraint.get('id') or 'constraint:%d' % i
        targets = constraint.get('shots') or []
        if not isinstance(targets, list) or not set(map(str, targets)) <= shots:
            raise ValueError('Invalid constraint shot scope: ' + key)
        scopes[key] = set(map(str, targets))
    return scopes

def _task_passages(task):
    """Collect project and shot prose separately, excluding protocol fields and IDs."""
    shared = [task.get('goal'), task.get('evidence')]
    by_shot = {}
    if not task.get('intent_format'):
        shared.extend(row.get('text') for row in task.get('requirements', []))
        return shared, by_shot
    for key, decision in task.get('decisions', {}).items():
        if isinstance(decision, dict):
            shared.append(decision.get('evidence'))
            value = decision.get('value')
        else:
            value = decision
        if key == 'visual_style' and isinstance(value, dict):
            shared.extend([value.get('text'), value.get('technique')])
        elif key in {'aspect_ratio', 'shared_identity_and_wardrobe'}:
            shared.append(value)
    for entity in task.get('entities') or []:
        if isinstance(entity, dict):
            shared.extend([entity.get('name'), entity.get('description')])

    def add_details(row, passages, state_field):
        sound = row.get('sound') or {}
        for key in ('allowed', 'forbidden'):
            passages.extend(sound.get(key) or [])
        for state in (row.get(state_field) or {}).values():
            if isinstance(state, dict):
                passages.append(state.get('value'))

    add_details(task, shared, 'world_state_initial')
    for i, shot in enumerate(task.get('shots', [])):
        passages = [shot.get('description'), shot.get('evidence')]
        passages.extend(shot.get(key) for key in CREATIVE_CRAFT_KEYS)
        add_details(shot, passages, 'world_state_delta')
        by_shot[str(shot.get('id') or i)] = passages
    for row in task.get('constraints') or []:
        targets = row.get('shots') or []
        content = [row.get('text'), row.get('evidence')]
        if not targets:
            shared.extend(content)
        for shot in targets:
            by_shot[str(shot)].extend(content)
    return shared, by_shot

def _check_task_quotes(quotes, rationale, targets, shared, by_shot):
    def contains(passages, quote):
        return any(isinstance(value, str) and quote in value for value in passages)

    if not isinstance(quotes, list) or not quotes:
        raise ValueError('Decision needs current-task evidence')
    covered = set()
    for quote in quotes:
        if not isinstance(quote, str) or len(quote.strip()) < 4 or quote not in rationale:
            raise ValueError('Decision rationale must cite concrete current-task evidence')
        if contains(shared, quote):
            covered.update(targets)
            continue
        hits = {shot for shot in targets or by_shot if contains(by_shot[shot], quote)}
        if not hits:
            raise ValueError('Missing current-task evidence in the applicable task content')
        covered.update(hits)
    if targets - covered:
        raise ValueError('Missing current-task evidence for shot(s): ' + ', '.join(sorted(targets - covered)))

def _prompt_bodies(raw):
    packages = json.loads(raw, object_pairs_hook=_no_duplicate_pairs)
    if not isinstance(packages, list) or not packages:
        raise ValueError('Expected a nonempty prompt_packages array')
    bodies = {}
    for package in packages:
        blocks = package.get('blocks')
        if isinstance(blocks, list):
            blocks = [block.get('text') for block in blocks if isinstance(block, dict)]
        elif not isinstance(blocks, dict):
            raise ValueError('Missing prompt package blocks')
        bodies.setdefault(str(package.get('shot_id') or ''), []).extend(_text_values(blocks))
    return bodies

def evaluate_delivery_review(skill_root, task, artifacts, review, *, capture_root=None, session_id=None):
    root = Path(skill_root).resolve()
    failures = []
    result = {'status': 'REVIEW_REQUIRED', 'delivery_ready': False, 'failures': failures, 'creative_quality_verified': False, 'media_quality_verified': False, 'generation_authorized': False, 'scope': 'Source and decision evidence consistency; not proof of understanding or artistic quality'}
    if not isinstance(review, dict):
        failures.append('A current creative-review/v1 record is required')
        return result
    try:
        if review.get('review_format') != 'creative-review/v1': raise ValueError('Unknown review format')
        if not isinstance(review.get('unresolved'), list) or review['unresolved']:
            raise ValueError('Current-task unresolved facts/decisions must be explicitly empty for formal delivery')
        if review.get('task_sha256') != task_fingerprint(task): raise ValueError('Review belongs to a different task')
        if review.get('artifact_sha256') != artifact_fingerprint(artifacts): raise ValueError('Review belongs to different output')
        catalog = validate_catalog(root)
        if catalog['status'] != 'CATALOG_VALID': raise ValueError('Catalog invalid: ' + '; '.join(catalog['errors'][:5]))
        if review.get('catalog_sha256') != catalog['catalog_sha256']: raise ValueError('Catalog changed since consideration')
        plan = review.get('context_plan')
        if not isinstance(plan, dict): raise ValueError('Current context plan required')
        request = plan.get('request') or {}
        if task.get('intent_format'):
            if request.get('intent') != task: raise ValueError('Context plan omits or changes the intent')
        elif request.get('profile') != task.get('profile') or request.get('intent') is not None:
            raise ValueError('Text-task profile differs from its context plan')
        if not capture_root or not session_id: raise ValueError('Capture root and current session are required')
        checked = check_read_evidence(root, plan, review.get('read_receipt'), capture_root, session_id)
        if checked['status'] != 'SOURCE_EVIDENCE_VALID': raise ValueError('Full current source evidence required: ' + checked['status'])
        rows = review.get('consideration')
        if not isinstance(rows, list): raise ValueError('Domain consideration required')
        decisions_by_domain = {}
        for row in rows:
            domain = row.get('domain')
            if domain in decisions_by_domain: raise ValueError('Duplicate domain: ' + str(domain))
            if row.get('status') not in {'applicable', 'not_applicable'}: raise ValueError('Unresolved domain: ' + str(domain))
            reason = row.get('reason')
            if not isinstance(reason, str) or not reason.strip(): raise ValueError('Missing applicability reason: ' + str(domain))
            decisions_by_domain[domain] = row
        if set(decisions_by_domain) != set(catalog['domains']): raise ValueError('Consideration must account for every catalog domain')
        mandatory = {'workflow_governance'} | {FEATURE_DOMAINS[x] for x in plan.get('features', []) if x in FEATURE_DOMAINS}
        for domain in mandatory:
            if decisions_by_domain[domain]['status'] != 'applicable': raise ValueError('Intent feature cannot be dismissed: ' + domain)
        selected = {item['path'] for item in plan.get('files', [])}
        entries = catalog['entries']
        for domain, row in decisions_by_domain.items():
            if row['status'] == 'applicable' and not any(domain in entries.get(path, {}).get('domains', []) for path in selected):
                raise ValueError('Applicable domain has no selected source: ' + domain)
        requirements = [row['requirement_id'] for row in plan.get('coverage', [])]
        if not requirements:
            requirements = [row['id'] for row in task.get('requirements', [])]
        expected = set(requirements)
        if len(expected) != len(requirements): raise ValueError('Ambiguous duplicate requirement identifier')
        if not expected: raise ValueError('No explicit task requirements to review')
        scopes = _requirement_shots(task, expected)
        bodies = _prompt_bodies(artifacts['prompt_packages']) if 'prompt_packages' in artifacts else None
        shared, by_shot = _task_passages(task)
        covered = set()
        judgement = review.get('decisions')
        if not isinstance(judgement, list) or not judgement: raise ValueError('Decision-to-source-to-output evidence required')
        for decision in judgement:
            ids = decision.get('requirement_ids')
            if not isinstance(ids, list) or not ids or any(x not in expected for x in ids): raise ValueError('Unknown/missing decision requirement')
            rationale = decision.get('rationale')
            if not isinstance(rationale, str) or not rationale.strip(): raise ValueError('Decision rationale missing')
            targets = set().union(*(scopes.get(key, set()) for key in ids))
            _check_task_quotes(decision.get('task_evidence'), rationale, targets, shared, by_shot)
            sources = decision.get('source_evidence')
            if not isinstance(sources, list) or not sources: raise ValueError('A decision needs source evidence')
            for source in sources:
                path, quote = source.get('path'), source.get('quote')
                if path not in selected or not isinstance(quote, str) or not quote.strip(): raise ValueError('Source was not selected/read or has no excerpt')
                if quote not in (root / path).read_text(encoding='utf-8'): raise ValueError('Source excerpt is not in current original text')
            applied = decision.get('applied_to')
            if not isinstance(applied, list) or not applied: raise ValueError('A decision needs actual output evidence')
            matched = set()
            for location in applied:
                name, text = location.get('artifact'), location.get('text')
                if name not in artifacts or not isinstance(text, str) or not text.strip(): raise ValueError('Output location/text is missing')
                if name == 'prompt_packages':
                    hits = {shot for shot, values in bodies.items() if any(text in value for value in values)}
                    if not hits: raise ValueError('Claimed application is absent from prompt package blocks')
                    matched.update(hits)
                    continue
                actual = artifacts[name].decode('utf-8') if isinstance(artifacts[name], bytes) else str(artifacts[name])
                if text not in actual: raise ValueError('Claimed application is absent from actual output')
            if targets - matched:
                raise ValueError('Missing prompt body evidence for shot(s): ' + ', '.join(sorted(targets - matched)))
            covered.update(ids)
        if covered != expected: raise ValueError('Some task requirements have no decision evidence: ' + ', '.join(sorted(expected - covered)))
        result.update(status='REVIEW_EVIDENCE_VALID', delivery_ready=True, source_evidence_status=checked['status'], decision_count=len(judgement))
    except (ValueError, OSError, KeyError, TypeError, AttributeError) as exc:
        result['status'] = 'REVIEW_REJECTED'
        failures.append(str(exc))
    return result

def main():
    parser = argparse.ArgumentParser(description='Review a current text/plan artifact; no generation or quality approval')
    parser.add_argument('--task', required=True)
    parser.add_argument('--artifact', required=True)
    parser.add_argument('--review', required=True)
    parser.add_argument('--capture-root', required=True)
    parser.add_argument('--session', required=True)
    parser.add_argument('--out')
    args = parser.parse_args()
    report = None
    try:
        if args.out:
            output = Path(args.out)
            for source in map(Path, (args.task, args.review, args.artifact)):
                if output.resolve() == source.resolve() or (output.exists() and source.exists() and output.samefile(source)):
                    raise ValueError('--out conflicts with input: ' + str(source))
            report = output
        task = json.loads(Path(args.task).read_text(encoding='utf-8-sig'), object_pairs_hook=_no_duplicate_pairs)
        review = json.loads(Path(args.review).read_text(encoding='utf-8-sig'), object_pairs_hook=_no_duplicate_pairs)
        path = Path(args.artifact)
        result = evaluate_delivery_review(Path(__file__).resolve().parents[1], task, {path.name: path.read_text(encoding='utf-8')}, review, capture_root=args.capture_root, session_id=args.session)
    except (OSError, ValueError) as exc:
        result = {'status': 'REVIEW_REJECTED', 'delivery_ready': False, 'failures': [str(exc)], 'generation_authorized': False}
    text = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if report: report.write_text(text, encoding='utf-8')
    print(text, end='')
    return 0 if result['delivery_ready'] else 1

if __name__ == '__main__':
    raise SystemExit(main())
