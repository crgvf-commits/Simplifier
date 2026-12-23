PROFILE = 'tactical'

TACTICAL = 'Write for a tactical CTI reader reviewing defensive controls and the behavior or mechanisms described in the source. Convey the relationships between the affected entities, preconditions, stated behavior, scope and consequences whenever the source provides them. Retain relevant distinctions in access, timing, versions, dependencies and uncertainty. Clearly distinguish observed events from possibilities. Apply each confirmed tactical glossary entry at its exact level and preserve the precise meaning of specialist language. Make relationships understandable in context without inventing facts. Do not infer extra steps, techniques, identifiers, defensive actions, severity, recommendations or attribution. Do not add instructions, headings or commentary. Follow the original language. A short sufficient source may remain unchanged.'

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def tactical(o, hy, ref, session, folder):
    ctx = o['ctx']
    parent = ctx['dispatcher']
    rev = o['rev']
    r2 = o['r2']
    from jsonschema import Draft7Validator
    meta = dict(duplicate_source_ids_removed=0, duplicate_candidate_ids_removed=0, literal_recoveries=[], pair_recoveries=0)
    local = o['r1']['patch_profile_context'](ctx, None, None, meta)

    class Private:

        def __getattr__(self, k):
            return getattr(parent, k)

        def runtime(self, root, pins):
            e, r1 = parent.runtime(root, pins)
            call = e.call

            def checked(s, state, key, system, payload, schema, validator):
                check(key.startswith(PROFILE + '/') and (not any((w in system.lower() for w in ('strategic recipient', 'operational recipient')))) and (payload.get('profile', PROFILE) == PROFILE), 'Unauthorized profile.')
                check(not {'article_reference', 'article_gpt4o_reference', 'historical_e08_strategic', 'simplification'}.intersection(payload), 'External reference in the prompt.')
                try:
                    return call(s, state, key, system, payload, schema, validator)
                except ValueError as err:
                    if key.endswith('/semantic_review') and str(err).startswith('Ungrounded semantic review:'):
                        return rev['repair_reference'](call, e, s, state, key, payload, schema, validator, meta['literal_recoveries'])
                    raise
                except RuntimeError as err:
                    if key != PROFILE + '/comparative_review' or str(err) != 'Unanchored comparative evidence':
                        raise
                    limited = r2['schema_for']({'format': schema}, payload['fixed_communications'])

                    def recheck(x):
                        Draft7Validator(schema).validate(x)
                        return validator(x)
                    meta['pair_recoveries'] += 1
                    return call(s, state, key, system + r2['ADD'], payload, limited, recheck)
            e.call = checked
            return (e, r1)
    local['dispatcher'] = Private()

    def save(data, label):
        pass
    result = o['code']['run_profile'](o['root'], local, hy, ref, o['resources'][0], session, save)
    result.update(rag=hy['comparison'], control=meta)
    return result

def configure_profile(ctx):
    ctx['r4']['GEN_SYSTEM'] = ctx['r4']['GEN_SYSTEM'].replace('strategic recipient', 'tactical recipient') + '\n' + TACTICAL
    ctx['r2']['PAIR_SYSTEM'] = ctx['r2']['PAIR_SYSTEM'].replace('strategic recipient', 'tactical recipient')
    return ctx
