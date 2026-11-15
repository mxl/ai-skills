"""Pinned external review and source-character accounting, never speech rewriting.

Public prepare_review(reference, recipe, components, *, roots=()) is called by
composite.prepare_recipe after exact-span validation. reference is {path,sha256};
components maps IDs to parsed canonical originals. Offsets are half-open Unicode
code points in canonical turn text, including parts with approved rule_id.

Review Markdown contains one heading and one TOML fence. Header version=1,
kind='meeting-transcript-review'. regions: [{component_id,entry_index,start,end,
disposition,reason,alignment_id?}], where disposition is selected, alternative,
excluded or literal. alignments: [{id,candidates:[span+usable],selected:[span],
basis,reason,evidence?:[span]}]. issues optionally contains [{kind,disposition,
refs:[span],reason,resolution?}]. Every non-whitespace source character needs one
region. Selected/literal regions describe original recipe selections, never the
lexically transformed output. Splits at adjoining parts are permitted.

The return value is {dependency:{path,sha256,snapshot},summary,evidence}. Core
must include dependency in primary-independence checks and re-prepare at publish.
Evidence contains source locators/dispositions, alignment bases/candidates and
issue decisions, but no source speech or free-form reviewer reasons. Reasons
remain in the pinned review. Counts are non-whitespace Unicode characters.
Alignment and reasons are reviewer assertions, not mechanically proven semantics
or audio-completeness claims.

A lexical-uncertainty issue may retain-literal only if all refs are actually
selected and have literal coverage. A meeting-boundary issue always blocks unless
disposition='resolved-by-user' has resolution={decision_id, actor='human:<id>',
authority='source-scope', status='approved'}. This is a host-attested decision
record in the hash-bound review, NOT independent evidence of human consent.
Other kinds/dispositions, including explicit block, fail closed. The caller's
host must obtain real approval; an agent must not manufacture these records.
"""
from __future__ import annotations

from collections import Counter
import difflib
import re

import composite_transcript as composite

Error = composite.Error
SPAN = ('component_id', 'entry_index', 'start', 'end')
DISPOSITIONS = ('selected', 'alternative', 'excluded', 'literal')


def _fields(value, required, optional=()):
    if not isinstance(value, dict) or set(required) - set(value) or set(value) - set(required) - set(optional):
        raise Error('invalid transcript review fields')


def _reason(value):
    if not isinstance(value, str) or not value.strip():
        raise Error('review decisions require an explicit reason')


def _span(value, components):
    if not isinstance(value, dict):
        raise Error('review requires a source span')
    for field in ('entry_index', 'start', 'end'):
        if type(value.get(field)) is not int or value[field] < 0:
            raise Error('review span indices must be nonnegative integers')
    identifier = value.get('component_id')
    if not isinstance(identifier, str) or identifier not in components:
        raise Error('invalid review component reference')
    try:
        text = components[identifier]['transcript'][value['entry_index']]['text']
    except IndexError as exc:
        raise Error('invalid review entry reference') from exc
    if not value['start'] < value['end'] <= len(text):
        raise Error('invalid review span bounds')
    return (identifier, value['entry_index'], value['start'], value['end'])


def _masks(components):
    return {(identifier, index): bytearray(len(entry['text']))
            for identifier, source in components.items()
            for index, entry in enumerate(source['transcript'])}


def _mark(masks, span):
    identifier, entry, start, end = span
    masks[identifier, entry][start:end] = b'\1' * (end - start)


def _contains(masks, span):
    identifier, entry, start, end = span
    return all(masks[identifier, entry][start:end])


def _interval_mark(intervals, span):
    """Union a span into sparse, sorted, disjoint per-entry half-open intervals."""
    identifier, entry, start, end = span
    merged = []
    for left, right in intervals.get((identifier, entry), ()):
        if right < start:
            merged.append((left, right))
        elif end < left:
            merged.append((start, end))
            start, end = left, right
        else:
            start, end = min(start, left), max(end, right)
    merged.append((start, end))
    intervals[identifier, entry] = merged


def _interval_contains(intervals, span):
    identifier, entry, start, end = span
    return any(left <= start and end <= right
               for left, right in intervals.get((identifier, entry), ()))


def _interval_overlaps(intervals, span):
    identifier, entry, start, end = span
    return any(left < end and start < right
               for left, right in intervals.get((identifier, entry), ()))


