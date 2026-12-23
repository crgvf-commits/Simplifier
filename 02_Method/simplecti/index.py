import hashlib, json, re, unicodedata

from pathlib import Path

import numpy as np

ROOT = Path(globals().get('ROOT', Path(__file__).resolve().parents[2] / '01_Inputs' / 'Glossary'))

KB = ''

ORIGINAL = KB + 'SimpleCTIV2_Original_Knowledge_V2E008.json'

COMPLEMENT = KB + 'SimpleCTIV2_Supplementary_Knowledge_V2E008.json'

INDEX = KB + 'SimpleCTIV2_Knowledge_Index_V2E009.npz'

ROWS = 'rows.json'

LANGS = ('pt-BR', 'en-US')

SUBTYPES = {'strategic': ('U', 'V'), 'operational': ('W', 'X'), 'tactical': ('Y', 'Z'), 'technical': ('AA', 'AB')}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def readj(p):
    return json.loads(p.read_text(encoding='utf-8'))

def normalize(s):
    return unicodedata.normalize('NFC', s).casefold().strip()

class Retriever:

    def __init__(self, root=ROOT):
        self.original = readj(root / ORIGINAL)['concepts']
        self.complement = readj(root / COMPLEMENT)['concepts']
        self.usage_rules = readj(root / COMPLEMENT)['usage_rules']
        self.rows = readj(root / ROWS)
        with np.load(root / INDEX, allow_pickle=False) as a:
            self.vectors = a['vectors'].copy()
            self.ids = a['concept_id'].tolist()
            self.languages = a['language'].tolist()
            hashes = a['text_sha256'].tolist()
        assert self.vectors.shape == (2030, 768) and self.vectors.dtype == np.float32
        assert np.isfinite(self.vectors).all() and np.allclose(np.linalg.norm(self.vectors, axis=1), 1, atol=1e-06)
        assert len(self.original) == 1015 and len(self.complement) == 7
        assert list(zip(self.ids, self.languages, hashes)) == [(r['concept_id'], r['language'], r['text_sha256']) for r in self.rows]
        assert len(set(zip(self.ids, self.languages))) == 2030
        for r in self.rows:
            assert sha(r['text'].encode()) == r['text_sha256']
        self.exact = {}
        for lang in LANGS:
            entries = []
            for cid, concept in self.original.items():
                rec = concept['records'][lang]
                for field in ('term', 'acronym_or_id'):
                    value = rec[field]
                    if isinstance(value, str) and any((ch.isalnum() for ch in value)):
                        entries.append((cid, field, value, re.compile('(?<!\\w)' + re.escape(normalize(value)) + '(?!\\w)')))
            self.exact[lang] = entries

    def rank(self, vector, search_lang, k=5):
        if search_lang not in LANGS or not isinstance(k, int) or k < 1:
            raise ValueError('Invalid language/k')
        q = np.asarray(vector, dtype=np.float32)
        if q.shape != (768,) or not np.isfinite(q).all() or np.linalg.norm(q) == 0:
            raise ValueError('Invalid query vector')
        q = q / np.linalg.norm(q)
        ix = np.flatnonzero(np.asarray(self.languages) == search_lang)
        scores = self.vectors[ix] @ q
        order = np.argsort(-scores, kind='stable')[:k]
        return [{'concept_id': self.ids[ix[j]], 'cosine': float(scores[j]), 'rank': i + 1} for i, j in enumerate(order)]

    def retrieve(self, passage, vector, input_language, output_language, subtype, k=5, include_complement=True):
        if input_language not in LANGS or output_language not in LANGS or subtype not in SUBTYPES or (not passage.strip()):
            raise ValueError('Invalid inputs')
        semantic = self.rank(vector, input_language, k)
        matches = {}
        for cid, field, term, pattern in self.exact[input_language]:
            if pattern.search(normalize(passage)):
                matches.setdefault(cid, []).append({'field': field, 'value': term})
        sem = {r['concept_id']: r for r in semantic}
        ids = list(dict.fromkeys(list(matches) + list(sem)))
        out = []
        for cid in ids:

            def select(lang):
                r = self.original[cid]['records'][lang]
                return {k: r[k] for k in ('term', 'acronym_or_id', 'plain_language', 'definition')} | {'guidance': r['guidance'][subtype], 'source_fields': r['source_fields']}
            item = {'concept_id': cid, 'status': 'candidate_not_contextually_confirmed', 'literal_matches': matches.get(cid, []), 'semantic': sem.get(cid), 'input_record': select(input_language), 'output_record': select(output_language)}
            if include_complement and cid in self.complement:
                r = self.complement[cid]['candidate']['records'][output_language]
                e, c = SUBTYPES[subtype]
                item['experimental_complement'] = {'keywords': r['S'], 'keyphrases': r['T'], 'expressions': r[e], 'constraints': r[c], 'status': self.complement[cid]['status'], 'usage_rules': self.usage_rules}
            out.append(item)
        return {'input_language': input_language, 'output_language': output_language, 'subtype': subtype, 'passage': passage, 'semantic_top_k': semantic, 'candidates': out, 'warning': 'Retrieval is not confirmation. Source communication governs event facts. Original definition and full guidance govern concept representation.'}
