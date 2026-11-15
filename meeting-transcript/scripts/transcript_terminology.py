"""Exact, scoped lexical exceptions; approval records are claims, not host consent.

Markdown/TOML dictionaries and all supporting files are pinned by the composite
reader. Nothing here acquires sources, infers words, or authorizes publication.
"""
from __future__ import annotations

import re
import unicodedata

import meeting_transcript as canonical

Error = canonical.MeetingError


def scope(value):
    if (not isinstance(value, dict) or set(value) != {'project', 'domain', 'team'}
            or not all(isinstance(item, str) and item.strip() for item in value.values())):
        raise Error('terminology scope requires project, domain and team')
    return value


def prepare(reference, recipe_scope, components, read_regular, exact_fields, parse_document):
    scope(recipe_scope)
    exact_fields(reference, ('path', 'sha256'))
    raw, dependency = read_regular(reference['path'])
    if dependency['sha256'] != reference['sha256']:
        raise Error('terminology dictionary hash mismatch')
    data = parse_document(raw, 'terminology')
    exact_fields(data, ('version', 'kind', 'terms', 'variants', 'confusions', 'approvals', 'spelling_evidence', 'rules'))
    if type(data['version']) is not int or data['version'] != 1 or data['kind'] != 'meeting-terminology':
        raise Error('unsupported terminology dictionary')
    tables = {}
    for name in ('terms', 'variants', 'confusions', 'approvals', 'spelling_evidence', 'rules'):
        rows = data[name]
        if not isinstance(rows, list):
            raise Error('terminology relationships require arrays')
        table = {}
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not row['id'] or row['id'] in table:
                raise Error('terminology relationship IDs must be unique')
            table[row['id']] = row
        tables[name] = table
    fields = {
        'terms': ('id', 'canonical', 'meaning', 'scope'),
        'variants': ('id', 'term_id', 'surface'),
        'confusions': ('id', 'term_id', 'surface', 'witness'),
        'approvals': ('id', 'status', 'actor', 'authority', 'path', 'sha256'),
        'spelling_evidence': ('id', 'path', 'sha256'),
        'rules': ('id', 'version', 'status', 'operation', 'confusion_id', 'term_id', 'target',
                  'approval_id', 'spelling_evidence_id', 'scope', 'required_context',
                  'forbidden_context', 'counterexamples'),
    }
    for name, table in tables.items():
        for row in table.values():
            exact_fields(row, fields[name])
            if name == 'confusions':
                exact_fields(row['witness'], ('component_id', 'entry_index', 'start', 'end', 'quote', 'sha256'))
            if name == 'rules':
                for field in ('required_context', 'forbidden_context', 'counterexamples'):
                    if not isinstance(row[field], list) or not all(isinstance(g, str) and g.strip() for g in row[field]):
                        raise Error('terminology context guards require nonempty literal strings')
                if not row['required_context']:
                    raise Error('terminology rules require explicit required context')
    dependencies = [dependency]
    approval_records = {}
    for name in ('approvals', 'spelling_evidence'):
        for row in tables[name].values():
            record_raw, dep = read_regular(row['path'])
            if name == 'approvals':
                record = parse_document(record_raw, 'terminology approval record')
                exact_fields(record, ('version', 'kind', 'id', 'actor', 'authority', 'status', 'rules'))
                if (type(record['version']) is not int or record['version'] != 1
                        or record['kind'] != 'meeting-terminology-approval'
                        or not isinstance(record['rules'], list)):
                    raise Error('unsupported terminology approval record')
                approval_records[row['id']] = record
            if dep['sha256'] != row['sha256']:
                raise Error('terminology evidence/approval hash mismatch')
            dependencies.append(dep)
    return dict(tables=tables, scope=recipe_scope, components=components, approval_records=approval_records), dict(dependencies=dependencies, applied=[])


