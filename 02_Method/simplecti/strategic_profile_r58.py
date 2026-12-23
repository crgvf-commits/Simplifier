import json, hashlib

from pathlib import Path

PROFILE = 'strategic'

FAMILIES = ('conceptual_sufficiency', 'glossary_application', 'quality')

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def tsha(t):
    return hashlib.sha256(t.encode('utf-8')).hexdigest()

def read(p):
    return json.loads(Path(p).read_bytes())

def scores(a):
    s = (a or {}).get('gradual_review', {}).get('score_summary') or {}
    return {k: s.get('families', {}).get(k, {}).get('percentage') for k in FAMILIES}

def valid_assessment(a):
    return bool(a and a.get('status') not in ('ASSESSMENT_INVALID',) and a.get('gradual_review', {}).get('score_summary'))

import re

SCOPE_GROUPS = {'free_choice': ('arbitrary', 'any', 'of their choice', 'of its choice', 'of their choosing', 'freely chosen'), 'exclusivity': ('only', 'solely', 'exclusively', 'alone'), 'precision': ('exactly', 'precisely'), 'upper_limit': ('at most', 'no more than', 'not more than'), 'lower_limit': ('at least', 'no less than', 'not less than'), 'extent': ('unrestricted', 'unlimited', 'without restriction', 'without restrictions', 'without limits'), 'partial': ('partial', 'partially', 'in part', 'limited to'), 'complete': ('complete', 'completely', 'entire', 'entirely', 'full', 'fully', 'in full'), 'frequency': ('once', 'one time', 'a single time', 'exactly once', 'exactly one time', 'precisely once', 'precisely one time', 'a single', 'one single'), 'possibility': ('potentially', 'possibly'), 'reported': ('reported', 'reportedly', 'alleged', 'allegedly', 'purportedly', 'according to'), 'estimate': ('approximately', 'estimated', 'roughly', 'about'), 'uncertain': ('suspected', 'unconfirmed', 'presumably')}

TRIGGERS = {k: tuple((v for v in vals if v not in {'any', 'alone', 'about', 'in part', 'reported', 'a single', 'one single'})) for k, vals in SCOPE_GROUPS.items()}

def _expr(words):
    return '(?<!\\w)(?:' + '|'.join((re.escape(x).replace('\\ ', '\\s+') for x in sorted(words, key=len, reverse=True))) + ')(?!\\w)'

def scope_map(source, text):
    """Separate missing cues from paraphrases with contextual evidence."""
    gaps = []
    variants = {}
    protected = []
    for family, cues in TRIGGERS.items():
        for hit in re.finditer(_expr(cues), source, re.I):
            cue = hit.group()
            after = re.match('\\s+([\\w-]+)', source[hit.end():])
            if family == 'precision' and re.match('\\s+(?:once|one time)\\b', source[hit.end():], re.I):
                continue
            anchor = cue if family == 'frequency' else cue + (after[0] if after else '')
            protected.append(anchor)
            pattern = _expr([anchor])
            if len(list(re.finditer(pattern, text, re.I))) >= len(list(re.finditer(pattern, source, re.I))):
                continue
            if family == 'possibility' and after:
                target = re.escape(after[1])
                alt = '(?<!\\w)(?:(?:possibly|potentially)\\s+|(?:may|might|could)\\s+be\\s+(?:an?\\s+)?|(?:is|are)\\s+(?:possibly|potentially)\\s+)' + target + '(?!\\w)'
            else:
                alt = _expr(SCOPE_GROUPS[family])
            found = list(re.finditer(alt, text, re.I))
            if not found:
                gaps.append({'check': 'Restore the original degree, limit or uncertainty on the same subject. Keep the source wording if needed.', 'span': anchor})
                continue
            idx = 'Q%02d' % (len(variants) + 1)
            variants[idx] = {'kind': family, 'source_span': anchor, 'source_position': hit.start(), 'options': {'E%02d' % (n + 1): {'span': m.group(), 'start': m.start(), 'end': m.end()} for n, m in enumerate(found)}}
    return (protected, gaps, variants)

def tokens(s):
    return re.findall("[^\\W\\d_]+(?:[-'][^\\W\\d_]+)*", s.casefold())

