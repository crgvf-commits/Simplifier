import copy, types

def private_inputs(common, r, profile, lang):
    state = {k: copy.deepcopy(common[k]) for k in ('cve_id', 'source', 'source_sha256', 'units', 'concepts', 'supported_concept_ids', 'uncertain_concept_ids', 'candidate_concept_ids')}
    for rec in state['concepts'].values():
        rec['guidance_by_profile'] = {profile: rec['guidance_by_profile'][profile]}
    state.update(generation_log=[], generation_requests=0, embedding_requests=0, cti_generation_stages=0, errors=[], current_stage=profile)
    records = {}
    for c in state['candidate_concept_ids']:
        rec = r.original[c]['records'][lang]
        records[c] = {'records': {lang: {**{k: copy.deepcopy(rec[k]) for k in ('term', 'definition', 'plain_language')}, 'guidance': {profile: copy.deepcopy(rec['guidance'][profile])}}}}
    return (state, types.SimpleNamespace(original=records), copy.deepcopy(common['semantic_inventory']))