def _interval_differences(left, right):
    """Yield only the symmetric-difference ranges; never materialize source masks."""
    events = {}
    for intervals, flag in ((left, 1), (right, 2)):
        for start, end in intervals:
            events[start] = events.get(start, 0) ^ flag
            events[end] = events.get(end, 0) ^ flag
    previous, state = None, 0
    for position in sorted(events):
        if previous is not None and state in (1, 2):
            yield previous, position
        state ^= events[position]
        previous = position


def _public_span(span):
    return dict(zip(SPAN, span))


def _alignments(review, recipe, components, chosen):
    groups = {}
    reports = []
    bases = ('granola-priority', 'complementary', 'evidenced-repair', 'approved-rule', 'literal-retention')
    for alignment in review['alignments']:
        _fields(alignment, ('id', 'candidates', 'selected', 'basis', 'reason'), ('evidence',))
        identifier = alignment['id']
        if not isinstance(identifier, str) or not identifier or identifier in groups:
            raise Error('review alignment IDs must be unique nonempty strings')
        _reason(alignment['reason'])
        if alignment['basis'] not in bases:
            raise Error('unsupported alignment basis; voting and fluency are not evidence')
        if not isinstance(alignment['candidates'], list) or not alignment['candidates']:
            raise Error('alignment requires source candidates')
        candidate_intervals, selected_intervals = {}, {}
        candidates, selected = [], []
        for candidate in alignment['candidates']:
            _fields(candidate, (*SPAN, 'usable'))
            if type(candidate['usable']) is not bool:
                raise Error('alignment candidate usable must be an explicit boolean reviewer assertion')
            span = _span(candidate, components)
            candidates.append((span, candidate['usable']))
            _interval_mark(candidate_intervals, span)
        if not isinstance(alignment['selected'], list) or not alignment['selected']:
            raise Error('alignment requires selected original spans')
        for selection in alignment['selected']:
            _fields(selection, SPAN)
            span = _span(selection, components)
            if not _contains(chosen, span) or not _interval_contains(candidate_intervals, span):
                raise Error('alignment selection must be a chosen original candidate span')
            if _interval_overlaps(selected_intervals, span):
                raise Error('alignment selected spans overlap')
            _interval_mark(selected_intervals, span)
            selected.append(span)
        evidence = alignment.get('evidence', [])
        if not isinstance(evidence, list):
            raise Error('alignment evidence must be a list of source spans')
        evidence_spans = []
        for witness in evidence:
            _fields(witness, SPAN)
            span = _span(witness, components)
            if not _interval_contains(candidate_intervals, span):
                raise Error('repair evidence must refer to the aligned source candidates')
            evidence_spans.append(span)
        basis = alignment['basis']
        if basis == 'evidenced-repair' and not evidence_spans:
            raise Error('evidenced repair requires actual source evidence')
        rule_ids = sorted({part['rule_id'] for turn in recipe['turns'] for part in turn['parts']
                           if part.get('rule_id') and _interval_contains(selected_intervals, _span(part, components))})
        if basis == 'approved-rule' and not rule_ids:
            raise Error('approved-rule alignment requires an actual selected recipe rule_id')
        granola = [span for span, usable in candidates if usable and components[span[0]]['source'] == 'granola']
        if basis == 'granola-priority' and not granola:
            raise Error('granola-priority requires a usable Granola candidate')
        if any(not _interval_contains(selected_intervals, span) for span in granola) and basis != 'evidenced-repair':
            # A lexical rule transforms its selected original span. It never grants
            # permission to discard other usable Granola words in this alignment.
            raise Error('usable Granola candidate has priority over alternative wording')
        groups[identifier] = (candidate_intervals, selected_intervals)
        reports.append(dict(id=identifier, basis=basis, claim='reviewer-asserted',
                            candidates=[dict(**_public_span(span), usable=usable) for span, usable in candidates],
                            selected=[_public_span(span) for span in selected],
                            evidence=[_public_span(span) for span in evidence_spans], rule_ids=rule_ids))
    region_intervals = {identifier: {} for identifier in groups}
    for region in review['regions']:
        group = region.get('alignment_id')
        selected = region['disposition'] in ('selected', 'literal')
        if group is None and region['disposition'] == 'excluded':
            continue
        if not isinstance(group, str) or group not in groups:
            raise Error('selected/literal/alternative regions require a declared alignment_id')
        span = _span(region, components)
        candidates, selections = groups[group]
        if not _interval_contains(candidates, span):
            raise Error('coverage region must be in its alignment candidates')
        if selected:
            _interval_mark(region_intervals[group], span)
    for identifier, (_, selections) in groups.items():
        regions = region_intervals[identifier]
        for key in selections.keys() | regions.keys():
            text = components[key[0]]['transcript'][key[1]]['text']
            for start, end in _interval_differences(selections.get(key, ()), regions.get(key, ())):
                if any(not text[position].isspace() for position in range(start, end)):
                    raise Error('alignment selections must match its selected/literal coverage regions')
    return reports


