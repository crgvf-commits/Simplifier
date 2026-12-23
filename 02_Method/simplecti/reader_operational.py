import hashlib, re

from jsonschema import Draft7Validator

PROFILE = 'operational'

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def tsha(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()

def catalogue(text, know, inv):
    excerpts = [text]
    excerpts += [s.strip() for s in re.split('(?<=[.!?])\\s+(?=[A-Z])', text)]
    excerpts += [s.strip() for s in re.split('(?<=[,;:])\\s+', text)]
    excerpts += [v['source_excerpt'] for v in inv.values() if v['source_excerpt'] in text]
    for c in know:
        excerpts += [r['reference'] for r in c['source_references'] if r['reference'] in text]
    cat = list(dict.fromkeys((s for s in excerpts if s.strip())))
    check(cat and all((x in text for x in cat)), 'Invalid literal catalogue')
    return cat

def schema_body(e, body, text, inv):
    cat = catalogue(text, body['confirmed_glossary_for_pilot'], inv)
    schema = e.scoring_schema(body['confirmed_glossary_for_pilot'])
    for fam in schema['properties'].values():
        for item in fam['properties'].values():
            item['properties']['excerpts'] = {'type': 'array', 'items': {'type': 'string', 'enum': cat}, 'uniqueItems': True}
    Draft7Validator.check_schema(schema)
    return (schema, {**body, 'candidate_text': text, 'evidence_catalogue': cat})

def identity_gate(src, text):
    check(text == src, 'Identity gate requires exact source equality')
    return {'critical_gate_passed': True, 'basis': 'exact source identity; same language', 'source_sha256': tsha(src), 'diagnostic_only': True}

def assess(e, r1, s, d, prefix, body, inv, text, identity=False):
    a = {'text': text, 'text_sha256': tsha(text), 'status': 'ASSESSMENT_INVALID'}
    try:
        if identity:
            a['semantic_diagnostic'] = identity_gate(body['original'], text)
        else:
            a['semantic_diagnostic'] = e.call(s, d, prefix + '/semantic_review', e.SEM_SYSTEM, {'original': body['original'], 'profile': body['profile'], 'inventory': inv, 'candidate_text': text}, e.semantic_schema(inv), lambda x: e.semantic_result(x, inv, body['profile'], text))
        schema, payload = schema_body(e, body, text, inv)
        critical = a['semantic_diagnostic']['critical_gate_passed']
        a['gradual_review'] = e.call(s, d, prefix + '/gradual_review', e.GRADE['PROMPT'] + r1.ADD, payload, schema, lambda x: {'raw_review': x, 'score_summary': e.GRADE['validate_review']({'format': schema}, x, text, 70, critical)})
        a['status'] = a['gradual_review']['score_summary']['status']
    except Exception as exc:
        a['error'] = type(exc).__name__ + ': ' + str(exc)
        print('ASSESSMENT INVALID:', prefix, a['error'][:200], flush=True)
    return a

def build_body(e, d, r, profile):
    check(profile == PROFILE, 'Wrong profile module')
    know = e.knowledge(d, r, profile)
    return {'original': d['source'], 'input_language': e.LANG, 'output_language': e.LANG, 'profile': profile, 'confirmed_glossary_for_pilot': know}

def prepare(e, session, state, glossary, inventory):
    """E08 default: preserve supported associations and individual guidance.
    Future profile-local applicability review belongs here, not in shared RAG.
    """
    body = build_body(e, state, glossary, PROFILE)
    return (body, inventory)
