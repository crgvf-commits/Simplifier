import re

import unicodedata

def normalize(text):
    s = unicodedata.normalize('NFKC', text).casefold().replace('’', "'")
    s = re.sub('(?<=\\w)[\\-\\u2010\\u2011\\u2012\\u2013\\u2014](?=\\w)', ' ', s)
    return ' '.join(s.split())