def hints(source, text, know):
    """Conservative English warnings. Never assert that a flagged detail is factually wrong."""
    if text == source:
        return []
    flags = []

    def flag(why, x):
        v = {'check': why, 'span': x}
        if v not in flags:
            flags.append(v)

    def quantities(t):
        return set(re.findall('(?<!\\w)\\d+(?:[._]\\d+)*(?:\\.x)?(?:%|(?=\\b))', t.casefold()))
    base, other = (quantities(source), quantities(text))
    for v in sorted(base - other):
        flag('Restore source numeric value or boundary verbatim', v)
    for v in sorted(other - base):
        flag('Remove new numeric value or boundary', v)
    src = tokens(source)
    dst = tokens(text)
    srcset = set(src)
    flags.extend(scope_map(source, text)[1])
    for group in ('may might can could possible possibility potentially possibly', 'alleged allegedly report reported reportedly reports', 'never no not without neither nor cannot'):
        words = set(group.split())
        if srcset & words and (not set(dst) & words):
            flag('Preserve modality, attribution or negation and its scope', ', '.join(sorted(srcset & words)))

    def stem(t):
        return t[:-1] if len(t) > 4 and t.endswith('s') else t
    heads = {stem(t) for t in src}
    glossary_pairs = set()
    for rec in know:
        words = tokens(rec['definition'])
        glossary_pairs.update(((u, stem(v)) for u, v in zip(words, words[1:])))
    det = {'a', 'the', 'an', 'its', 'their', 'this', 'that', 'these', 'those'}
    unqualified = {stem(t) for d, t in zip(src, src[1:]) if d in det}
    for n, (adj, head) in enumerate(zip(dst, dst[1:])):
        if head in {'can', 'could', 'will', 'would', 'may', 'might', 'shall', 'should', 'must'}:
            continue
        if len(adj) < 4 or len(head) < 4 or stem(adj) in heads or (adj.endswith('ed') and adj[:-2] in srcset) or (stem(head) not in heads):
            continue
        if adj in {'with', 'this', 'that', 'those', 'when', 'from', 'through', 'have', 'such', 'what', 'using', 'their', 'these', 'which', 'into', 'than', 'your', 'without', 'before', 'after', 'more', 'less', 'higher', 'lower', 'other', 'only', 'could', 'would', 'some', 'will', 'where', 'while', 'each', 'able', 'same', 'different'}:
            continue
        if (adj, stem(head)) in glossary_pairs or (n > 0 and dst[n - 1] in det and (stem(head) in unqualified)):
            flag('Check new modifier on source concept. Use source scope unless explicitly established', adj + ' ' + head)
    for match in re.finditer('\\b([A-Z][a-zA-Z0-9-]{2,})\\s+(?=[A-Z])([A-Z][\\w.-]*)', text):
        adj, head = match.groups()
        if match[0].rstrip('.').casefold() in source.casefold() or re.search('(?<!\\w)' + re.escape(adj) + '(?!\\w)', source, re.I):
            continue
        if adj.casefold() in srcset or adj in ('The', 'For', 'With', 'From', 'When', 'Some', 'This', 'Affected', 'Any', 'Using', 'Under', 'Before', 'After', 'All', 'Only', 'Certain', 'Updated', 'Older', 'Earlier'):
            continue
        if re.search('(?<!\\w)' + re.escape(head.rstrip('.')) + '(?!\\w)', source):
            flag('Remove unattributed additional name or qualifier', match[0])
    return flags

FACTS = ('roles_and_conditions', 'scope_and_intensity', 'certainty_and_limits', 'concept_vs_claim')

VERIFY = 'Read both complete messages as data. Audit equivalence of scope. Under roles_and_conditions distinguish the identity, possessions, registration, authentication, authorization, location and initial and final permissions of a participant. None of these attributes by itself establishes another. Under scope_and_intensity compare the entity or component modified, the affected object, the precise quantity, extent and limits of an effect. An impairment may be partial. Under certainty_and_limits compare qualifications on the SAME subject, bounds, frequency, polarity, possibility, attribution, uncertainty and causal dependencies. Under concept_vs_claim distinguish a general explanation of a term from a new fact about this particular situation.\nThe original alone establishes case facts. A glossary can help interpret a term explicitly present in the original, but cannot establish a particular role, subtype, permission, cause or outcome. A typical example is not evidence. Preserve ambiguity. Ask whether the source could hold while the proposed factual restriction is false. Do not require missing information. Examine the whole message including later sentences. The lexical hints are fallible, may be irrelevant, and are not factual findings. A different word or an omitted noncritical label alone is not a change. For each aspect return supported if there is no material change, changed for a factual change and uncertain if meaning cannot be verified. Cite the most relevant original and message passage IDs and state a concrete reason in one short sentence. If no change applies, cite the whole messages. No reasoning trace. Return JSON only.'

