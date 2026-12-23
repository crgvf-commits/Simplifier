PROFILE = 'strategic'

def check(ok, message):
    if not ok:
        raise RuntimeError(message)

def strategic(o, hy, ref, session, folder):
    ctx = o['ctx']
    parent = ctx['dispatcher']
    rev = o['rev']
    r2 = o['r2']
    from jsonschema import Draft7Validator
    meta = dict(duplicate_source_ids_removed=0, duplicate_candidate_ids_removed=0, literal_recoveries=[], pair_recoveries=0)
    local = o['r1']['patch_profile_context'](ctx, None, None, meta)
    common = hy['hybrid_common']
    clean = o['code']['literal_inventory'](common['semantic_inventory'], common['source'])
    profile_inv = ctx['r4']['inventory_for_profile'](clean)
    parents = ctx['r4']['critical_inventory'](profile_inv, common['source'])
    scope = o['code']['applicability'](common['source'], hy['confirmed_glossary_delivery'][PROFILE])

    class Private:

        def __getattr__(self, k):
            return getattr(parent, k)

        def runtime(self, root, pins):
            e, r1 = parent.runtime(root, pins)
            call = e.call

            def checked(s, state, key, system, payload, schema, validator):
                check(key.startswith(PROFILE + '/') and (not any((w in system.lower() for w in ('technical recipient', 'operational recipient', 'tactical recipient')))) and (payload.get('profile', PROFILE) == PROFILE), 'Unauthorized profile.')
                check(not {'article_reference', 'article_gpt4o_reference', 'historical_e08_strategic', 'simplification'}.intersection(payload), 'External reference in the prompt.')

                def inspect_fields(value):
                    if isinstance(value, dict):
                        # The exclusion list includes the literal field names of the archived inputs.
                        check(not set(value).intersection({'article_reference', 'article_gpt4o_reference', 'historical_e08_strategic', 'simplification', 'artigo', 'r4', 'outros_perfis', 'chave_avaliacao'}), 'External reference.')
                        for v in value.values():
                            inspect_fields(v)
                    elif isinstance(value, (list, tuple)):
                        for v in value:
                            inspect_fields(v)
                inspect_fields(payload)
                knowledge = hy['confirmed_glossary_delivery'][PROFILE]
                if key.endswith(('/generation', '/gradual_review', '/comparative_review')):
                    system += '\n' + o['code']['SCOPE58']
                    payload = {**payload, 'source_scope': scope}
                if key.endswith('/generation'):
                    check(payload['confirmed_glossary_for_pilot'] == knowledge, 'Incomplete glossary input during generation.')
                if '/contextual_grounding/' in key or key.endswith(('/semantic_review', '/source_coverage')):
                    system += '\n' + o['code']['CONTEXT' if '/contextual_grounding/' in key else 'SEMANTICS']
                    payload = {**payload, 'confirmed_concepts_for_meaning_only': o['code']['concepts'](knowledge)}
                if key.endswith('/gradual_review'):
                    system += '\n' + o['code']['RUBRIC']
                    check(payload['confirmed_glossary_for_pilot'] == knowledge, 'Incomplete glossary input during evaluation.')
                if key.endswith('/comparative_review'):
                    system += '\n' + o['code']['COMPARE']
                o['code']['verify_input'](key, payload, clean, profile_inv, parents, common['source'])
                try:
                    return call(s, state, key, system, payload, schema, validator)
                except ValueError as err:
                    if key.endswith('/semantic_review') and str(err).startswith('Ungrounded semantic review:'):
                        return rev['repair_reference'](call, e, s, state, key, payload, schema, validator, meta['literal_recoveries'])
                    raise
                except RuntimeError as err:
                    if not key.endswith('/comparative_review') or str(err) != 'Unanchored comparative evidence':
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
