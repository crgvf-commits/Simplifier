import re

def segment(text):
    units = []
    for match in re.finditer('[^\\n]+', text):
        a, b = match.span()
        while a < b:
            end = min(a + 1200, b)
            if end < b:
                cut = text.rfind(' ', a, end + 1)
                if cut > a:
                    end = cut + 1
            chunk = text[a:end]
            if chunk.strip():
                units.append({'id': f'U{len(units) + 1:04d}', 'start': a, 'end': end, 'text': chunk})
            a = end
    if ''.join((''.join(u['text'].split()) for u in units)) != ''.join(text.split()):
        raise RuntimeError('Coverage failure')
    return units

def blocks(units):
    out = []
    cur = []
    for u in units:
        if cur and (len(cur) >= 3 or sum((len(x['text']) for x in cur)) + len(u['text']) > 1800):
            out.append(cur)
            cur = []
        cur.append(u)
    if cur:
        out.append(cur)
    return out