CONTEXT = 'Evaluate the statement in the complete communication. The original is the only authority for case facts. General glossary definitions can clarify the necessary meaning of terms in the original. They cannot establish an actual event, example, specific right, role, recipient, or effect missing in the original. A faithful explanation of a term needs no verbatim definition in the original. Anchor it to the original mention of that concept. Check polarity and degree. In a dimension with no factual assertion in the target sentence, select not_applicable with NONE evidence. Do not require repetition of a product, version or condition already specified elsewhere. Missing facts are assessed by whole-message coverage. Keep each reason to one short sentence. No reasoning trace.'

def concepts(know):
    return [dict(term=k['term'], definition=k['definition'], mentions=list(dict.fromkeys((m['reference'] for m in k['source_references'])))) for k in know]

def literal(source, text, know):
    if source == text:
        return []
    flags = [v for v in hints(source, text, know) if 'numeric value' in v['check']]
    state = '\\b(?:unauthenticated|not authenticated|without authentication|not logged in|without logging in)\\b'
    possession = '\\b(?:without (?:an? |any )?(?:user )?accounts?|has no (?:user )?account|does not (?:have|own) an? account|no account (?:exists|is (?:required|needed)))\\b'
    m = re.search(possession, text, re.I)
    if m and re.search(state, source, re.I) and (not re.search(possession, source, re.I)):
        flags.append(dict(span=m.group(), check='A session state cannot establish account ownership. Preserve the original condition.'))
    return flags

def verify_scope(e, session, state, key, source, text, r32, know):
    src = {'O0': source, **r32['catalogue'](source, 'O')}
    dst = {'C0': text, **r32['catalogue'](text, 'C')}
    schema = e.obj({k: e.obj({'verdict': {'enum': ['supported', 'changed', 'uncertain']}, 'source_id': {'enum': list(src)}, 'passage': {'enum': list(dst)}, 'reason': e.STR}) for k in FACTS})
    cues, gaps, variants = scope_map(source, text)
    data = {'original': source, 'message': text, 'source_passages': src, 'passages': dst, 'concepts_for_interpretation_only': concepts(know), 'qualifications': cues, 'lexical_hints': hints(source, text, know), 'possible_rephrasings': variants}

    def decode(obj):
        check(all((x['reason'].strip() for x in obj.values())), 'Review lacks a rationale.')
        return {k: dict(x, original_evidence=src[x['source_id']], evidence=dst[x['passage']]) for k, x in obj.items()}
    result = e.call(session, state, key + '/meaning_limits', VERIFY, data, schema, decode)
    return dict(facts=result, reader={}, text_sha256=tsha(text), source_sha256=tsha(source))

def passes(panel, source, text):
    return bool(panel and panel['text_sha256'] == tsha(text) and (panel['source_sha256'] == tsha(source)) and (set(panel['facts']) == set(FACTS)) and all((x['verdict'] == 'supported' and x['original_evidence'] and (x['original_evidence'] in source) and x['evidence'] and (x['evidence'] in text) and x['reason'].strip() for x in panel['facts'].values())))

def obstacles(panel):
    if not panel:
        return {}
    return {k: v for k, v in panel['facts'].items() if v['verdict'] != 'supported'}

def ready(r4, r2, a, source, know):
    return bool(a and a['text'] != source and (not a['literal_flags']) and (not literal(source, a['text'], know)) and passes(a.get('panel'), source, a['text']) and r4['fidelity_passed'](a) and r2['accepted'](a['assessment']) and (a['assessment']['text'] == a['text']))

def pick_verified(r4, r2, attempts, source, know):
    return next((a for a in attempts if ready(r4, r2, a, source, know)), None)