def _issues(review, components, chosen):
    issues = review.get('issues', [])
    if not isinstance(issues, list):
        raise Error('review issues must be a list')
    reports, warnings = [], set()
    for issue in issues:
        _fields(issue, ('kind', 'disposition', 'refs', 'reason'), ('resolution',))
        _reason(issue['reason'])
        if not isinstance(issue['refs'], list) or not issue['refs']:
            raise Error('review issues require actual source references')
        spans = []
        for reference in issue['refs']:
            _fields(reference, SPAN)
            spans.append(_span(reference, components))
        kind, disposition = issue['kind'], issue['disposition']
        report = dict(kind=kind, disposition=disposition, refs=[_public_span(span) for span in spans])
        if disposition == 'block':
            raise Error('explicit review issue blocks publication')
        if kind == 'lexical-uncertainty' and disposition == 'retain-literal':
            if 'resolution' in issue or any(not _contains(chosen, span) for span in spans):
                raise Error('retained lexical uncertainty must actually be selected literally')
            literal_mask = _masks(components)
            for region in review['regions']:
                if region['disposition'] == 'literal':
                    _mark(literal_mask, _span(region, components))
            if any(not _contains(literal_mask, span) for span in spans):
                raise Error('lexical retain-literal issue requires literal coverage disposition')
            warnings.add('literal-lexical-uncertainty')
        elif kind == 'meeting-boundary' and disposition == 'resolved-by-user':
            resolution = issue.get('resolution')
            _fields(resolution, ('decision_id', 'actor', 'authority', 'status'))
            if (not isinstance(resolution['decision_id'], str) or not resolution['decision_id'].strip()
                    or not isinstance(resolution['actor'], str) or not resolution['actor'].startswith('human:')
                    or not resolution['actor'][6:].strip() or resolution['authority'] != 'source-scope'
                    or resolution['status'] != 'approved'):
                raise Error('meeting boundary requires an explicit human source-scope decision record')
            report['resolution'] = dict(resolution, claim='host-attested-not-proof')
            warnings.add('host-attested-source-scope-resolution')
        else:
            raise Error('unresolved meeting membership or unsupported review issue blocks publication')
        reports.append(report)
    return reports, sorted(warnings)


def alignment_candidates(components, *, minimum_anchor=3, maximum_tokens=100000):
    """Suggest text locators only; normalization never supplies output wording.

    Offsets point into original entries. Repeated anchors are explicitly ambiguous;
    differences are candidate comparisons, not evidence of missing/hallucinated speech.
    Large inputs are reported as skipped rather than silently truncated.
    """
    if (type(minimum_anchor) is not int or not 1 <= minimum_anchor <= 16
            or type(maximum_tokens) is not int or maximum_tokens < minimum_anchor):
        raise Error('invalid text anchor limits')
    if not components:
        raise Error('text anchors require canonical components')
    indexed = {}
    counts = {}
    for identifier, source in components.items():
        tokens = []
        for entry_index, entry in enumerate(source['transcript']):
            for match in re.finditer(r'\w+(?:[-’\x27]\w+)*', entry['text'], re.UNICODE):
                tokens.append((match[0].casefold().replace('ё', 'е'), entry_index, match.start(), match.end()))
                if len(tokens) > maximum_tokens:
                    break
            if len(tokens) > maximum_tokens:
                break
        indexed[identifier] = tokens
        values = [token[0] for token in tokens]
        counts[identifier] = Counter(tuple(values[i:i + minimum_anchor])
                                     for i in range(max(0, len(values) - minimum_anchor + 1)))
    base = min(components, key=lambda key: (
        components[key]['source'] != 'granola', -len(indexed[key]), key))

    def refs(identifier, start, end):
        tokens = indexed[identifier]
        spans = []
        for _, entry, begin, finish in tokens[start:end]:
            if spans and spans[-1]['entry_index'] == entry:
                spans[-1]['end'] = finish
            else:
                spans.append(dict(component_id=identifier, entry_index=entry, start=begin, end=finish))
        return spans

    pairs = []
    for other in sorted(components):
        if other == base:
            continue
        if len(indexed[base]) > maximum_tokens or len(indexed[other]) > maximum_tokens:
            pairs.append(dict(component_id=other, status='token-limit-exceeded', regions=[]))
            continue
        left = [token[0] for token in indexed[base]]
        right = [token[0] for token in indexed[other]]
        regions = []
        for tag, a1, a2, b1, b2 in difflib.SequenceMatcher(None, left, right, autojunk=True).get_opcodes():
            if tag == 'equal' and a2 - a1 < minimum_anchor:
                # Short coincidence is not promoted to an alignment anchor.
                regions.append(dict(kind='difference', base=refs(base, a1, a2),
                                    other=refs(other, b1, b2), reason='short-coincidence'))
            elif tag == 'equal':
                signature = tuple(left[a1:a1 + minimum_anchor])
                regions.append(dict(kind='anchor', base=refs(base, a1, a2), other=refs(other, b1, b2),
                                    repeated=counts[base][signature] > 1 or counts[other][signature] > 1))
            else:
                regions.append(dict(kind='difference', base=refs(base, a1, a2),
                                    other=refs(other, b1, b2), reason='unaligned-candidates'))
        pairs.append(dict(component_id=other, status='candidate-only', regions=regions))
    return dict(base_component=base, claim='text-locators-not-recognition-truth',
                comparison='unicode-casefold-yo-only', minimum_anchor=minimum_anchor,
                maximum_tokens=maximum_tokens, pairs=pairs)


