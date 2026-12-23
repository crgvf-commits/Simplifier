import hashlib, json, time

from collections import Counter

def check(ok, msg):
    if not ok:
        raise RuntimeError(msg)

def fingerprint(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()

class ProgressSession:

    def __init__(self, session, label):
        self.session = session
        self.label = label
        self.counts = Counter()

    def post(self, url, **kwargs):
        endpoint = url.rsplit('/', 1)[-1]
        check(endpoint in ('embed', 'generate'), 'Unexpected endpoint')
        self.counts[endpoint] += 1
        number = self.counts[endpoint]
        t = time.monotonic()
        print(f'{self.label} | {endpoint} #{number} START', flush=True)
        try:
            return self.session.post(url, **kwargs)
        finally:
            print(f'{self.label} | {endpoint} #{number} END | {time.monotonic() - t:.1f}s', flush=True)