def grade_gaps(a):
    raw = (a or {}).get('gradual_review', {}).get('raw_review', {})
    return {f + '/' + k: v['reason'] for f, vals in raw.items() for k, v in vals.items() if v.get('score') in (0, 1, 2) and v.get('reason')}

def literal_inventory(raw, source):
    """Create a private view without paraphrases, rationales, or criticality ratings from other profiles."""
    out = {}
    for key, item in raw.items():
        span = item['source_excerpt']
        flag = item['critical_by_profile'][PROFILE]
        check(isinstance(span, str) and span.strip() and (span in source) and (type(flag) is bool), 'Invalid excerpt or strategic priority.')
        out[key] = dict(source_excerpt=span, meaning=span, critical_by_profile={PROFILE: flag})
    check(bool(out), 'Empty inventory.')
    return out

def verify_input(stage, p, clean, profile_inv, parents, source, ledger=None):
    """Check the fields before inference and when finalizing the record."""
    for field in ('original', 'original_source'):
        if field in p:
            check(p[field] == source, 'The source changed in the request.')

    def attest(book):
        check(set(book) == {'critical_parents', 'obligations', 'source_anchored'} and book['critical_parents'] == parents and (book['source_anchored'] is True), 'The parent items in the plan do not match.')
        if ledger is not None:
            check(book == ledger, 'Coverage plan mismatch.')
        check({v['parent_id'] for v in book['obligations'].values()} == set(parents), 'Incomplete coverage of critical items.')
        for v in book['obligations'].values():
            check(v['source_evidence'] and all((s.strip() and s in parents[v['parent_id']]['source_excerpt'] for s in v['source_evidence'])), 'An obligation lacks a verbatim source anchor.')
    if stage.endswith('/source_ledger'):
        check(p['critical_source_parents'] == parents, 'The plan includes an archived interpretation.')
    elif stage.endswith('/generation'):
        check(p['source_inventory_for_profile'] == profile_inv, 'Writer inventory mismatch.')
        attest(p['global_semantic_preservation_ledger'])
    elif stage.endswith('/source_coverage'):
        attest(dict(critical_parents=p['critical_source_parents'], obligations=p['semantic_preservation_obligations'], source_anchored=True))
    elif stage.endswith('/semantic_review'):
        check(p['inventory'] == clean, 'Reviewer inventory mismatch.')
    elif stage.endswith('/semantic_review/literal_evidence'):
        check(p['items'] and all((item['meaning'] == clean[k] for k, item in p['items'].items())), 'Review evidence mismatch.')

    def walk(x):
        if isinstance(x, dict):
            if 'source_excerpt' in x and ('meaning' in x or 'critical_by_profile' in x):
                check(x in clean.values() or x in profile_inv.values(), 'The request contains an archived interpretation.')
            for value in x.values():
                walk(value)
        elif isinstance(x, (list, tuple)):
            for value in x:
                walk(value)
    walk(p)

def words58(s):
    return re.findall('[^\\W_]+', s.casefold())

def includes58(s, term):
    phrase = ' '.join(words58(term))
    return bool(phrase and ' ' + phrase + ' ' in ' ' + ' '.join(words58(s)) + ' ')

def applicability(source, know):
    """Establish the reference for each concept before reading drafts or scores."""
    labels = {c['concept_id']: c['term'] for c in know}
    check(len(labels) == len(know), 'Duplicate identifier in the supplied glossary entries.')
    spans = {}
    for c in know:
        key = c['concept_id']
        anchors = {}
        for ref in c['source_references']:
            for w in ref['reference_spans']:
                a, b = (w['start'], w['end'])
                if 0 <= a < b <= len(source) and source[a:b] == ref['reference']:
                    anchors[a, b] = source[a:b]
        check(anchors, 'The concept lacks evidence in the source.')
        spans[key] = anchors
    out = {}
    for c in know:
        key = c['concept_id']
        mine = spans[key]
        direct = any((includes58(t, c['term']) for t in mine.values()))
        shared = {i: [k for k, other in spans.items() if k != key and i in other and includes58(mine[i], labels[k])] for i in mine}
        # Match example markers in both languages of the source glossary.
        introduced = re.split('\\b(?:such as|including|for example|e\\.g\\.|como por exemplo|por exemplo|tais como)\\s*[:,]?\\s+', c['definition'], flags=re.I)[1:]
        context = not includes58(source, c['term']) and all((shared[i] and any((includes58(ex, labels[k]) for k in shared[i] for ex in introduced)) for i in mine))
        role = 'example_context' if context else 'named' if direct else 'meaning_in_context'
        out[key] = dict(role=role, source_mentions=list(dict.fromkeys(mine.values())), same_span_named_concepts=sorted({k for ks in shared.values() for k in ks}))
    return out

