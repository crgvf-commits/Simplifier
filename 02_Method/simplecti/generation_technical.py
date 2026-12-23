PROFILE = 'technical'

TECHNICAL = 'Write for a technical CTI reader. Use precise terminology and the confirmed technical glossary guidance. Keep all relevant technical details that the source supplies, including exact entity names, identifiers, values, version boundaries, conditions, relationships and qualifications. Organize them in clear sentences, retaining the distinction between observations and possibilities. Preserve the exact scope of each claim. Glossary definitions explain concepts but do not establish facts about a specific event. Where a mechanism or condition is absent from the source, leave it unspecified. Do not add procedures, examples, operational advice, mechanisms, indicators or new consequences. Keep the original language. A clear, sufficient original can remain unchanged.'

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def technical(o, hy, ref, session, folder):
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
                check(key.startswith(PROFILE + '/') and (not any((w in system.lower() for w in ('strategic recipient', 'operational recipient', 'tactical recipient')))) and (payload.get('profile', PROFILE) == PROFILE), 'Unauthorized profile.')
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
    ctx['r4']['GEN_SYSTEM'] = ctx['r4']['GEN_SYSTEM'].replace('strategic recipient', 'technical recipient') + '\n' + TECHNICAL
    ctx['r4']['GEN_SYSTEM'] = ctx['r4']['GEN_SYSTEM'].replace('Noncritical implementation details can be generalized or omitted if their relevant meaning remains and no fact is changed.', 'Preserve source-provided implementation details relevant to the technical reader.')
    ctx['r2']['PAIR_SYSTEM'] = ctx['r2']['PAIR_SYSTEM'].replace('strategic recipient', 'technical recipient')
    return ctx
