import copy

from jsonschema import Draft7Validator

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def normalize_ids(obj, field):
    """Stable deduplication ONLY for evidence ID arrays. No fact/evidence replacement."""
    out = copy.deepcopy(obj)
    stats = {'arrays_changed': 0, 'duplicates_removed': 0}

    def visit(v):
        if isinstance(v, dict):
            for k, val in v.items():
                if k == field and isinstance(val, list):
                    check(all((isinstance(i, str) for i in val)), 'Invalid evidence ID type')
                    unique = list(dict.fromkeys(val))
                    if len(unique) != len(val):
                        stats['arrays_changed'] += 1
                        stats['duplicates_removed'] += len(val) - len(unique)
                        v[k] = unique
                else:
                    visit(val)
        elif isinstance(v, list):
            for x in v:
                visit(x)
    visit(out)
    return (out, stats)

def allow_repeated_ids(schema, field):
    out = copy.deepcopy(schema)
    modified = set()

    def visit(v):
        if isinstance(v, dict):
            for k, val in v.items():
                if k == field and isinstance(val, dict) and (val.get('type') == 'array'):
                    if id(val) not in modified:
                        check(val.get('uniqueItems') is True, 'Unexpected frozen schema')
                        val['uniqueItems'] = False
                        modified.add(id(val))
                else:
                    visit(val)
        elif isinstance(v, list):
            for val in v:
                visit(val)
    visit(out)
    Draft7Validator.check_schema(out)
    return out

def patch_profile_context(ctx, prior, cid, meta):
    r4 = ctx['r4']
    old_schema = r4['plan_schema']
    old_validate = r4['validate_plan']
    old_cs = r4['coverage_schema']
    old_cv = r4['validate_coverage']

    def plan_schema(e, parents, cat):
        return allow_repeated_ids(old_schema(e, parents, cat), 'source_evidence_ids')

    def validate_plan(obj, parents, cat):
        clean, stats = normalize_ids(obj, 'source_evidence_ids')
        meta['duplicate_source_ids_removed'] += stats['duplicates_removed']
        return old_validate(clean, parents, cat)

    def coverage_schema(e, ledger, cat):
        return allow_repeated_ids(old_cs(e, ledger, cat), 'candidate_evidence_ids')

    def validate_coverage(obj, ledger, cat, text):
        clean, stats = normalize_ids(obj, 'candidate_evidence_ids')
        meta['duplicate_candidate_ids_removed'] += stats['duplicates_removed']
        return old_cv(clean, ledger, cat, text)
    r4_local = dict(r4)
    r4_local.update(plan_schema=plan_schema, validate_plan=validate_plan, coverage_schema=coverage_schema, validate_coverage=validate_coverage)
    import types
    original_coverage = r4['review_coverage']
    g = dict(original_coverage.__globals__)
    g.update(coverage_schema=coverage_schema, validate_coverage=validate_coverage)
    r4_local['review_coverage'] = types.FunctionType(original_coverage.__code__, g, original_coverage.__name__, original_coverage.__defaults__, original_coverage.__closure__)
    result = dict(ctx, r4=r4_local)
    return result