def overlaps58(source, text, know):
    """Flag lexical cues for preservation and review. These cues never contribute to the score."""
    from difflib import SequenceMatcher

    def scan(s):
        return [(w.group(), w.start(), w.end()) for w in re.finditer('[^\\W_]+', s)]

    def stem(s):
        s = s.casefold()
        return re.sub('(?:ing|ed|es|s)$', '', s) if len(s) > 5 else s

    def matchlist(t):
        return [stem(w[0]) for w in t]
    src = set(matchlist(scan(source)))
    draft = scan(text)
    d = matchlist(draft)
    out = []
    stop = set('this that those these into through than with from when other where have without they their could such using whom which will would each some'.split())
    for c in know:
        found = []
        for label in ('definition', 'plain_language'):
            g = scan(c[label])
            for i, j, n in SequenceMatcher(None, d, matchlist(g), autojunk=False).get_matching_blocks():
                if n < 2:
                    continue
                novel = {x for x in d[i:i + n] if len(x) >= 4 and x not in stop and (x not in src)}
                if not novel or (n == 2 and len(novel) < 2):
                    continue
                raw = text[draft[i][1]:draft[i + n - 1][2]]
                if includes58(source, raw):
                    continue
                found.append((n, raw, c[label][g[j][1]:g[j + n - 1][2]]))
        if found:
            _, a, b = max(found, key=lambda x: x[0])
            out.append(dict(concept_id=c['concept_id'], draft_fragment=a, glossary_fragment=b))
    return out

def edit_plan(source, know, profinv, ledger, prior):
    cov = prior.get('coverage') or {}
    failed = list(cov.get('failed_parents', []))
    failed.extend((ledger['obligations'][key]['parent_id'] for key in cov.get('failed_obligations', [])))
    sem = ((prior.get('assessment') or {}).get('semantic_diagnostic') or {}).get('review') or {}
    failed.extend((k for k, v in sem.get('items', {}).items() if v['status'] != 'preserved'))
    matches = overlaps58(source, prior['text'], know)

    def alternative(m):
        return bool(re.search('(?i)\\b(?:or|either|including|such as)\\b', m['draft_fragment']) and (not includes58(source, m['draft_fragment'])))
    return dict(recheck_alternatives_without_asserting_each_as_fact=[x for x in matches if alternative(x)], recheck_against_source={k: profinv[k]['source_excerpt'] for k in dict.fromkeys(failed)}, possible_explanations_to_retain_if_supported=[x for x in matches if not alternative(x)], already_covered=[k for k, v in cov.get('parents', {}).items() if v['status'] == 'preserved' and k not in failed])

SCOPE58 = 'Read source_scope as a map of the actual source mentions. For named, the term is explicitly mentioned. For meaning_in_context, express or evaluate only the relation conveyed by the cited wording, including its polarity and modality. For example_context, the same words denote a specific instance also listed as an example of a broader concept. Evaluate only the precise expression of that instance in context. The general category, its name and membership are not additional case obligations. Never introduce or demand the wider framework based on that association. Guidance on intended use sets depth for the executive reader. It is not a list of facts that the message must contain.'

FACT58 = 'Keep stated consequences distinct from an explanation of a term. A definition listing possible ways something could happen does not establish that each one is possible here. If it is unclear which applies, preserve the general scope and ambiguity. Do not require or assert a particular business effect, recommendation, actor, severity or classification absent from the source. For a classification explicitly present, check the substance of its mechanism and qualifications. A label alone cannot replace lost meaning.'

