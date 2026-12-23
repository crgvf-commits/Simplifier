import hashlib, re

import numpy as np

MODEL = 'embeddinggemma:300m'

BASE = 'http://127.0.0.1:11434'

K = 5

def require(ok, message):
    if not ok:
        raise ValueError(message)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def text_sha(text):
    return sha(text.encode('utf-8'))

def segments(source, core):
    units = core['segment'](source)
    require(bool(units), 'Empty source')
    cursor = 0
    pieces = []
    gaps = []
    for u in units:
        a, b = (u['start'], u['end'])
        require(cursor <= a < b <= len(source) and source[a:b] == u['text'], 'Invalid source span')
        gap = source[cursor:a]
        require(not gap or gap.isspace(), 'Non-whitespace gap')
        gaps.append({'start': cursor, 'end': a, 'text': gap})
        pieces.extend((gap, u['text']))
        cursor = b
    gap = source[cursor:]
    require(not gap or gap.isspace(), 'Non-whitespace tail')
    gaps.append({'start': cursor, 'end': len(source), 'text': gap})
    pieces.append(gap)
    require(''.join(pieces) == source, 'Exact reconstruction failed')
    return (units, gaps, [[u['id'] for u in block] for block in core['blocks'](units)])

DASH = '[\\s\\-\\u2010\\u2011\\u2012\\u2013\\u2014]+'

SPLIT = re.compile(DASH)

def build_matchers(retriever, lang):
    out = []
    for cid, concept in retriever.original.items():
        rec = concept['records'][lang]
        for field in ('term', 'acronym_or_id'):
            value = rec[field]
            if not isinstance(value, str) or not value.strip() or (not any((c.isalnum() for c in value))):
                continue
            out.append((cid, field, value, 'literal_case_insensitive', re.compile('(?<!\\w)' + re.escape(value.strip()) + '(?!\\w)', re.I)))
            tokens = SPLIT.split(value.strip())
            if len(tokens) > 1 and all((t.isalnum() for t in tokens)):
                out.append((cid, field, value, 'hyphen_space_variant', re.compile('(?<!\\w)' + DASH.join(map(re.escape, tokens)) + '(?!\\w)', re.I)))
            if lang == 'en-US' and value.isalpha() and (len(value) >= 5) and (value.islower() or value.istitle()):
                if not value.casefold().endswith(('s', 'x', 'z', 'ch', 'sh', 'y')):
                    out.append((cid, field, value, 'english_plural_s_candidate', re.compile('(?<!\\w)' + re.escape(value) + 's(?!\\w)', re.I)))
    return out

def matches(text, start, matchers):
    found = {}
    for cid, field, value, channel, pat in matchers:
        for m in pat.finditer(text):
            if channel == 'hyphen_space_variant' and m.group().casefold() == value.strip().casefold():
                continue
            item = {'field': field, 'glossary_value': value, 'channel': channel, 'start': start + m.start(), 'end': start + m.end(), 'text': m.group()}
            found.setdefault(cid, []).append(item)
    return found

def local_candidates(retriever, matchers, unit, vector, lang):
    literal = matches(unit['text'], unit['start'], matchers)
    original = retriever.retrieve(unit['text'], vector, lang, lang, 'strategic', k=K, include_complement=False)
    sem = {x['concept_id']: x for x in original['semantic_top_k']}
    exact = {c['concept_id']: c['literal_matches'] for c in original['candidates'] if c['literal_matches']}
    return [{'concept_id': cid, 'status': 'candidate_not_contextually_confirmed', 'lexical_occurrences': literal.get(cid, []), 'baseline_literal_matches': exact.get(cid, []), 'vector': sem.get(cid)} for cid in sorted(set(literal) | set(sem) | set(exact))]

def consolidate(report, retriever, unit, cs):
    for c in cs:
        cid = c['concept_id']
        entry = report['concepts'].setdefault(cid, {'concept_id': cid, 'knowledge': retriever.original[cid], 'occurrences': []})
        entry['occurrences'].append({'unit_id': unit['id'], 'lexical_occurrences': c['lexical_occurrences'], 'baseline_literal_matches': c['baseline_literal_matches'], 'vector': c['vector']})

def embed(session, text, report):
    report['embedding_requests'] += 1
    req = {'model': MODEL, 'input': [text], 'truncate': False, 'keep_alive': '5m'}
    res = session.post(BASE + '/api/embed', json=req, timeout=(15, 600))
    res.raise_for_status()
    d = res.json()
    require(d.get('model') == MODEL and len(d['embeddings']) == 1, 'Unexpected embedding response')
    v = np.asarray(d['embeddings'][0], dtype=np.float32)
    require(v.shape == (768,) and np.isfinite(v).all() and (np.linalg.norm(v) > 0), 'Invalid embedding')
    return (v, {'input_sha256': text_sha(text), 'model': MODEL, 'prompt_eval_count': d.get('prompt_eval_count'), 'total_duration': d.get('total_duration'), 'vector_sha256_float32_le': sha(v.astype('<f4').tobytes())})
