from collections import Counter

from fractions import Fraction

from hashlib import sha256

FAMILIES = ('conceptual_sufficiency', 'glossary_application', 'quality')

QUALITY = ('recipient_register', 'clarity_and_fluency', 'terminological_consistency', 'conceptual_explanation_scope', 'conceptual_integration', 'information_organization', 'unnecessary_redundancy')

FACTS = {'roles_and_conditions', 'scope_and_intensity', 'certainty_and_limits', 'concept_vs_claim'}

S = 'SIMPLIFIED'

O = 'ORIGINAL_PRESERVED'

CAND = 'candidate'

ORIG = 'original'

TIE = 'equivalent'

UNC = 'uncertain'

def check(test, message):
    if not test:
        raise ValueError(message)

def digest(text):
    return sha256(text.encode('utf-8')).hexdigest()

def score(a):
    """Check the archived rubric and compute percentages without rounding."""
    check(a['text_sha256'] == digest(a['text']), 'The score does not correspond to the text.')
    grade = a['gradual_review']
    s = grade['score_summary']
    check(s['threshold_percent'] == 70 and s['critical_gate_passed'] == a['semantic_diagnostic']['critical_gate_passed'], 'Threshold or semantic assessment mismatch.')
    raw = grade['raw_review']
    check(set(raw) == set(s['families']) == set(FAMILIES) and set(raw['quality']) == set(QUALITY), 'Rubric mismatch.')
    values = {}
    for name, items in raw.items():
        points = [v['score'] for v in items.values()]
        check(all((type(n) is int and 0 <= n <= 4 for n in points)), 'Invalid item score.')
        metric = s['families'][name]
        check(metric['points'] == sum(points) and metric['maximum'] == 4 * len(points), 'Score total mismatch.')
        value = Fraction(100 * sum(points), 4 * len(points)) if points else None
        check((float(value) if value is not None else None) == metric['percentage'], 'Percentage mismatch.')
        values[name] = value
    good = s['critical_gate_passed'] and all((v is None or v >= 70 for v in values.values()))
    check(good == s['diagnostic_acceptance'] == (a['status'] == 'ACCEPTED_DIAGNOSTIC_ONLY'), 'Acceptance decision mismatch.')
    return (values, {k: raw['quality'][k]['score'] for k in QUALITY}, good)

def confirmed(source, attempt):
    """The candidate must have passed the strategic profile checks."""
    msg = attempt['text']
    panel = attempt['panel']
    check(bool(msg.strip()) and msg != source and (msg == attempt['assessment']['text']), 'Candidate mismatch.')
    check(not attempt['literal_flags'] and (not attempt.get('repeat_of')), 'The draft was blocked or repeated.')
    check(attempt['coverage']['text_sha256'] == digest(msg) and attempt['coverage']['coverage_passed'], 'Coverage check failed.')
    check(attempt['grounding']['text'] == msg and attempt['grounding']['grounding_passed'], 'Grounding check failed.')
    check(panel['text_sha256'] == digest(msg) and panel['source_sha256'] == digest(source), 'The panel belongs to a different pair.')
    check(set(panel['facts']) == FACTS and all((v['verdict'] == 'supported' and v['evidence'] and (v['evidence'] in msg) and v['original_evidence'] and (v['original_evidence'] in source) for v in panel['facts'].values())), 'Incomplete factual review.')
    metric, quality, good = score(attempt['assessment'])
    check(good, 'Ineligible candidate.')
    return (metric, quality)

def decode(texts, review, source, candidate):
    """Map the vote to the text and verify the quotations in the review."""
    check(source != candidate and set(texts) == {'A', 'B'} and (set(texts.values()) == {source, candidate}), 'The pair contains different texts.')
    w = review['preference']
    check(w in ('A', 'B', TIE, UNC) and review['reason'].strip(), 'Invalid vote.')
    for k in texts:
        refs = review[k]['evidence']
        check(refs and len(set(refs)) == len(refs) and all((v.strip() and v in texts[k] for v in refs)), 'The evidence does not match the text.')
    if w in (TIE, UNC):
        return w
    check(review[w]['benefit'].strip(), 'Missing benefit.')
    return CAND if texts[w] == candidate else ORIG

def choose(votes, delta, quality_delta, hints):
    """This function has no access to the labels A and B. Each vote counts once."""
    check(len(votes) == 2 and set(votes) <= {CAND, ORIG, TIE, UNC}, 'Both reviews are required.')
    check(set(delta) == set(FAMILIES) and set(quality_delta) == set(QUALITY), 'Incomplete criteria.')
    if min(delta.values()) < 0:
        return (O, 'The score decreased in at least one of the three categories.')
    if max(delta.values()) == 0:
        return (O, 'No category improved.')
    c = Counter(votes)
    if c[CAND] == 2:
        return (S, 'Both reviews favor the candidate and the scores allow it to replace the original.')
    if c[UNC]:
        return (O, 'One review was inconclusive. The original was retained as a precaution.')
    if not c[CAND]:
        return (O, 'Neither review favors the candidate.')
    if min(quality_delta.values()) < 0:
        return (O, 'A lower score on a quality item prevents a tie-break.')
    gain = sum((quality_delta[k] > 0 for k in ('recipient_register', 'clarity_and_fluency')))
    if c[TIE]:
        if gain:
            return (S, 'One review favors the candidate and the other is a tie, with a gain in audience suitability or clarity.')
        return (O, 'One review favors the candidate and the other is a tie, with no direct gain in audience suitability or clarity.')
    if gain < 2:
        return (O, 'The votes conflict and the candidate did not improve both audience suitability and clarity.')
    if hints:
        return (O, 'The votes conflict and there is a lexical warning. Review the candidate before replacing the original.')
    return (S, 'The votes conflict, but both audience suitability and clarity improved and no lexical warning was raised.')

def decide(source_assessment, attempt, orders):
    """Select between two eligible versions already assessed in both presentation orders."""
    source = source_assessment['text']
    s, q, good = score(source_assessment)
    check(good and len(orders) == 2, 'Pairwise review requires two votes and an eligible original.')
    cs, cq = confirmed(source, attempt)
    check(all((s[k] is not None and cs[k] is not None for k in FAMILIES)), 'A scoring category is missing from the paired comparison.')
    check(orders[0][0]['A'] == orders[1][0]['B'] and orders[0][0]['B'] == orders[1][0]['A'], 'The reverse presentation order is missing.')
    vs = [decode(t, v, source, attempt['text']) for t, v in orders]
    return choose(vs, {k: cs[k] - s[k] for k in FAMILIES}, {k: cq[k] - q[k] for k in QUALITY}, attempt['hints'])
