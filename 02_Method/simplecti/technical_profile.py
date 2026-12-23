import random, json

from pathlib import Path

PROFILE = 'technical'

FAMILIES = ('conceptual_sufficiency', 'glossary_application', 'quality')

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def read(p):
    return json.loads(Path(p).read_bytes())

def scores(a):
    s = (a or {}).get('gradual_review', {}).get('score_summary') or {}
    return {k: s.get('families', {}).get(k, {}).get('percentage') for k in FAMILIES}

def valid_assessment(a):
    return bool(a and a.get('status') not in ('ASSESSMENT_INVALID', 'PENDING_DIAGNOSTIC') and a.get('gradual_review', {}).get('score_summary'))

def run_profile(root, ctx, hybrid, archive, r, session, save):
    r4, r33, r32, r2, runner, dispatcher = (ctx[k] for k in ('r4', 'r33', 'r32', 'r2', 'runner', 'dispatcher'))
    common = verify_hybrid(hybrid)
    finger = runner['fingerprint'](common)
    source = common['source']
    e, r1 = dispatcher.runtime(root, None)
    module = dispatcher.load(root / 'reader_technical.py', 'frozen_technical_r4_batch')
    state, glossary, inv = dispatcher.private_inputs(common, r, PROFILE, e.LANG)
    count = runner['ProgressSession'](session, archive['cve_id'] + ' TECHNICAL R4')
    check(module.PROFILE == PROFILE and PROFILE == 'technical', 'Module belongs to another profile.')
    body, inv = module.prepare(e, count, state, glossary, inv)
    know = body['confirmed_glossary_for_pilot']
    check(know == hybrid['confirmed_glossary_delivery'][PROFILE] and {k['concept_id'] for k in know} == set(common['supported_concept_ids']), 'Glossary delivery mismatch')
    check(body['profile'] == PROFILE and body['original'] == source, 'Profile inputs do not match.')
    check(all((set(x['guidance_by_profile']) == {PROFILE} for x in state['concepts'].values())), 'Guidance belongs to a different profile.')
    for k in know:
        rec = r.original[k['concept_id']]['records'][e.LANG]
        check(all((k[f] == rec[f] for f in ('term', 'definition', 'plain_language'))) and k['guidance'] == rec['guidance'][PROFILE], 'Glossary record mismatch')
    profinv = r4['inventory_for_profile'](inv)
    parents = r4['critical_inventory'](profinv, source)
    cat = r4['source_catalogue'](r33, r32, source, profinv)
    result = {'original_assessment': None, 'source_inventory': profinv, 'ledger': None, 'attempts': [], 'pair': None, 'selected': None, 'selected_assessment': None, 'profile_state': state, 'negative_control_scope': 'no control example in technical generation'}

    def checkpoint(label):
        check(runner['fingerprint'](common) == finger and (not state['embedding_requests']) and (not count.counts.get('embed', 0)), 'Shared state or embedding changed')
        check(all((l['stage'].startswith(PROFILE + '/') for l in state['generation_log'])) and state['generation_requests'] == count.counts.get('generate', 0), 'Profile isolation/request count failure')
        result['profile_generation_requests'] = state['generation_requests']
        save(result, label)

    def choose(route, reason, text=None, assessment=None):
        result['selected'] = {'route': route, 'reason': reason, 'text': text}
        result['selected_assessment'] = assessment
        checkpoint('SELECTION')
        return result
    checkpoint('START')
    print('STAGE: ORIGINAL UNDER SAME RETRIEVED GLOSSARY | CONFIRMED CONCEPTS:', len(know), flush=True)
    orig = module.assess(e, r1, count, state, PROFILE + '/original', body, inv, source, True)
    result['original_assessment'] = orig
    checkpoint('ORIGINAL')
    if not know:
        result['preserved_original_text'] = source
    if not valid_assessment(orig):
        return choose('PENDING', 'Original preserved as reference; assessment invalid or uncertain; no approved output.')
    if not know:
        result['preserved_original_text'] = source
        if r2['accepted'](orig):
            return choose('PRESERVE_NO_CONCEPTS', 'No contextually confirmed glossary concepts; original preserved without glossary-driven generation.', source, orig)
        return choose('PENDING', 'No confirmed concepts; original retained as reference but failed frozen acceptance gate.')
    print('STAGE: SOURCE-DERIVED CRITICAL OBLIGATIONS', list(parents), flush=True)
    ledger = e.call(count, state, PROFILE + '/source_ledger', r4['PLAN_SYSTEM'], {'original_source': source, 'profile': PROFILE, 'critical_source_parents': parents, 'source_evidence_catalogue': cat}, r4['plan_schema'](e, parents, cat), lambda x: r4['validate_plan'](x, parents, cat))
    result['ledger'] = ledger
    checkpoint('LEDGER')
    for k, v in ledger['obligations'].items():
        print(k, '|', v['meaning'], flush=True)
    payload = {**body, 'source_inventory_for_profile': profinv, 'global_semantic_preservation_ledger': ledger}
    for i in (1, 2):
        a = {'attempt': i, 'text': None, 'coverage': None, 'grounding': None, 'assessment': None}
        result['attempts'].append(a)
        if i == 1:
            system = r4['GEN_SYSTEM']
            request = payload
            print('STAGE: GLOBAL ALTERNATIVE', flush=True)
        else:
            previous = result['attempts'][-2]
            system = r4['GEN_SYSTEM'] + '\n' + r4['REPAIR_ADD']
            request = {**payload, 'prior_draft': previous['text'], 'fidelity_feedback': r4['repair_feedback'](previous)}
            print('STAGE: SINGLE WHOLE-DOCUMENT REPAIR', flush=True)

        def val(v):
            t = v['text']
            check(t.strip() and t == t.strip(), 'Empty/untrimmed candidate')
            return t
        text = e.call(count, state, PROFILE + f'/attempt_{i}/generation', system, request, e.E06['TEXT_SCHEMA'], val)
        a['text'] = text
        print('CANDIDATE:', text, flush=True)
        checkpoint(f'ATTEMPT_{i}_GENERATION')
        if text == source:
            a.update(coverage={'coverage_passed': True, 'basis': 'exact source identity'}, grounding={'grounding_passed': True, 'basis': 'exact source identity'}, assessment=orig)
        else:
            a['coverage'] = r4['review_coverage'](r32, e, count, state, f'attempt_{i}', source, text, ledger)
            checkpoint(f'ATTEMPT_{i}_COVERAGE')
            if a['coverage']['coverage_passed']:
                a['grounding'] = r33['contextual_audit'](r32, e, count, state, source, text)
                checkpoint(f'ATTEMPT_{i}_GROUNDING')
                if a['grounding']['grounding_passed']:
                    a['assessment'] = module.assess(e, r1, count, state, PROFILE + f'/attempt_{i}/assessment', body, inv, text, False)
                    checkpoint(f'ATTEMPT_{i}_ASSESSMENT')
                    print('SCORES:', scores(a['assessment']), '| SEMANTIC:', a['assessment'].get('semantic_diagnostic', {}).get('critical_gate_passed'), flush=True)
        if (a.get('assessment') or {}).get('status') == 'ASSESSMENT_INVALID' or r4['fidelity_passed'](a) or (not r4['requires_repair'](a)):
            break
    final = result['attempts'][-1]
    a = final.get('assessment')
    text = final['text']
    result['final_candidate'] = final
    if (a or {}).get('status') in ('ASSESSMENT_INVALID', 'PENDING_DIAGNOSTIC'):
        return choose('PENDING', 'Frozen candidate assessment invalid or uncertain; no accepted alternative.')
    if not r4['fidelity_passed'](final):
        if r2['accepted'](orig):
            return choose('ORIGINAL', 'Alternative did not preserve global semantics; original passed unchanged gate.', source, orig)
        return choose('PENDING', 'Alternative failed fidelity and original did not pass frozen acceptance gate.')
    if not valid_assessment(a):
        return choose('PENDING', 'Candidate assessment incomplete.')
    pair = None
    candidate_label = None
    if r4['norm'](source) != r4['norm'](text) and r2['accepted'](a) and r2['accepted'](orig):
        order = [('original', source), ('candidate', text)]
        random.Random(42).shuffle(order)
        texts = {k: v[1] for k, v in zip(('A', 'B'), order)}
        mapping = {k: v[0] for k, v in zip(('A', 'B'), order)}
        candidate_label = next((k for k, v in mapping.items() if v == 'candidate'))
        pair = e.call(count, state, PROFILE + '/comparative_review', r2['PAIR_SYSTEM'], {**body, 'fixed_communications': texts}, r2['pair_schema'](e), lambda x: r2['validate_pair'](x, texts))
        result['pair'] = {'mapping': mapping, 'review': pair}
    route, reason = r2['select'](orig, a, pair, candidate_label)
    return choose(route, reason, text if route == 'CANDIDATE' else source if route == 'ORIGINAL' else None, a if route == 'CANDIDATE' else orig if route == 'ORIGINAL' else None)

def verify_hybrid(hybrid):
    return hybrid["hybrid_common"]