def apply(state, part, text, component_hash):
    tables = state['tables']
    try:
        rule = tables['rules'][part['rule_id']]
        term = tables['terms'][rule['term_id']]
        confusion = tables['confusions'][rule['confusion_id']]
        approval = tables['approvals'][rule['approval_id']]
        tables['spelling_evidence'][rule['spelling_evidence_id']]
    except KeyError as exc:
        raise Error('unknown terminology relationship') from exc
    if rule['status'] != 'approved' or approval['status'] != 'approved':
        raise Error('terminology rule and approval must currently be approved')
    if type(rule['version']) is not int or type(part['rule_version']) is not int or rule['version'] != part['rule_version']:
        raise Error('terminology rule version mismatch')
    if scope(rule['scope']) != state['scope'] or scope(term['scope']) != state['scope']:
        raise Error('terminology rule scope mismatch')
    if rule['operation'] != 'lexical' or confusion['term_id'] != term['id'] or rule['target'] != term['canonical']:
        raise Error('terminology rule must name its confusion and exact canonical target')
    # Deliberately narrow first-release operation: one Unicode letter token only.
    # Phrase expansion, numbers, dates, negation and editorial syntax are never
    # legitimized by an approval record. Multiword/name policies need a new contract.
    protected = {'не', 'нет', 'ни', 'not', 'no', 'never', 'январь', 'февраль', 'март',
                 'апрель', 'май', 'июнь', 'июль', 'август', 'сентябрь', 'октябрь',
                 'ноябрь', 'декабрь', 'сегодня', 'завтра', 'вчера', 'january', 'february',
                 'march', 'april', 'may', 'june', 'july', 'august', 'september',
                 'october', 'november', 'december', 'today', 'tomorrow', 'yesterday',
                 'ноль', 'нуль', 'один', 'одна', 'одно', 'два', 'две', 'три', 'четыре',
                 'пять', 'шесть', 'семь', 'восемь', 'девять', 'десять', 'сто', 'тысяча',
                 'миллион', 'миллиард', 'zero', 'one', 'two', 'three', 'four', 'five',
                 'six', 'seven', 'eight', 'nine', 'ten', 'hundred', 'thousand', 'million',
                 'понедельник', 'вторник', 'среда', 'четверг', 'пятница', 'суббота',
                 'воскресенье', 'monday', 'tuesday', 'wednesday', 'thursday', 'friday',
                 'saturday', 'sunday'}
    for token in (confusion['surface'], rule['target']):
        if (not isinstance(token, str) or not token or not all(c.isalpha() for c in token)
                or token.casefold() in protected):
            raise Error('terminology only permits lexical tokens, not expansion, facts or editorial markers')
    start, end = part['start'], part['end']
    def word(character):
        return character == '_' or unicodedata.category(character)[0] in 'LNM'
    if (start and word(text[start - 1])) or (end < len(text) and word(text[end])):
        raise Error('terminology occurrence must respect a Unicode word boundary')
    original = text[start:end]
    if any(variant['surface'].casefold() == original.casefold() for variant in tables['variants'].values()):
        raise Error('legitimate variant must be retained literally')
    if original != part['expected'] or original != confusion['surface'] or part['output'] != rule['target']:
        raise Error('terminology expected occurrence or exact target mismatch')
    def contains(guard):
        return any((not m.start() or not word(text[m.start() - 1])) and
                   (m.end() == len(text) or not word(text[m.end()]))
                   for m in re.finditer(re.escape(guard), text))
    if not all(contains(guard) for guard in rule['required_context']) or any(contains(guard) for guard in rule['forbidden_context'] + rule['counterexamples']):
        raise Error('terminology context guard mismatch')
    witness = confusion['witness']
    if (not isinstance(witness['component_id'], str) or
            any(type(witness[field]) is not int or witness[field] < 0 for field in ('entry_index', 'start', 'end'))):
        raise Error('terminology origin witness requires exact nonnegative integer coordinates')
    try:
        source = state['components'][witness['component_id']]['transcript'][witness['entry_index']]['text']
    except (KeyError, IndexError, TypeError) as exc:
        raise Error('invalid terminology origin witness') from exc
    if (witness['sha256'] != component_hash[witness['component_id']] or
            type(witness['start']) is not int or type(witness['end']) is not int or
            not 0 <= witness['start'] < witness['end'] <= len(source) or
            source[witness['start']:witness['end']] != witness['quote'] or witness['quote'] != original):
        raise Error('terminology origin witness hash/span mismatch')
    if not isinstance(approval.get('actor'), str) or not approval['actor'].startswith('human:') or not approval['actor'][6:]:
        raise Error('terminology approval requires an identified human claim; host approval is still required')
    if approval['authority'] == 'occurrence':
        if any(witness[field] != part[field] for field in ('component_id', 'entry_index', 'start', 'end')):
            raise Error('single occurrence approval cannot authorize another occurrence')
    elif approval['authority'] != 'reusable':
        raise Error('terminology approval authority must be occurrence or reusable')
    record = state['approval_records'][approval['id']]
    if (any(record[field] != approval[field] for field in ('id', 'actor', 'authority', 'status'))
            or rule not in record['rules']):
        raise Error('terminology approval record does not bind this exact current rule')
    return part['output']