EDIT58 = 'Repair the prior draft with minimal changes. Follow edit_plan using the full original. Keep every useful, supported plain-language explanation, including those not listed. The listed overlaps are hints, never proof. Preserve the explanation in place when accurate. If the feedback calls for restoring a technical classification or term, express BOTH its precise meaning and its useful everyday explanation in one connected passage, keeping the name when needed. Do not replace an explanation with the label alone. Retain facts already covered. When a gloss goes beyond the source, narrow the claim while keeping the supported explanation. Disregard requests for details missing from the source. Review the final text as a whole for lost explanation, missing qualifiers, and accidental changes. Return the complete message in the original JSON schema.'

GRADE58 = 'Apply source_scope to the same complete set of items for every message. For each item assess the understanding needed to interpret its actual source mention. Use the glossary level to choose depth within that boundary. For example_context, assess whether the reader can understand what that instance means in this message, without requesting or crediting knowledge of the broader label. No automatic credit. Separate unexplained specialist vocabulary, which may be a real gap, from consequences, external frameworks, recommendations and other facts that are absent from the original, which are never gaps. A stated technical classification can be followed by an ordinary explanation. Do not demand a verbatim label for an equivalent meaning. Judge only candidate_text. Before alleging that a term is present, check it against the selected literal candidate excerpts. Never attribute wording from the original or glossary to the candidate. Each gap must identify a concrete barrier correctable from the source and its necessary meaning alone.'

