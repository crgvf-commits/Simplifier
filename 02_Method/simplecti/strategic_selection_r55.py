from . import strategic_selection_r54 as base

from .strategic_selection_r54 import S, O, CAND, ORIG, TIE, UNC, QUALITY, FAMILIES, check, score, confirmed, decode

PROFILE = 'strategic'

DIRECT = ('recipient_register', 'clarity_and_fluency')

def break_tie(votes, source, candidate, qf, qc, flags, concerns):
    """Resolve opposing preferences using unrounded scores."""
    check(len(votes) == 2 and set(votes) == {CAND, ORIG}, 'Opposing preferences are required.')
    check(set(source) == set(candidate) == set(FAMILIES), 'Missing scoring category.')
    check(set(qf) == set(qc) == set(QUALITY), 'Incomplete quality rubric.')
    check(all((type(n) is int and 0 <= n <= 4 for q in (qf, qc) for n in q.values())), 'Invalid item score.')
    check(all((n is not None and 70 <= n <= 100 for f in (source, candidate) for n in f.values())), 'Both messages in the pair must be eligible.')
    check(isinstance(flags, (list, tuple)) and isinstance(concerns, (list, tuple)), 'Missing fidelity data.')
    if any((candidate[k] < source[k] for k in FAMILIES)):
        return (O, 'The score decreased in one of the three categories.')
    if any((qc[k] < qf[k] for k in QUALITY)):
        return (O, 'The score decreased on a quality item.')
    if not any((candidate[k] > source[k] for k in FAMILIES)):
        return (O, 'None of the three categories improved.')
    if concerns:
        return (O, 'The semantic review identified an omission, a change, or an uncertainty.')
    if flags:
        return (O, 'A lexical warning was raised for a pair with opposing votes.')
    gains = {k for k in QUALITY if qc[k] > qf[k]}
    direct = gains.intersection(DIRECT)
    if len(direct) == 2:
        return (S, 'Both audience suitability and clarity improved.')
    if not direct:
        return (O, 'Neither audience suitability nor clarity improved directly.')
    if all((k in gains or qf[k] == qc[k] == 4 for k in DIRECT)):
        return (S, 'One direct criterion improved and the other was already at its maximum score.')
    if len(gains) >= 2:
        return (S, 'At least two items improved, including audience suitability or clarity.')
    return (O, 'Only one criterion improved, and the other direct criterion was below its maximum score.')

def decide(source_assessment, attempt, orders, *, inventory, profile):
    """Use validated scores and reviews for paired messages. Unpaired cases follow the preceding selection procedure."""
    check(profile == PROFILE, 'This selector applies only to the strategic profile.')
    source = source_assessment['text']
    sf, qf, ok = score(source_assessment)
    check(ok and len(orders) == 2, 'The original must be eligible and have two reviews.')
    sc, qc = confirmed(source, attempt)
    check(all((sf[k] is not None and sc[k] is not None for k in FAMILIES)), 'Both messages must have all applicable scores.')
    check(orders[0][0]['A'] == orders[1][0]['B'] and orders[0][0]['B'] == orders[1][0]['A'], 'The messages were not presented in reverse order.')
    votes = [decode(t, v, source, attempt['text']) for t, v in orders]
    if set(votes) != {CAND, ORIG}:
        if any((qc[k] < qf[k] for k in QUALITY)):
            return (O, 'The score decreased on a quality item.')
        return base.choose(votes, {k: sc[k] - sf[k] for k in FAMILIES}, {k: qc[k] - qf[k] for k in QUALITY}, attempt['hints'])
    review = attempt['assessment']['semantic_diagnostic']['review']
    check(inventory and set(inventory) == set(review['items']) and all((v['source_excerpt'] and v['source_excerpt'] in source for v in inventory.values())), 'Missing or inconsistent inventory.')
    issues = [k for k, v in review['items'].items() if v['status'] != 'preserved']
    for field in ('unsupported_or_changed_claims', 'uncertain_claims'):
        check(isinstance(review[field], list), 'Incomplete semantic review.')
        if review[field]:
            issues.append(field)
    return break_tie(votes, sf, sc, qf, qc, attempt['hints'], issues)
