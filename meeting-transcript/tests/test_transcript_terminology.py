"""Synthetic terminology behavior at checked preparation/publication boundaries."""
import copy
import os
from pathlib import Path
import sys
import tempfile
import tomllib
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import composite_transcript as composite
import calendar_import as workflow
from test_calendar_import import CANONICAL


class TerminologyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.project = self.root / 'project'
        self.project.mkdir()
        self.primary = self.project / 'meeting' / 'transcript.md'
        self.recipe = self.root / 'recipe.md'
        self.review = self.root / 'review.md'
        self.dictionary = self.root / 'dictionary.md'
        self.approval = self.root / 'approval.md'
        self.approval.write_text('Human review batch: synthetic lexical exception.\n')
        self.spelling = self.root / 'spelling.md'
        self.spelling.write_text('Synthetic official spelling: UECRM\n')
        self.source_text = 'В проекте юсрм и юсрм.'
        self.start = self.source_text.index('юсрм')
        header = CANONICAL.split('## Transcript\n\n')[0]
        self.granola = self.root / 'granola.md'
        self.obs = self.root / 'obs.md'
        self.derived = self.root / 'derived.md'
        self.granola.write_text(header.replace('  - amanu', '  - granola') + '## Transcript\n\nUnknown: ' + self.source_text + '\n')
        self.obs.write_text(header.replace('  - amanu', '  - obs') + '## Transcript\n\nUnknown: Готово.\n')
        self.derived.write_text(header.replace('  - amanu', '  - composite') + '## Transcript\n\nUnknown: В проекте UECRM и юсрм. Готово.\n')
        self.scope = dict(project='synthetic', domain='crm', team='it')
        witness = dict(component_id='g', entry_index=0, start=self.start, end=self.start + 4,
                       quote='юсрм', sha256=composite.sha(self.granola.read_bytes()))
        self.data = dict(version=1, kind='meeting-terminology',
                         terms=[dict(id='crm', canonical='UECRM', meaning='Synthetic CRM', scope=self.scope)],
                         variants=[dict(id='slang', term_id='crm', surface='срэм')],
                         confusions=[dict(id='asr', term_id='crm', surface='юсрм', witness=witness)],
                         approvals=[dict(id='batch', status='approved', actor='human:fixture',
                                         authority='reusable', path=str(self.approval), sha256=composite.sha(self.approval.read_bytes()))],
                         spelling_evidence=[dict(id='official', path=str(self.spelling), sha256=composite.sha(self.spelling.read_bytes()))],
                         rules=[dict(id='repair', version=1, status='approved', operation='lexical',
                                     confusion_id='asr', term_id='crm', target='UECRM', approval_id='batch',
                                     spelling_evidence_id='official', scope=self.scope,
                                     required_context=['В проекте'], forbidden_context=['другой'], counterexamples=['срэм'])])
        self.write_approval()
        self.spec = dict(version=2, kind='meeting-composite-recipe', scope=self.scope,
                         terminology=dict(path=str(self.dictionary), sha256=''),
                         derived_path=str(self.derived), derived_sha256=composite.sha(self.derived.read_bytes()),
                         components=[dict(id='g', provider='granola', path=str(self.granola), sha256=composite.sha(self.granola.read_bytes())),
                                     dict(id='o', provider='obs', path=str(self.obs), sha256=composite.sha(self.obs.read_bytes()))],
                         turns=[dict(speaker='Unknown', join='', parts=[
                             dict(component_id='g', entry_index=0, start=0, end=self.start),
                             dict(component_id='g', entry_index=0, start=self.start, end=self.start+4,
                                  rule_id='repair', rule_version=1, expected='юсрм', output='UECRM'),
                             dict(component_id='g', entry_index=0, start=self.start+4, end=len(self.source_text)),
                             dict(component_id='o', entry_index=0, start=0, end=7, separator_before=' ')])])
        self.save()

    def write_approval(self):
        approval = self.data['approvals'][0]
        self.approval.write_text(workflow.markdown(dict(
            version=1, kind='meeting-terminology-approval', id=approval['id'], actor=approval['actor'],
            authority=approval['authority'], status=approval['status'], rules=copy.deepcopy(self.data['rules'])), 'Approval'))
        approval['sha256'] = composite.sha(self.approval.read_bytes())

    def save(self):
        self.dictionary.write_text(workflow.markdown(self.data, 'Terminology'))
        self.spec['terminology']['sha256'] = composite.sha(self.dictionary.read_bytes())
        review = dict(version=1, kind='meeting-transcript-review', regions=[], alignments=[])
        for component in self.spec['components']:
            identifier = component['id']
            parts = [{field: p[field] for field in ('component_id', 'entry_index', 'start', 'end')}
                     for turn in self.spec['turns'] for p in turn['parts'] if p['component_id'] == identifier]
            text = composite.parse_canonical(Path(component['path']).read_bytes())['transcript'][0]['text']
            span = dict(component_id=identifier, entry_index=0, start=0, end=len(text))
            review['regions'].append(dict(**span, disposition='selected', reason='Synthetic selection', alignment_id=identifier))
            review['alignments'].append(dict(id=identifier, candidates=[dict(**span, usable=True)],
                                             selected=parts, basis='granola-priority' if identifier == 'g' else 'complementary',
                                             reason='Synthetic source selection'))
        self.review.write_text(workflow.markdown(review, 'Review'))
        self.spec['review'] = dict(path=str(self.review), sha256=composite.sha(self.review.read_bytes()))
        self.recipe.write_text(workflow.markdown(self.spec, 'Recipe'))

    def preview(self):
        binding = composite.prepare_recipe(self.recipe)
        return composite.prepare_publication(self.project, self.primary, binding, archive_key='synthetic')

    def test_scoped_granola_correction_is_exact_and_preview_is_speech_free(self):
        plan = self.preview()
        self.assertEqual(composite.validate_recipe(plan['binding']), self.derived.read_bytes())
        self.assertEqual(len(plan['binding']['terminology']['applied']), 1)
        self.assertNotIn('юсрм', composite.publication_markdown(plan))
        self.assertNotIn('UECRM', composite.publication_markdown(plan))
        self.assertFalse(self.primary.exists())

    def test_normalized_occurrence_cannot_be_reported_as_literal_uncertainty(self):
        review = tomllib.loads(self.review.read_text().split('```toml\n', 1)[1].split('```', 1)[0])
        review['regions'][0]['disposition'] = 'literal'
        review['issues'] = [dict(kind='lexical-uncertainty', disposition='retain-literal',
                                refs=[dict(component_id='g', entry_index=0, start=self.start, end=self.start + 4)],
                                reason='attempt to describe normalization as literal retention')]
        self.review.write_text(workflow.markdown(review, 'Review'))
        self.spec['review']['sha256'] = composite.sha(self.review.read_bytes())
        self.recipe.write_text(workflow.markdown(self.spec, 'Recipe'))
        with self.assertRaisesRegex(workflow.Error, 'literal'):
            self.preview()

    def test_one_rule_does_not_authorize_discarding_other_usable_granola_words(self):
        # The approved correction affects only the first term, not the later phrase.
        self.spec['turns'][0]['parts'] = self.spec['turns'][0]['parts'][:2] + [
            dict(component_id='o', entry_index=0, start=0, end=7, separator_before=' ')]
        header = self.derived.read_text().split('## Transcript\n\n')[0]
        self.derived.write_text(header + '## Transcript\n\nUnknown: В проекте UECRM Готово.\n')
        self.spec['derived_sha256'] = composite.sha(self.derived.read_bytes())
        chosen_g = dict(component_id='g', entry_index=0, start=0, end=self.start + 4)
        rest_g = dict(component_id='g', entry_index=0, start=self.start + 4, end=len(self.source_text))
        whole_g = dict(component_id='g', entry_index=0, start=0, end=len(self.source_text))
        whole_o = dict(component_id='o', entry_index=0, start=0, end=7)
        review = dict(version=1, kind='meeting-transcript-review', regions=[
            dict(**chosen_g, disposition='selected', reason='selected first term', alignment_id='a'),
            dict(**rest_g, disposition='alternative', reason='unrelated phrase displaced', alignment_id='a'),
            dict(**whole_o, disposition='selected', reason='alternative phrase', alignment_id='a')],
            alignments=[dict(id='a', candidates=[dict(**whole_g, usable=True), dict(**whole_o, usable=True)],
                             selected=[chosen_g, whole_o], basis='approved-rule', reason='attempt to overextend one rule')])
        self.review.write_text(workflow.markdown(review, 'Review'))
        self.spec['review']['sha256'] = composite.sha(self.review.read_bytes())
        self.recipe.write_text(workflow.markdown(self.spec, 'Recipe'))
        with self.assertRaisesRegex(workflow.Error, 'Granola'):
            self.preview()

    def test_malformed_dictionary_reports_domain_error_before_publication(self):
        for content in (b'\xff', b'# Invalid dictionary\n\n```toml\nversion = ?\n```\n'):
            with self.subTest(content=content):
                self.dictionary.write_bytes(content)
                self.spec['terminology']['sha256'] = composite.sha(content)
                self.recipe.write_text(workflow.markdown(self.spec, 'Recipe'))
                with self.assertRaisesRegex(workflow.Error, 'terminology'):
                    self.preview()
                self.assertFalse(self.primary.exists())

    def test_witness_boolean_indices_are_not_exact_canonical_coordinates(self):
        self.data['confusions'][0]['witness']['entry_index'] = False
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'witness'):
            self.preview()

    def test_approval_dependency_must_bind_the_exact_rule_not_just_claim_a_human(self):
        self.approval.write_text('Unrelated human note, not approval for this rule.\n')
        self.data['approvals'][0]['sha256'] = composite.sha(self.approval.read_bytes())
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'approval record'):
            self.preview()

    def test_v2_requires_review_before_preparation_and_publication(self):
        del self.spec['review']
        self.recipe.write_text(workflow.markdown(self.spec, 'Recipe'))
        with self.assertRaisesRegex(workflow.Error, 'review'):
            self.preview()

    def test_existing_publisher_rechecks_dictionary_approval_and_spelling_dependencies(self):
        # Regression qualification of the dependency mechanism exercised by slice 1.
        for dependency in (self.dictionary, self.approval, self.spelling, self.review):
            with self.subTest(dependency=dependency.name):
                plan = self.preview()
                before = dependency.read_bytes()
                dependency.write_bytes(before + b'\n')
                with self.assertRaises(workflow.Error):
                    composite.publish(plan, approve=composite.sha(composite.publication_markdown(plan).encode()))
                self.assertFalse(self.primary.exists())
                dependency.write_bytes(before)

    def test_existing_publisher_applies_exact_reviewed_bytes_and_preserves_sources(self):
        plan = self.preview()
        originals = self.granola.read_bytes(), self.obs.read_bytes(), self.dictionary.read_bytes()
        self.assertEqual(composite.publish(plan, approve=composite.sha(composite.publication_markdown(plan).encode())), 'published')
        self.assertEqual(self.primary.read_bytes(), self.derived.read_bytes())
        self.assertEqual(originals, (self.granola.read_bytes(), self.obs.read_bytes(), self.dictionary.read_bytes()))

    def test_dependency_symlinks_fifos_and_mutable_primary_hardlinks_are_refused(self):
        original = self.dictionary.read_bytes()
        actual = self.root / 'actual.md'
        actual.write_bytes(original)
        self.dictionary.unlink()
        self.dictionary.symlink_to(actual)
        with self.assertRaises((workflow.Error, OSError)):
            self.preview()
        self.dictionary.unlink()
        os.mkfifo(self.dictionary)
        with self.assertRaises((workflow.Error, OSError)):
            self.preview()
        self.dictionary.unlink()
        self.dictionary.write_bytes(original)
        for dependency in (self.dictionary, self.approval, self.spelling, self.review):
            with self.subTest(dependency=dependency.name):
                self.primary.parent.mkdir(exist_ok=True)
                os.link(dependency, self.primary)
                binding = composite.prepare_recipe(self.recipe)
                with self.assertRaisesRegex(workflow.Error, 'independent snapshots'):
                    composite.prepare_publication(self.project, self.primary, binding, archive_key='synthetic', allow_promotion=True)
                self.primary.unlink()

    def test_status_version_scope_quote_context_and_exact_output_fail_closed(self):
        original = copy.deepcopy(self.data)
        mutations = [
            lambda: self.data['rules'][0].update(status='proposed'),
            lambda: self.data['rules'][0].update(status='revoked'),
            lambda: self.data['approvals'][0].update(status='rejected'),
            lambda: self.data['approvals'][0].update(actor='agent:fixture'),
            lambda: self.data['rules'][0].update(version=2),
            lambda: self.data['rules'][0]['scope'].update(project='other'),
            lambda: self.data['rules'][0]['scope'].update(team='other'),
            lambda: self.data['rules'][0].update(required_context=['unspoken']),
            lambda: self.data['rules'][0].update(forbidden_context=['В проекте']),
            lambda: self.data['rules'][0].update(counterexamples=['В проекте']),
            lambda: self.data['confusions'][0]['witness'].update(quote='false'),
            lambda: self.data['confusions'][0]['witness'].update(sha256='0' * 64),
            lambda: self.data['confusions'][0]['witness'].update(component_id='derived'),
            lambda: self.data['confusions'][0]['witness'].update(start=0),
            lambda: self.data['rules'][0].update(target='Invented'),
        ]
        for mutate in mutations:
            self.data = copy.deepcopy(original)
            mutate()
            self.save()
            with self.subTest(mutate=mutate), self.assertRaises(workflow.Error):
                self.preview()

    def test_single_occurrence_authority_does_not_allow_a_different_duplicate(self):
        self.data['approvals'][0]['authority'] = 'occurrence'
        self.write_approval()
        self.save()
        self.preview()  # The witnessed first occurrence is allowed.
        # Keep the first occurrence literal and try normalizing only the second.
        second = self.source_text.rindex('юсрм')
        parts = self.spec['turns'][0]['parts']
        parts[0]['end'] = second
        parts[1].update(start=second, end=second+4)
        parts[2].update(start=second+4)
        self.derived.write_text(self.derived.read_text().replace('UECRM и юсрм', 'юсрм и UECRM'))
        self.spec['derived_sha256'] = composite.sha(self.derived.read_bytes())
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'single occurrence'):
            self.preview()

    def test_literal_alias_and_editorial_looking_source_quotes_are_preserved(self):
        header = self.derived.read_text().split('## Transcript\n\n')[0]
        literal = 'срэм [unclear] не 2026.'
        self.granola.write_text(header.replace('  - composite', '  - granola') + '## Transcript\n\nUnknown: ' + literal + '\n')
        self.derived.write_text(header + '## Transcript\n\nUnknown: ' + literal + ' Готово.\n')
        self.spec['components'][0]['sha256'] = composite.sha(self.granola.read_bytes())
        self.spec['derived_sha256'] = composite.sha(self.derived.read_bytes())
        self.spec['turns'][0]['parts'] = [dict(component_id='g', entry_index=0, start=0, end=len(literal)), self.spec['turns'][0]['parts'][-1]]
        self.save()
        self.assertEqual(self.preview()['binding']['terminology']['applied'], [])

    def test_context_guards_are_complete_phrases_not_homonym_substrings(self):
        self.data['rules'][0]['required_context'] = ['проект']
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'context guard'):
            self.preview()

    def test_rule_guards_cannot_be_empty_or_agent_confidence_fields(self):
        self.data['rules'][0]['required_context'] = []
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'required context'):
            self.preview()
        self.data['rules'][0]['required_context'] = ['В проекте']
        self.data['rules'][0]['confidence'] = 1
        self.save()
        with self.assertRaises(workflow.Error):
            self.preview()

    def test_legitimate_alias_is_not_reclassified_as_confusion(self):
        self.data['variants'][0]['surface'] = 'юсрм'
        self.save()
        with self.assertRaisesRegex(workflow.Error, 'legitimate variant'):
            self.preview()

    def test_partial_unicode_word_is_not_a_lexical_occurrence(self):
        for suffix in ('а', 'Z', 'я', '́', '_', '2'):
            with self.subTest(suffix=suffix):
                text = self.granola.read_text().replace('юсрм и', 'юсрм' + suffix + ' и')
                self.granola.write_text(text)
                self.spec['components'][0]['sha256'] = composite.sha(self.granola.read_bytes())
                self.data['confusions'][0]['witness']['sha256'] = self.spec['components'][0]['sha256']
                self.spec['turns'][0]['parts'][2]['end'] = len(self.source_text) + len(suffix)
                self.derived.write_text(self.derived.read_text().replace('UECRM и', 'UECRM' + suffix + ' и'))
                self.spec['derived_sha256'] = composite.sha(self.derived.read_bytes())
                self.save()
                with self.assertRaisesRegex(workflow.Error, 'word boundary'):
                    self.preview()
                # Restore only changed source/derived text for the next case.
                self.granola.write_text(text.replace('юсрм' + suffix + ' и', 'юсрм и'))
                self.derived.write_text(self.derived.read_text().replace('UECRM' + suffix + ' и', 'UECRM и'))

    def test_lexical_permission_never_authorizes_expansion_facts_or_editorial_markers(self):
        original = self.derived.read_text()
        for target in ('Unified Enterprise CRM', 'CRM2', 'не', 'not', 'январь', 'три', 'понедельник', '[неразборчиво]', '[unclear]', 'UECRM (CRM)'):
            with self.subTest(target=target):
                self.data['terms'][0]['canonical'] = target
                self.data['rules'][0]['target'] = target
                self.spec['turns'][0]['parts'][1]['output'] = target
                self.write_approval()  # Even an exact approval cannot authorize nonlexical changes.
                self.derived.write_text(original.replace('UECRM', target))
                self.spec['derived_sha256'] = composite.sha(self.derived.read_bytes())
                self.save()
                with self.assertRaises(workflow.Error):
                    self.preview()
                self.derived.write_text(self.derived.read_text().replace(target, 'UECRM'))