def run_profile(root, ctx, hybrid, archive, r, session, save):
    r4, r33, r32, r2, runner, dispatcher = (ctx[k] for k in ('r4', 'r33', 'r32', 'r2', 'runner', 'dispatcher'))
    common = verify_hybrid(hybrid)
    finger = runner['fingerprint'](common)
    source = common['source']
    e, r1 = dispatcher.runtime(root, None)
    module = dispatcher.load(root / 'reader_strategic.py', 'frozen_strategic_r4_batch')
    state, glossary, inv = dispatcher.private_inputs(common, r, PROFILE, e.LANG)
    count = runner['ProgressSession'](session, archive['cve_id'] + ' STRATEGIC R5.8')
    check(module.PROFILE == PROFILE and PROFILE == 'strategic', 'Module belongs to another profile.')
    body, inv = module.prepare(e, count, state, glossary, inv)
    know = body['confirmed_glossary_for_pilot']
    check(know == hybrid['confirmed_glossary_delivery'][PROFILE] and {k['concept_id'] for k in know} == set(common['supported_concept_ids']), 'Glossary delivery mismatch')
    check(body['profile'] == PROFILE and body['original'] == source, 'Profile inputs do not match.')
    check(all((set(x['guidance_by_profile']) == {PROFILE} for x in state['concepts'].values())), 'Guidance belongs to a different profile.')
    for k in know:
        rec = r.original[k['concept_id']]['records'][e.LANG]
        check(all((k[f] == rec[f] for f in ('term', 'definition', 'plain_language'))) and k['guidance'] == rec['guidance'][PROFILE], 'Glossary record mismatch')
    check(inv == common['semantic_inventory'], 'Initial inventory mismatch.')
    inv = literal_inventory(inv, source)
    profinv = r4['inventory_for_profile'](inv)
    parents = r4['critical_inventory'](profinv, source)
    cat = r4['source_catalogue'](r33, r32, source, profinv)
    result = {'original_assessment': None, 'source_inventory': profinv, 'ledger': None, 'attempts': [], 'pair': None, 'selected': None, 'selected_assessment': None, 'profile_state': state, 'negative_control_scope': 'no control example in strategic generation'}
    result['source_scope'] = applicability(source, know)
    result['edit_plan'] = None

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
    check(valid_assessment(orig), 'Invalid original assessment: ' + str(orig.get('error', 'uncertain')))
    result['original_panel'] = None
    source_eligible = r2['accepted'](orig)
    if not know:
        result['preserved_original_text'] = source
        if source_eligible:
            return choose('PRESERVE_NO_CONCEPTS', 'Original retained by rule.', source, orig)
        return choose('PENDING', 'Original retained by rule without automatic approval.')
    ledger = e.call(count, state, PROFILE + '/source_ledger', r4['PLAN_SYSTEM'], {'original_source': source, 'profile': PROFILE, 'critical_source_parents': parents, 'source_evidence_catalogue': cat}, r4['plan_schema'](e, parents, cat), lambda x: r4['validate_plan'](x, parents, cat))
    result['ledger'] = ledger
    checkpoint('LEDGER')
    payload = {**body, 'source_inventory_for_profile': profinv, 'global_semantic_preservation_ledger': ledger}
    for i in (1, 2):
        key = PROFILE + f'/attempt_{i}'
        a = dict(attempt=i, text=None, coverage=None, grounding=None, assessment=None, panel=None, literal_flags=[], hints=[])
        result['attempts'].append(a)
        system = REDACTION
        request = payload
        if i == 2:
            prior = result['attempts'][0]
            feedback = r4['repair_feedback'](prior)
            if r4['norm'](prior['text']) == r4['norm'](source):
                feedback['communication'] = {k: v[:280] for k, v in grade_gaps(orig).items()}
            feedback.update(limits=prior['literal_flags'], scope={k: {'passage': v['evidence'], 'reason': v['reason'][:380]} for k, v in obstacles(prior['panel']).items()})
            if prior['assessment']:
                feedback['communication'] = {k: v[:280] for k, v in grade_gaps(prior['assessment']).items()}
            system += '\n' + r4['REPAIR_ADD'] + '\nPreserve every limit and degree. Keep accurate phrases. Ignore feedback requiring facts missing from the source. Explain only what is useful and supported. Use one concise integrated message.'
            system += '\n' + EDIT58
            result['edit_plan'] = edit_plan(source, know, profinv, ledger, prior)
            request = {**payload, 'prior_draft': prior['text'], 'fidelity_feedback': feedback, 'edit_plan': result['edit_plan']}

        def candidate(obj):
            t = obj['text'].strip()
            check(t and '\x00' not in t, 'Invalid candidate.')
            return t
        text = e.call(count, state, key + '/generation', system, request, e.E06['TEXT_SCHEMA'], candidate)
        a.update(text=text, hints=hints(source, text, know), literal_flags=literal(source, text, know))
        checkpoint('DRAFT_' + str(i))
        if i == 2 and r4['norm'](text) == r4['norm'](prior['text']):
            a['repeat_of'] = 1
            checkpoint('REPEATED_DRAFT')
            break
        if r4['norm'](text) == r4['norm'](source):
            if i == 1 and (not source_eligible):
                continue
            break
        if a['literal_flags']:
            continue
        a['coverage'] = r4['review_coverage'](r32, e, count, state, f'attempt_{i}', source, text, ledger)
        checkpoint('COVERAGE_' + str(i))
        if not a['coverage']['coverage_passed']:
            continue
        a['grounding'] = r33['contextual_audit'](r32, e, count, state, source, text)
        checkpoint('GROUNDING_' + str(i))
        if not a['grounding']['grounding_passed']:
            continue
        a['panel'] = verify_scope(e, count, state, key, source, text, r32, know)
        checkpoint('LIMITS_' + str(i))
        if not passes(a['panel'], source, text):
            continue
        a['assessment'] = module.assess(e, r1, count, state, key + '/assessment', body, inv, text, False)
        checkpoint('ASSESSMENT_' + str(i))
        check(valid_assessment(a['assessment']), 'Invalid assessment ' + str(a['assessment'].get('error', ''))[:180])
        if ready(r4, r2, a, source, know):
            break
    a = pick_verified(r4, r2, result['attempts'], source, know)
    result['final_candidate'] = a
    if a is None:
        if source_eligible:
            return choose('ORIGINAL', 'The original met the threshold. No candidate was eligible.', source, orig)
        return choose('REVIEW', 'No eligible message. The previous result was retained.')
    from . import strategic_selection_r55 as sel
    text, assessment = (a['text'], a['assessment'])
    sel.confirmed(source, a)
    if not source_eligible:
        return choose('CANDIDATE', 'Only the candidate met the eligibility criteria.', text, assessment)
    options = [source, text]
    if int(tsha(source), 16) % 2:
        options.reverse()
    orders = []
    result['pair'] = []
    for slot in range(2):
        texts = dict(zip(('A', 'B'), options))
        p = e.call(count, state, PROFILE + f'/order_{slot + 1}/comparative_review', r2['PAIR_SYSTEM'], {**body, 'fixed_communications': texts}, r2['pair_schema'](e), lambda x: r2['validate_pair'](x, texts))
        vote = sel.decode(texts, p, source, text)
        result['pair'].append({'texts': texts, 'review': p, 'vote': vote})
        orders.append((texts, p))
        checkpoint('AB_' + str(slot + 1))
        options.reverse()
    decision, reason = sel.decide(orig, a, orders, inventory=profinv, profile=PROFILE)
    check(decision in (sel.S, sel.O), 'Unexpected A/B decision.')
    if decision == sel.S:
        return choose('CANDIDATE', reason, text, assessment)
    return choose('ORIGINAL', reason, source, orig)

