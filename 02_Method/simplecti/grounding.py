PROFILE = 'strategic'

CONTEXT_ADD = "\nDOCUMENT-LEVEL CONTEXT RULE (same eight dimensions): before declaring any assertion unsupported, examine EVERY source sentence and their combined meaning, not just the sentence with the closest words. The original may explicitly name an impact in one sentence and explain its mechanism in another. Source-stated classifications and relationships remain valid even if a later sentence describes only the immediate effect. Distinguish a supported impact limited to the affected account or object from a stronger broader assertion; reject the unsupported qualifier, not the supported core. The full source excerpt SRC000 is available when cross-sentence context is required. Prefer exact supporting clause IDs or two complementary IDs where possible; explain their combination. An assertion of a source's explicit meaning is not unsupported merely because one other source excerpt is narrower. Preserve the distinction between genuinely contradicted facts and claims merely not established. This does not relax any factual-fidelity criterion. Do not treat style, repetition, or omission by itself as a fabricated assertion. Coverage of omitted critical facts is separately checked by the unchanged semantic assessment."

def source_catalogue(r32, source):
    return {'SRC000': source, **r32['catalogue'](source, 'SRC')}

def contextual_audit(r32, e, count, state, source, text):
    sent = r32['segment'](text)
    ctx = {k: v['text'] for k, v in sent.items()}
    src = source_catalogue(r32, source)
    details = {}
    review = {}
    for sid, s in sent.items():
        cat = r32['catalogue'](s['text'], 'CAND')
        payload = {'original_source': source, 'candidate_context': ctx, 'target_sentence_id': sid, 'target_sentence': s['text'], 'source_evidence_catalogue': src, 'candidate_evidence_catalogue': cat}
        v = e.call(count, state, PROFILE + '/contextual_grounding/' + sid, r32['ID_CHECK_SYSTEM'] + CONTEXT_ADD, payload, r32['id_schema'](e, src, cat), lambda x: r32['id_validate'](x, src, cat, source, s['text'], sid))
        details[sid] = v['all_dimensions']
        review.update({sid + '/' + k: r for k, r in v['applicable'].items()})
    flags = {k: v for k, v in review.items() if v['relation'] != 'entailed'}
    print('CONTEXTUAL AUDIT | APPLICABLE:', len(review), '| FLAGGED:', len(flags), flush=True)
    for k, v in flags.items():
        print(k, v['relation'], v['reason'], flush=True)
    return {'text': text, 'sentences': sent, 'dimension_checks': details, 'review': review, 'flagged': flags, 'grounding_passed': not flags, 'affected_sentence_ids': sorted({v['sentence_id'] for v in flags.values()}), 'method': 'full_document_evidence_ids_fixed_dimensions'}