def prepare_review(reference, recipe, components, *, roots=()):
    """Validate review against selected originals and return a speech-free binding."""
    _fields(reference, ('path', 'sha256'))
    composite.outside(reference['path'], roots)
    raw, dependency = composite.read_regular(reference['path'])
    if dependency['sha256'] != reference['sha256']:
        raise Error('transcript review hash mismatch')
    review = composite.parse_document(raw, 'transcript review')
    _fields(review, ('version', 'kind', 'regions', 'alignments'), ('issues', 'suggest_anchors'))
    if 'suggest_anchors' in review and type(review['suggest_anchors']) is not bool:
        raise Error('suggest_anchors must be an explicit boolean')
    if type(review['version']) is not int or review['version'] != 1 or review['kind'] != 'meeting-transcript-review':
        raise Error('unsupported transcript review')
    if not isinstance(review['regions'], list) or not isinstance(review['alignments'], list):
        raise Error('review regions and alignments must be lists')
    chosen = _masks(components)
    transformed = _masks(components)
    parts = [part for turn in recipe['turns'] for part in turn['parts']]
    for part in parts:
        span = _span(part, components)
        _mark(chosen, span)
        if 'rule_id' in part:
            _mark(transformed, span)
    covered = _masks(components)
    counts = {identifier: dict(id=identifier, **dict.fromkeys(DISPOSITIONS, 0)) for identifier in components}
    for region in review['regions']:
        _fields(region, (*SPAN, 'disposition', 'reason'), ('alignment_id',))
        _reason(region['reason'])
        span = _span(region, components)
        identifier, entry, start, end = span
        disposition = region['disposition']
        if disposition not in DISPOSITIONS:
            raise Error('unsupported review region disposition')
        if disposition == 'literal' and any(transformed[identifier, entry][start:end]):
            raise Error('literal coverage cannot contain a lexical transformation')
        if any(covered[identifier, entry][start:end]):
            raise Error('review coverage regions overlap')
        selected = disposition in ('selected', 'literal')
        if any(bool(value) != selected for value in chosen[identifier, entry][start:end]):
            raise Error('review region disposition differs from selected original spans')
        _mark(covered, span)
        text = components[identifier]['transcript'][entry]['text']
        counts[identifier][disposition] += sum(not char.isspace() for char in text[start:end])
    for (identifier, entry), mask in covered.items():
        text = components[identifier]['transcript'][entry]['text']
        if any(not char.isspace() and not accounted for char, accounted in zip(text, mask)):
            raise Error('review coverage omits meaningful source characters')
    alignments = _alignments(review, recipe, components, chosen)
    issues, warnings = _issues(review, components, chosen)
    regions = [dict({field: region[field] for field in (*SPAN, 'disposition', 'alignment_id') if field in region},
                    reason_record='pinned-review') for region in review['regions']]
    result = dict(dependency=dependency, summary=dict(
        coverage='source-characters-accounted', count_unit='non-whitespace-unicode-characters',
        components=list(counts.values()), warnings=warnings, alignment_claim='reviewer-asserted',
        audio_completeness_verified=False), evidence=dict(regions=regions, alignments=alignments, issues=issues))
    if review.get('suggest_anchors'):
        result['suggestions'] = alignment_candidates(components)
    return result