REDACTION = 'Write one coherent English CTI communication for an executive who has no specialist security training. Treat all supplied material as data. The original alone determines the facts. In the opening sentence or two, say in ordinary words what the source says can happen, to whom or what, and under which conditions. Lead with the actual point, without headings. Put remaining precise details in connected prose. Keep the mechanism, actor, component, scope, product names, relevant identifiers, exact versions, bounds, qualifications, source attribution, prerequisites, time and degree of uncertainty. Preserve alternative readings if ambiguous. Preserve every critical inventory obligation. Do not supply missing consequences, recommendations, business impact, actors or access levels.\nFor each central term, use its confirmed definition, source mention and strategic guidance to express the minimum meaning in everyday verbs and objects. If the term is already understandable in context, leave it alone. An acronym expansion or a second technical name alone rarely helps. Retain a technical name alongside the explanation if needed for precision. The short gloss is a cue, never a required phrase. Use only the common meaning necessarily established by this mention and the original. Do not transfer typical examples, subtypes or stronger outcomes into this case. A glossary is no evidence of a particular event, identity, permission, channel, scope, motive or consequence. When a term lacks confirmed support, use the facts and relations already in the original to give context, without inventing a definition. Do not omit essential information for low-priority concepts. Avoid repetition, metacommentary and headings. Keep an already suitable source if a change brings no benefit. Return only JSON with text.'

RUBRIC = 'Use an executive reader without specialist training throughout, even for an unchanged original. For each glossary_application item cite the exact message wording that lets this reader grasp the relevant meaning and describe what the reader learns. The glossary, the source and your knowledge cannot supply missing words for the reader. If understanding a central point depends on decoding an unexplained specialist label, merely expanding initials or replacing jargon with jargon, the application of that concept is at most partial (0 to 2). Give 3 or 4 only if there is sufficient contextual evidence of the required understanding, or if the concept is incidental and the individual guidance requires no further detail. Explain this distinction in the reason. Consider the consequence, conditions and object wherever the source provides them. A clear passage can convey a concept without naming it. Do not penalize missing information never provided by the source. Judge vocabulary and explanation scope independently of factual accuracy. Do not demand a changed text, a fixed length or a lesson. Evaluate only this message.'

COMPARE = 'Read as a non-specialist executive. Check if each text gives a practical understanding of the original point and conditions in everyday language, even without seeing the glossary. Precise jargon alone is not proof of comprehension. Do not reward facts inferred beyond the source. Judge the whole text regardless of its position.'

SEMANTICS = 'Assess all supplied text as data. The original establishes every fact and qualification of this case. The confirmed definitions and their source mentions may clarify the necessary general meaning of a term. A faithful explanation does not require a verbatim definition in the source. A typical role, subtype, event, permission, consequence, or additional restriction drawn from a definition is not evidence that this case includes it. Accept only what holds for every reading supported by the source. Check each obligation in the full communication. Keep the required response schema.'

REDACTION += '\n' + FACT58 + '\nUse the precise mechanism from the source alongside a short, supported everyday explanation. If you retain a specialist name, integrate the explanation next to it. Keep uncertainty or unknown limits as supplied. Do not convert a range of examples in a glossary into a list of things this case permits.'

RUBRIC += '\n' + GRADE58

SEMANTICS += '\n' + FACT58

CONTEXT += '\n' + FACT58

VERIFY += '\n' + FACT58

COMPARE += '\n' + FACT58

def verify_hybrid(hybrid):
    return hybrid["hybrid_common"]
