import copy, json

from jsonschema import Draft7Validator

LANG = 'en-US'

MODEL = 'qwen3.8:27b'

DIGEST = 'aaee06c39dcf2437cde036998d960e1fc1494b8191be7cc9657d01e509097813'

OPTIONS = {'temperature': 0, 'seed': 42, 'num_ctx': 32768, 'num_predict': 8192}

BASE = 'http://127.0.0.1:11434'

K = 5

BATCH = 20

COMPLETE = 'RAG_E06_CASE_COMPLETE'

FAILED = 'RAG_E06_CASE_FAILED_OR_PARTIAL'

def check(ok, msg):
    if not ok:
        raise ValueError(msg)

def call(session, doc, key, system, payload, schema, validator):
    Draft7Validator.check_schema(schema)
    req = {'model': MODEL, 'system': system, 'prompt': json.dumps(payload, ensure_ascii=False), 'format': schema, 'options': OPTIONS, 'stream': False, 'think': False, 'keep_alive': 0}
    for attempt in range(2):
        q = dict(req)
        if attempt:
            q['system'] += '\nPrevious response failed structural validation. Return the complete requested JSON; use exact source substrings, no ellipses, no invented references.'
        log = {'stage': key, 'attempt': attempt + 1, 'request': q}
        doc['generation_log'].append(log)
        doc['generation_requests'] += 1
        res = session.post(BASE + '/api/generate', json=q, timeout=(15, 1800))
        res.raise_for_status()
        raw = res.json()
        log['response'] = raw
        try:
            check(raw.get('model') == MODEL and raw.get('done') is True and (raw.get('done_reason') == 'stop'), 'Incomplete generation')
            obj = json.loads(raw['response'])
            Draft7Validator(schema).validate(obj)
            result = validator(obj)
            log['validated'] = True
            return result
        except Exception as e:
            log['validated'] = False
            log['validation_error'] = str(e)[:3000]
            print('VALIDATION:', key, 'ATTEMPT', attempt + 1, str(e)[:200], flush=True)
            if attempt:
                raise

TEXT_SCHEMA = {'type': 'object', 'properties': {'text': {'type': 'string', 'minLength': 1}}, 'required': ['text'], 'additionalProperties': False}

def validate_references(obj, src, groups, batch, idx, old, mods):
    adjusted = copy.deepcopy(obj)
    repairs = {}
    gi = {g['group_id']: g for g in groups}
    for d in adjusted['decisions']:
        aid = d['association_id']
        check(aid in batch, 'Unexpected association ID')
        g = gi[idx[aid]['group_id']]
        ref = d['reference']
        if ref and ref not in g['text']:
            expanded, fragments = mods['e04r2']['expand_evidence'](ref, g['text'])
            repairs[aid] = {'original_model_reference': ref, 'reconstructed_reference': expanded, 'fragment_spans_relative_to_group': fragments, 'semantic_status_changed': False}
            d['reference'] = expanded
    ds = mods['e05']['validate'](adjusted, src, groups, batch, idx, old)
    for d in ds:
        if d['association_id'] in repairs:
            d['reference_repair'] = repairs[d['association_id']]
    return ds
