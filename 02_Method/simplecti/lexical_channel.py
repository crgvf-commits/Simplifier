import copy

import re

import unicodedata

from collections import Counter

VERSION = 'SIMPLECTI_E08_R4_HYBRID_RAG_R1'

PROFILES = ('strategic', 'operational', 'tactical', 'technical')

def require(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def normalize_offsets(text, norm):
    """Reproduce R2 normalization and retain the raw source span for each character.
    For unsupported Unicode composition, fail closed rather than invent offsets.
    """
    chars = []
    loc = []
    i = 0
    while i < len(text):
        j = i + 1
        while j < len(text) and unicodedata.combining(text[j]):
            j += 1
        chunk = unicodedata.normalize('NFKC', text[i:j]).casefold().replace('’', "'")
        for c in chunk:
            chars.append(c)
            loc.append((i, j))
        i = j
    s = ''.join(chars)
    s = re.sub('(?<=\\w)[\\-\\u2010\\u2011\\u2012\\u2013\\u2014](?=\\w)', ' ', s)
    out = []
    mapping = []
    for m in re.finditer('\\S+|\\s+', s):
        if m.group().isspace():
            if out:
                out.append(' ')
                mapping.append((loc[m.start()][0], loc[m.end() - 1][1]))
        else:
            out.extend(m.group())
            mapping.extend(loc[m.start():m.end()])
    if out and out[-1] == ' ':
        out.pop()
        mapping.pop()
    canonical = ''.join(out)
    require(canonical == norm(text) and len(canonical) == len(mapping), 'Normalization/offset mismatch')
    return (canonical, mapping)

def key_matches(unit, source, index, lang, norm):
    canonical, off = normalize_offsets(unit['text'], norm)
    hits = []
    seen = set()
    for normalized, k in index[lang].items():
        require(normalized == norm(k['key']), 'Noncanonical key')
        for m in re.finditer('(?<!\\w)' + re.escape(normalized) + '(?!\\w)', canonical):
            a = off[m.start()][0] + unit['start']
            b = off[m.end() - 1][1] + unit['start']
            raw = source[a:b]
            if norm(raw) != normalized:
                continue
            require(unit['start'] <= a < b <= unit['end'], 'Key span outside source unit')
            ident = (k['concept_id'], a, b, normalized)
            if ident in seen:
                continue
            seen.add(ident)
            hits.append({'concept_id': k['concept_id'], 'key_id': k['key_id'], 'key': k['key'], 'channel': k['channel'], 'relation': k.get('relation'), 'normalized': normalized, 'text': raw, 'start': a, 'end': b, 'negative_or_absence_cue': k.get('relation') == 'negative_form', 'candidate_only': True})
    return sorted(hits, key=lambda h: (h['start'], h['end'], h['concept_id'], h['key_id']))

def append_key_channel(e, mods, r, d, index, norm, session):
    """Append new anchored associations and use exactly the E07/E05 reviewer.
    The existing live candidate and decision lists remain prefixes, unchanged.
    """
    require(d['status'] == e.COMPLETE, 'Base RAG not complete')
    src = d['source']
    lang = d['input_language']
    base_ids = set(d['candidate_concept_ids'])
    base_supported = set(d['supported_concept_ids'])
    old_units = [{k: copy.deepcopy(u[k]) for k in ('groups', 'associations', 'decisions')} for u in d['units']]
    added = []
    matches = []
    for ui, p in enumerate(d['units']):
        u = p['unit']
        hits = key_matches(u, src, index, lang, norm)
        if not hits:
            continue
        ctx = {'input_language': lang, 'preceding_unit': d['units'][ui - 1]['unit']['text'] if ui else '', 'target_unit': u['text'], 'following_unit': d['units'][ui + 1]['unit']['text'] if ui + 1 < len(d['units']) else ''}
        idx = {}
        old = {}
        groups = []
        for n, h in enumerate(hits, 1):
            c = h['concept_id']
            aid = f"{u['id']}-K{n:03d}"
            gid = f'KEY{n:03d}'
            require(not any((a['association_id'] == aid for a in p['associations'])), 'Duplicate association ID')
            require(not any((g['group_id'] == gid for g in p['groups'])), 'Duplicate group ID')
            rec = r.original[c]['records'][lang]
            d['concepts'].setdefault(c, {'term': rec['term'], 'definition': rec['definition'], 'plain_language': rec['plain_language'], 'guidance': rec['guidance']['strategic']})
            candidate = {'concept_id': c, 'status': 'candidate_not_contextually_confirmed', 'lexical_occurrences': [{'field': 'internal_glossary_key', 'glossary_value': h['key'], 'channel': h['channel'], 'start': h['start'], 'end': h['end'], 'text': h['text']}], 'baseline_literal_matches': [], 'vector': None, 'key_evidence': h}
            group = {'group_id': gid, 'text': h['text'], 'source_spans': [{'start': h['start'], 'end': h['end']}], 'candidates': [candidate], 'retrieval_channel': 'internal_glossary_key'}
            g = {k: group[k] for k in ('group_id', 'text', 'source_spans')}
            g['association_ids'] = [aid]
            a = {'association_id': aid, 'concept_id': c, 'group_id': gid, 'channel': 'internal_glossary_key', 'retrieval_evidence': candidate}
            idx[aid] = a
            old[aid] = {'status': 'not_evaluated'}
            groups.append(g)
            p['groups'].append(group)
            p['associations'].append(a)
            matches.append({**h, 'unit_id': u['id'], 'association_id': aid, 'previously_retrieved': c in base_ids})
        ids = list(idx)
        d['current_stage'] = 'internal_key_semantic_reference_assessment'
        for i in range(0, len(ids), e.BATCH):
            batch = ids[i:i + e.BATCH]
            bset = set(batch)
            gsub = [g for g in groups if bset.intersection(g['association_ids'])]
            cids = {idx[a]['concept_id'] for a in batch}
            payload = {'context': ctx, 'concepts': {c: {k: d['concepts'][c][k] for k in ('term', 'definition')} for c in sorted(cids)}, 'groups': [{'group_id': g['group_id'], 'text': g['text'], 'candidates': [{'association_id': a, 'concept_id': idx[a]['concept_id']} for a in g['association_ids']]} for g in gsub]}
            ds = e.recover_batch(session, d, f"{u['id']}/internal_keys/references/{i // e.BATCH + 1}", payload, src, gsub, batch, idx, old, mods)
            require(len(ds) == len(batch), 'Incomplete key semantic decisions')
            for q in ds:
                q.pop('prior_status')
                q['status'] = q['proposed_status']
                p['decisions'].append(q)
                added.append(q)
                h = q['retrieval_evidence']['key_evidence']
                if q['reference']:
                    require(all((h['start'] <= s['start'] < s['end'] <= h['end'] and src[s['start']:s['end']] == q['reference'] for s in q['reference_spans'])), 'Key review not anchored')
                print('KEY SEMANTIC:', q['concept_id'], '|', h['text'], '|', q['relation'], '|', q['status'], '|', q['reference'], flush=True)
    for u, old_u in zip(d['units'], old_units):
        for k, v in old_u.items():
            require(u[k][:len(v)] == v, 'Frozen prior ' + k + ' changed')
    all_decisions = [a for u in d['units'] for a in u['decisions']]
    require(len(all_decisions) == sum((len(u['associations']) for u in d['units'])), 'Association coverage mismatch')
    ids = {a['concept_id'] for u in d['units'] for a in u['associations']}
    supported = {a['concept_id'] for a in all_decisions if a['status'] == 'supported'}
    require(base_ids <= ids and base_supported <= supported, 'Baseline candidate/confirmation lost')
    d['candidate_concept_ids'] = sorted(ids)
    d['supported_concept_ids'] = sorted(supported)
    d['uncertain_concept_ids'] = sorted({a['concept_id'] for a in all_decisions if a['status'] == 'uncertain'})
    d['association_counts'] = dict(Counter((a['status'] for a in all_decisions)))
    d['current_stage'] = 'internal_key_review_complete'
    return {'key_matches': matches, 'decisions': added, 'key_association_status_counts': dict(Counter((a['status'] for a in added))), 'new_candidate_ids': sorted(ids - base_ids), 'new_supported_ids': sorted(supported - base_supported), 'candidate_occurrences': len(matches), 'prior_associations_and_decisions_preserved': True}
