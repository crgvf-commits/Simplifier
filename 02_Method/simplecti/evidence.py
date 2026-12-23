import re

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def expand_evidence(evidence, text):
    require(isinstance(evidence, str) and evidence == evidence.strip(), 'Invalid evidence')
    if evidence in text:
        return (evidence, [])
    parts = re.split('\\s+(?:\\.\\.\\.|…)\\s+', evidence)
    require(len(parts) >= 2 and all(parts), 'No explicit ellipsis between literal fragments')
    anchors = []
    for part in parts:
        hits = [m.start() for m in re.finditer('(?=' + re.escape(part) + ')', text)]
        require(len(hits) == 1, 'Missing or ambiguous literal fragment')
        start = hits[0]
        end = start + len(part)
        require(not anchors or start > anchors[-1]['end'], 'Fragments reversed, overlapping or without omitted text')
        anchors.append({'start': start, 'end': end, 'text': part})
    return (text[anchors[0]['start']:anchors[-1]['end']], anchors)
