"""Synthetic review policy regressions at the approved composite/publication seam."""
import copy
from pathlib import Path
import sys
import tempfile
import tracemalloc
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import calendar_import as workflow
import composite_transcript as composite


HEADER = '''---
type: source
source:
  - PROVIDER
---

# Transcript: Synthetic review

## Metadata

- Meeting date: 2026-08-01
- Started: 2026-08-01T09:00:00Z
- Ended: 2026-08-01T10:00:00Z
- Participants: Unknown

## Transcript

'''


def ref(component, entry, start, end):
    return dict(component_id=component, entry_index=entry, start=start, end=end)


class ReconciliationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / 'project'
        self.project.mkdir()
        self.recipe_path = self.root / 'recipe.md'
        self.review_path = self.root / 'review.md'
        self.derived = self.root / 'derived.md'
        components = []
        for identifier, provider, speech in (
                ('g', 'granola', 'Unknown: Нет, 15.\n'),
                ('o', 'obs', 'Unknown: Нет, 50.\n\nUnknown: Хвост.\n')):
            path = self.root / f'{identifier}.md'
            path.write_text(HEADER.replace('PROVIDER', provider) + speech)
            components.append(dict(id=identifier, provider=provider, path=str(path),
                                   sha256=composite.sha(path.read_bytes())))
        self.derived.write_text(HEADER.replace('PROVIDER', 'composite') + 'Unknown: Нет, 15. Хвост.\n')
        self.recipe = dict(version=2, kind='meeting-composite-recipe', scope=dict(project='synthetic', domain='testing', team='example'),
                           derived_path=str(self.derived), derived_sha256=composite.sha(self.derived.read_bytes()),
                           components=components,
                           turns=[dict(speaker='Unknown', join=' ', parts=[ref('g', 0, 0, 8), ref('o', 1, 0, 6)])])
        self.review = dict(version=1, kind='meeting-transcript-review', regions=[
            dict(**ref('g', 0, 0, 8), disposition='selected', reason='preferred source', alignment_id='a'),
            dict(**ref('o', 0, 0, 8), disposition='alternative', reason='aligned alternative', alignment_id='a'),
            dict(**ref('o', 1, 0, 6), disposition='selected', reason='closing supplement', alignment_id='b')],
            alignments=[dict(id='a', candidates=[dict(**ref('g', 0, 0, 8), usable=True),
                                               dict(**ref('o', 0, 0, 8), usable=True)],
                             selected=[ref('g', 0, 0, 8)], basis='granola-priority', reason='operator aligned'),
                        dict(id='b', candidates=[dict(**ref('o', 1, 0, 6), usable=True)],
                             selected=[ref('o', 1, 0, 6)], basis='complementary', reason='missing closing')])

    def prepare(self):
        self.review_path.write_text(workflow.markdown(self.review, 'Synthetic review'))
        self.recipe['review'] = dict(path=str(self.review_path), sha256=composite.sha(self.review_path.read_bytes()))
        self.recipe_path.write_text(workflow.markdown(self.recipe, 'Synthetic recipe'))
        return composite.prepare_recipe(self.recipe_path)

    def test_review_coverage_and_reviewer_assertions_reach_speech_free_publication_preview(self):
        binding = self.prepare()
        report = binding['review']
        self.assertEqual(report['dependency']['path'], str(self.review_path))
        self.assertEqual(report['dependency']['sha256'], composite.sha(self.review_path.read_bytes()))
        self.assertEqual(report['summary']['components'], [
            dict(id='g', selected=7, alternative=0, excluded=0, literal=0),
            dict(id='o', selected=6, alternative=7, excluded=0, literal=0)])
        self.assertEqual(report['summary']['coverage'], 'source-characters-accounted')
        self.assertFalse(report['summary']['audio_completeness_verified'])
        plan = composite.prepare_publication(self.project, self.project / 'transcript.md', binding, archive_key='synthetic')
        preview = composite.publication_markdown(plan)
        self.assertIn('reviewer-asserted', preview)
        self.assertNotIn('Нет, 15.', preview)
        self.assertNotIn('Хвост.', preview)
        self.assertEqual(composite.validate_recipe(binding), self.derived.read_bytes())

    def test_coverage_refuses_omissions_overlap_false_selection_and_missing_reasons(self):
        original = copy.deepcopy(self.review)
        mutations = [
            lambda r: r['regions'].pop(),
            lambda r: r['regions'].append(copy.deepcopy(r['regions'][0])),
            lambda r: r['regions'][1].update(disposition='selected'),
            lambda r: r['regions'][1].update(disposition='excluded', reason=''),
            lambda r: r['regions'][0].update(entry_index=True),
            lambda r: r['regions'][0].update(end=99),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                self.review = copy.deepcopy(original)
                mutate(self.review)
                with self.assertRaises(composite.Error):
                    self.prepare()

    def select_obs_alternative(self):
        # Keep both providers while independently testing the aligned amount choice.
        granola = Path(self.recipe['components'][0]['path'])
        granola.write_text(granola.read_text() + '\nUnknown: Да.\n')
        self.recipe['components'][0]['sha256'] = composite.sha(granola.read_bytes())
        self.recipe['turns'][0]['parts'] = [ref('o', 0, 0, 8), ref('o', 1, 0, 6), ref('g', 1, 0, 3)]
        self.derived.write_text(HEADER.replace('PROVIDER', 'composite') + 'Unknown: Нет, 50. Хвост. Да.\n')
        self.recipe['derived_sha256'] = composite.sha(self.derived.read_bytes())
        self.review['regions'][0]['disposition'] = 'alternative'
        self.review['regions'][1]['disposition'] = 'selected'
        self.review['regions'].append(dict(**ref('g', 1, 0, 3), disposition='selected', reason='continuation', alignment_id='c'))
        self.review['alignments'][0]['selected'] = [ref('o', 0, 0, 8)]
        self.review['alignments'].append(dict(id='c', candidates=[dict(**ref('g', 1, 0, 3), usable=True)],
                                            selected=[ref('g', 1, 0, 3)], basis='granola-priority', reason='preferred'))

    def test_usable_granola_cannot_be_displaced_by_complement_or_fluency(self):
        self.select_obs_alternative()
        for basis in ('complementary', 'more-fluent', 'majority-vote', 'granola-priority', 'evidenced-repair', 'approved-rule'):
            with self.subTest(basis=basis):
                self.review['alignments'][0]['basis'] = basis
                with self.assertRaises(composite.Error):
                    self.prepare()

    def test_literal_uncertainty_is_nonblocking_but_meeting_boundary_is_not(self):
        self.review['regions'][0]['disposition'] = 'literal'
        self.review['issues'] = [dict(kind='lexical-uncertainty', disposition='retain-literal',
                                      refs=[ref('g', 0, 0, 8)], reason='unknown token retained')]
        binding = self.prepare()
        self.assertIn('literal-lexical-uncertainty', binding['review']['summary']['warnings'])
        self.assertEqual(composite.validate_recipe(binding), self.derived.read_bytes())
        self.review['issues'][0]['refs'] = [ref('o', 0, 0, 8)]
        with self.assertRaises(composite.Error):
            self.prepare()
        self.review['issues'][0].update(kind='meeting-boundary', refs=[ref('g', 0, 0, 8)])
        with self.assertRaises(composite.Error):
            self.prepare()
        self.review['issues'][0]['disposition'] = 'resolved-by-user'
        with self.assertRaises(composite.Error):
            self.prepare()
        self.review['issues'][0]['resolution'] = dict(decision_id='human-confirmed-scope',
            actor='human:synthetic-user', authority='source-scope', status='approved')
        report = self.prepare()['review']
        self.assertEqual(report['evidence']['issues'][0]['resolution']['claim'], 'host-attested-not-proof')
        self.review['issues'][0]['resolution']['actor'] = 'agent:self'
        with self.assertRaises(composite.Error):
            self.prepare()

    def test_actual_aligned_evidence_permits_explicit_repair_without_truth_claim(self):
        self.select_obs_alternative()
        alignment = self.review['alignments'][0]
        alignment.update(basis='evidenced-repair', evidence=[ref('o', 0, 0, 8)])
        binding = self.prepare()
        self.assertEqual(binding['review']['evidence']['alignments'][0]['basis'], 'evidenced-repair')
        self.assertEqual(binding['review']['evidence']['alignments'][0]['claim'], 'reviewer-asserted')
        alignment['evidence'] = [ref('o', 1, 0, 6)]
        with self.assertRaisesRegex(composite.Error, 'aligned'):
            self.prepare()

    def test_adjoining_parts_and_whitespace_only_coverage_gaps_are_permitted(self):
        self.recipe['turns'][0]['parts'][:1] = [ref('g', 0, 0, 4),
                                              dict(**ref('g', 0, 4, 8), separator_before='')]
        first = self.review['regions'][0]
        first['end'] = 4
        self.review['regions'].append(dict(first, start=5, end=8))
        binding = self.prepare()
        self.assertEqual(binding['review']['summary']['components'][0]['selected'], 7)
        self.assertEqual(composite.validate_recipe(binding), self.derived.read_bytes())

    def test_explicit_exclusions_require_reason_and_stay_in_bound_review(self):
        self.review['regions'][1].update(disposition='excluded', reason='operator identified restart duplicate')
        binding = self.prepare()
        self.assertEqual(binding['review']['summary']['components'][1]['excluded'], 7)
        self.assertEqual(binding['review']['evidence']['regions'][1],
                         dict(**ref('o', 0, 0, 8), disposition='excluded', alignment_id='a', reason_record='pinned-review'))
        self.review['regions'][1]['reason'] = ' '
        with self.assertRaises(composite.Error):
            self.prepare()

    def test_optional_text_anchors_locate_unicode_sources_without_rewriting_speech(self):
        granola, obs = [Path(item['path']) for item in self.recipe['components']]
        granola.write_text(HEADER.replace('PROVIDER', 'granola') + 'Unknown: Ёлка обсуждает проект. Нет, 15.\n')
        obs.write_text(HEADER.replace('PROVIDER', 'obs') + 'Unknown: елка обсуждает проект. Нет, 50.\n\nUnknown: Хвост.\n')
        for item in self.recipe['components']:
            item['sha256'] = composite.sha(Path(item['path']).read_bytes())
        self.derived.write_text(HEADER.replace('PROVIDER', 'composite') + 'Unknown: Ёлка обсуждает проект. Нет, 15. Хвост.\n')
        self.recipe['derived_sha256'] = composite.sha(self.derived.read_bytes())
        self.recipe['turns'][0]['parts'][0]['end'] = 31
        for region in self.review['regions'][:2]:
            region['end'] = 31
        alignment = self.review['alignments'][0]
        for candidate in alignment['candidates']:
            candidate['end'] = 31
        alignment['selected'][0]['end'] = 31
        self.review['suggest_anchors'] = True
        binding = self.prepare()
        suggestions = binding['review']['suggestions']
        self.assertEqual(suggestions['base_component'], 'g')
        self.assertEqual(suggestions['claim'], 'text-locators-not-recognition-truth')
        anchors = [item for item in suggestions['pairs'][0]['regions'] if item['kind'] == 'anchor']
        self.assertEqual(anchors[0]['base'], [ref('g', 0, 0, 26)])
        self.assertEqual(anchors[0]['other'], [ref('o', 0, 0, 26)])
        self.assertTrue(suggestions['pairs'][0]['regions'][-1]['kind'] == 'difference')
        self.assertIn('Ёлка обсуждает проект.', composite.validate_recipe(binding).decode())
        preview = composite.publication_markdown(composite.prepare_publication(
            self.project, self.project / 'transcript.md', binding, archive_key='synthetic'))
        self.assertNotIn('обсуждает', preview)

    def test_review_dependency_hash_drift_symlink_and_source_root_refused(self):
        binding = self.prepare()
        self.review_path.write_text(self.review_path.read_text().replace('preferred source', 'different decision'))
        with self.assertRaisesRegex(composite.Error, 'hash'):
            composite.validate_recipe(binding)
        self.prepare()
        saved = self.root / 'saved-review.md'
        self.review_path.rename(saved)
        self.review_path.symlink_to(saved)
        with self.assertRaises((composite.Error, OSError)):
            composite.prepare_recipe(self.recipe_path)
        self.review_path.unlink()
        saved.rename(self.review_path)
        source_root = self.root / 'sources'
        source_root.mkdir()
        target = source_root / 'review.md'
        target.write_bytes(self.review_path.read_bytes())
        self.recipe['review']['path'] = str(target)
        self.recipe_path.write_text(workflow.markdown(self.recipe, 'Synthetic recipe'))
        with self.assertRaises(composite.Error):
            composite.prepare_recipe(self.recipe_path, roots=(source_root,))

    def test_same_bytes_review_replacement_invalidates_approval_and_primary_cannot_be_review(self):
        binding = self.prepare()
        replacement = self.root / 'replacement.md'
        replacement.write_bytes(self.review_path.read_bytes())
        replacement.replace(self.review_path)
        with self.assertRaisesRegex(composite.Error, 'changed'):
            composite.validate_recipe(binding)
        self.review_path = self.project / 'transcript.md'
        binding = self.prepare()
        with self.assertRaisesRegex(composite.Error, 'immutable'):
            composite.prepare_publication(self.project, self.review_path, binding, archive_key='synthetic', allow_promotion=True)

    def test_sparse_alignment_unions_preserve_adjacency_gaps_and_overlap_checks(self):
        alignment = self.review['alignments'][0]
        # Unsorted touching candidates still cover the complete original span.
        alignment['candidates'] = [dict(**ref('g', 0, start, end), usable=True)
                                   for start, end in ((4, 8), (0, 2), (2, 4))]
        alignment['candidates'].append(dict(**ref('o', 0, 0, 8), usable=True))
        alignment['selected'] = [ref('g', 0, 0, 4), ref('g', 0, 4, 8)]
        binding = self.prepare()
        self.assertEqual(binding['review']['evidence']['alignments'][0]['selected'], alignment['selected'])
        # Even an overlap consisting only of whitespace remains an overlap.
        alignment['selected'] = [ref('g', 0, 0, 5), ref('g', 0, 4, 8)]
        with self.assertRaisesRegex(composite.Error, 'overlap'):
            self.prepare()
        # Candidate containment, unlike meaningful coverage equivalence, must
        # include every character of a declared selected span, including spaces.
        alignment['candidates'] = [dict(**ref('g', 0, start, end), usable=True)
                                   for start, end in ((0, 4), (5, 8))]
        alignment['candidates'].append(dict(**ref('o', 0, 0, 8), usable=True))
        alignment['selected'] = [ref('g', 0, 0, 8)]
        with self.assertRaisesRegex(composite.Error, 'candidate span'):
            self.prepare()

    def test_many_small_alignments_share_one_large_entry_with_bounded_memory(self):
        # 180 local groups in ONE long original entry: entry-keyed bytearrays
        # are not sparse enough. Only the three global accounting masks may be O(N).
        group_count, padding_size = 180, 120_000
        speech = 'word ' * group_count
        granola_text = speech + 'x' * padding_size
        granola = Path(self.recipe['components'][0]['path'])
        granola.write_text(HEADER.replace('PROVIDER', 'granola') + 'Unknown: ' + granola_text + '\n')
        obs = Path(self.recipe['components'][1]['path'])
        obs.write_text(HEADER.replace('PROVIDER', 'obs') + 'Unknown: Хвост.\n')
        for component in self.recipe['components']:
            component['sha256'] = composite.sha(Path(component['path']).read_bytes())
        self.derived.write_text(HEADER.replace('PROVIDER', 'composite') + 'Unknown: ' + speech + 'Хвост.\n')
        self.recipe['derived_sha256'] = composite.sha(self.derived.read_bytes())
        self.recipe['turns'][0]['parts'] = []
        self.review['regions'], self.review['alignments'] = [], []
        for index in range(group_count):
            span = ref('g', 0, index * 5, index * 5 + 4)
            identifier = f'local-{index}'
            self.recipe['turns'][0]['parts'].append(span)
            self.review['regions'].append(dict(span, disposition='selected', reason='synthetic local selection', alignment_id=identifier))
            self.review['alignments'].append(dict(id=identifier, candidates=[dict(span, usable=True)],
                selected=[span], basis='granola-priority', reason='synthetic local alignment'))
        self.review['regions'].extend([
            dict(**ref('g', 0, len(speech), len(granola_text)), disposition='excluded', reason='synthetic unrelated recording'),
            dict(**ref('o', 0, 0, 6), disposition='selected', reason='synthetic supplement', alignment_id='tail')])
        self.recipe['turns'][0]['parts'].append(ref('o', 0, 0, 6))
        self.review['alignments'].append(dict(id='tail', candidates=[dict(**ref('o', 0, 0, 6), usable=True)],
            selected=[ref('o', 0, 0, 6)], basis='complementary', reason='synthetic supplement'))
        # Fixture construction/serialization is outside measurement; preparation,
        # parsing, hash checks and review reporting are all INSIDE the public seam.
        self.review_path.write_text(workflow.markdown(self.review, 'Synthetic scaling review'))
        self.recipe['review'] = dict(path=str(self.review_path), sha256=composite.sha(self.review_path.read_bytes()))
        self.recipe_path.write_text(workflow.markdown(self.recipe, 'Synthetic scaling recipe'))
        tracemalloc.start()
        try:
            binding = composite.prepare_recipe(self.recipe_path)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        print(f'\nreconciliation scaling peak: {peak:,} bytes ({group_count + 1} groups; {len(granola_text) + 6:,} source characters)')
        self.assertLess(peak, 20 * 1024 * 1024,
                        'local alignment storage must scale with referenced intervals, not groups times source characters')
        self.assertEqual(len(binding['review']['evidence']['alignments']), group_count + 1)
        self.assertEqual(binding['review']['summary']['components'][0],
                         dict(id='g', selected=720, alternative=0, excluded=padding_size, literal=0))


if __name__ == '__main__':
    unittest.main()
