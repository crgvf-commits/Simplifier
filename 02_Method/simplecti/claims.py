import re

DIMENSIONS = ('entity_product_version_scope', 'actor_identity_origin_affiliation', 'access_status', 'action_mechanism', 'conditions_causal_relations', 'impacts_scope_extent', 'modality_time', 'other_facts')

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def segment(text):
    bounds = [m for m in re.finditer('(?<=[.!?])\\s+(?=[A-Z])', text)]
    start = 0
    sentences = {}
    for m in bounds:
        end = m.start()
        if end > start:
            sentences[f'S{len(sentences) + 1:03d}'] = {'text': text[start:end], 'start': start, 'end': end}
        start = m.end()
    if start < len(text):
        sentences[f'S{len(sentences) + 1:03d}'] = {'text': text[start:], 'start': start, 'end': len(text)}
    check(sentences, 'No candidate sentences')
    return sentences

def dimension_schema(e):
    item = e.obj({'relation': {'enum': ['entailed', 'not_entailed', 'contradicted', 'uncertain', 'not_applicable']}, 'candidate_excerpt': {'type': 'string'}, 'source_excerpt_1': {'type': 'string'}, 'source_excerpt_2': {'type': 'string'}, 'reason': e.STR})
    return e.obj({'dimensions': e.obj({k: item for k in DIMENSIONS})})

def dimension_validate(obj, source, sentence, sid):
    check(set(obj['dimensions']) == set(DIMENSIONS), 'Incomplete fixed checklist')
    rows = {}
    for k, v in obj['dimensions'].items():
        check(v['reason'].strip(), 'Empty grounding reason')
        excerpts = [v['source_excerpt_1'], v['source_excerpt_2']]
        evidence = list(dict.fromkeys((q for q in excerpts if q)))
        check(all((q.strip() and q in source for q in evidence)), 'Ungrounded source excerpt')
        if v['relation'] == 'not_applicable':
            check(not v['candidate_excerpt'] and (not evidence), 'Not-applicable dimension has excerpts')
            continue
        check(v['candidate_excerpt'].strip() and v['candidate_excerpt'] in sentence, 'Ungrounded candidate excerpt')
        check(v['relation'] != 'entailed' or bool(evidence), 'Entailment lacks source evidence')
        rows[k] = {'dimension': k, 'sentence_id': sid, 'excerpt': v['candidate_excerpt'], 'claim': v['candidate_excerpt'], 'relation': v['relation'], 'source_evidence': evidence, 'reason': v['reason']}
    check(bool(rows), 'No applicable dimension for factual candidate sentence')
    return {'all_dimensions': obj['dimensions'], 'applicable': rows}

ID_CHECK_SYSTEM = 'Assess ONLY the target candidate sentence against the original source using the same eight factual dimensions. Candidate context resolves references, but the original alone establishes case facts. Do not grade style, generate claims, or rewrite the text. Check every factual assertion and qualifier expressed in the target sentence. Mark not_applicable if a dimension has no relevant claim.\nSeparate actor origin or affiliation from authentication/access status. Treat product/version scope, conditions, actions, causes, extent of effects, and possibility versus actual events independently. An assertion is entailed only when supported without unstated assumptions; plausible additions are not_entailed; contradictions are contradicted; genuinely ambiguous assertions are uncertain. Faithful paraphrase is allowed. Do not equate access status with actor origin, or access with a greater extent of control unless the source supports that extent. Do not penalize appropriate omission of a noncritical detail, but do not infer additional rights, impacts, mechanisms, or occurrence.\nEvidence is provided as catalogues of literal excerpts. Return ONLY IDs from the candidate and source catalogues, never quotes or invented fragments. Choose the narrowest available relevant evidence; full sentences can be selected when necessary. If any claim in a dimension lacks source support choose the offending candidate evidence ID and explain the exact unsupported wording in the reason. An entailed dimension must have at least one supporting source ID. A not_applicable dimension must use NONE for every evidence ID. Use NONE for the second source ID when not needed. A missing factual source may use NONE for both source IDs on a non-entailed judgment; nearest source excerpts may be selected if informative. Keep each reason concise. Return only the fixed JSON object.'

def catalogue(text, prefix):
    values = []
    for sent in segment(text).values():
        v = sent['text']
        values.append(v)
        values += [m.group().strip() for m in re.finditer('[^,;:]+', v) if m.group().strip()]
    return {f'{prefix}{i:03d}': v for i, v in enumerate(dict.fromkeys(values), 1)}

def id_schema(e, source_cat, candidate_cat):
    item = e.obj({'relation': {'enum': ['entailed', 'not_entailed', 'contradicted', 'uncertain', 'not_applicable']}, 'candidate_evidence_id': {'enum': ['NONE', *candidate_cat]}, 'source_evidence_id_1': {'enum': ['NONE', *source_cat]}, 'source_evidence_id_2': {'enum': ['NONE', *source_cat]}, 'reason': e.STR})
    return e.obj({'dimensions': e.obj({k: item for k in DIMENSIONS})})

def id_validate(obj, source_cat, candidate_cat, source, sentence, sid):
    check(set(obj['dimensions']) == set(DIMENSIONS), 'Incomplete fixed checklist')
    resolved = {'dimensions': {}}
    for k, v in obj['dimensions'].items():
        cid = v['candidate_evidence_id']
        a = v['source_evidence_id_1']
        b = v['source_evidence_id_2']
        check(cid == 'NONE' or cid in candidate_cat, 'Candidate ID not in catalogue')
        check(all((q == 'NONE' or q in source_cat for q in (a, b))), 'Source ID not in catalogue')
        resolved['dimensions'][k] = {'relation': v['relation'], 'candidate_excerpt': candidate_cat.get(cid, ''), 'source_excerpt_1': source_cat.get(a, ''), 'source_excerpt_2': source_cat.get(b, ''), 'reason': v['reason']}
    return dimension_validate(resolved, source, sentence, sid)
