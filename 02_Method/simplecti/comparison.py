import json

import re

from jsonschema import Draft7Validator

ADD = '\nFor A.evidence, select only complete, verbatim sentences from fixed_communications.A.\nFor B.evidence, select only complete, verbatim sentences from fixed_communications.B.\nChoose the sentences supporting your observations for each text. Use each sentence at\nmost once per list. Attribute quotations only to the communication containing them.\nDescribe an omission in your own words. Do not cite the other text as evidence for it.\nThe ordering and number of sentences have no bearing on preference.'

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def schema_for(req, texts):
    schema = json.loads(json.dumps(req['format']))
    for key, text in texts.items():
        choices = list(dict.fromkeys((s.strip() for s in re.split('(?<=[.!?])\\s+', text) if s.strip())))
        require(choices and all((s in text for s in choices)), 'Invalid catalogue in ' + key)
        ev = schema['properties'][key]['properties']['evidence']
        ev['items'] = {'type': 'string', 'enum': choices}
        ev['maxItems'] = len(choices)
    Draft7Validator.check_schema(schema)
    return schema
