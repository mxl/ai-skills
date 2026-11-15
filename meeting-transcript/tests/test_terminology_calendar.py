"""Synthetic v2 review/terminology qualification through calendar preview/apply."""
import os
import unittest
from pathlib import Path

import test_composite_transcript as calendar_fixtures
import test_transcript_terminology as terminology_fixtures

composite = calendar_fixtures.composite
workflow = calendar_fixtures.workflow


class TerminologyCalendarTests(unittest.TestCase):
    # Reuse constructors/CLI helpers, not inheritance (which reruns old suites).
    _setup = calendar_fixtures.CompositeTests._setup
    setUp = calendar_fixtures.CompositeTests.setUp
    event = calendar_fixtures.CompositeTests.event
    save_calendar = calendar_fixtures.CompositeTests.save_calendar
    run_cli = calendar_fixtures.CompositeTests.run_cli
    preview = calendar_fixtures.CompositeTests.preview
    review_existing = calendar_fixtures.CompositeTests.review_existing
    data = calendar_fixtures.CompositeTests.data
    metadata = calendar_fixtures.CompositeTests.metadata
    package = calendar_fixtures.CompositeTests.package
    granola_export = calendar_fixtures.CompositeTests.granola_export
    save_plan = calendar_fixtures.CompositeTests.save_plan
    apply = calendar_fixtures.CompositeTests.apply
    import_original = calendar_fixtures.CompositeTests.import_original

    def terminology_fixture(self):
        fixture = terminology_fixtures.TerminologyTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        # Only the canonical Granola export belongs to a discovery root. The
        # recipe, dictionary, review, approval and spelling remain outside it.
        fixture.granola = self.granola_export(content=fixture.granola.read_text())
        fixture.spec['components'][0]['path'] = str(fixture.granola)
        fixture.save()
        return fixture

    def composite_preview(self, fixture, *, existing=False, ok=True):
        preview = self.review_existing if existing else self.preview
        key = self.data(preview('--granola-dir', fixture.granola.parent).stdout)['meetings'][0]['event']['key']
        return preview('--granola-dir', fixture.granola.parent,
                       '--composite-transcript', f'{key}={fixture.recipe}', ok=ok)

    def test_dictionary_review_and_application_survive_closed_period_retry(self):
        fixture = self.terminology_fixture()
        dependencies = [fixture.dictionary, fixture.approval, fixture.spelling,
                        fixture.review, fixture.granola, fixture.obs, fixture.recipe]
        originals = {path: path.read_bytes() for path in dependencies}
        report = self.composite_preview(fixture)
        meeting = self.data(report.stdout)['meetings'][0]
        self.assertEqual(meeting['status'], 'composite-publication')
        binding = meeting['composite_candidate']
        expected = composite.prepare_recipe(fixture.recipe)
        self.assertEqual(binding, expected)
        self.assertEqual(len(binding['terminology']['applied']), 1)
        self.assertEqual(binding['review']['dependency']['path'], str(fixture.review))
        self.assertNotIn('UECRM', report.stdout)
        self.assertNotIn('юсрм', report.stdout)
        self.assertFalse((self.project / 'meetings').exists())
        self.assertFalse((self.settings / 'state.md').exists())

        self.apply(*self.save_plan(report))
        primary = Path(meeting['composite_publication']['primary'])
        self.assertEqual(primary.read_bytes(), fixture.derived.read_bytes())
        primary_stamp = primary.stat().st_mtime_ns
        state = self.data((self.settings / 'state.md').read_text())
        self.assertEqual(state['meetings'][0]['composite'], binding)

        # No repeated --composite-transcript or terminology flags: rehydrate the
        # durable binding from state, not a freshly prepared replacement.
        retry = self.review_existing('--granola-dir', fixture.granola.parent)
        retry_plan = self.data(retry.stdout)
        self.assertTrue(retry_plan['existing_period'])
        self.assertEqual(retry_plan['period_end'], state['period_end'])
        self.assertEqual(retry_plan['meetings'][0]['composite_candidate'], binding)
        self.apply(*self.save_plan(retry))
        after = self.data((self.settings / 'state.md').read_text())
        self.assertEqual(after['period_end'], state['period_end'])
        self.assertEqual(after['initial_start'], state['initial_start'])
        self.assertEqual(after['meetings'][0]['composite'], binding)
        self.assertEqual(primary.read_bytes(), fixture.derived.read_bytes())
        self.assertEqual(primary.stat().st_mtime_ns, primary_stamp)
        self.assertEqual({path: path.read_bytes() for path in dependencies}, originals)

    def test_changed_review_or_terminology_dependencies_refuse_before_initial_import(self):
        fixture = self.terminology_fixture()
        for dependency in (fixture.dictionary, fixture.approval, fixture.spelling, fixture.review):
            with self.subTest(dependency=dependency.name):
                report = self.composite_preview(fixture)
                plan, approval = self.save_plan(report)
                original = dependency.read_bytes()
                original_stat = dependency.stat()
                dependency.write_bytes(original + b'\n')
                try:
                    self.apply(plan, approval, ok=False)
                    self.assertFalse((self.settings / 'state.md').exists())
                    self.assertFalse((self.settings / 'journal.md').exists())
                    self.assertFalse((self.project / 'meetings').exists())
                finally:
                    dependency.write_bytes(original)
                    os.utime(dependency, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))

    def test_same_byte_dependency_inode_replacement_stales_existing_promotion(self):
        primary, original_primary, _ = self.import_original()
        fixture = self.terminology_fixture()
        state = (self.settings / 'state.md').read_bytes()
        primary_identity = (primary.stat().st_ino, primary.stat().st_mtime_ns)
        for dependency in (fixture.dictionary, fixture.approval, fixture.spelling, fixture.review):
            with self.subTest(dependency=dependency.name):
                report = self.composite_preview(fixture, existing=True)
                plan, approval = self.save_plan(report)
                before = dependency.stat()
                replacement = dependency.with_name('replacement-' + dependency.name)
                replacement.write_bytes(dependency.read_bytes())
                os.utime(replacement, ns=(before.st_atime_ns, before.st_mtime_ns))
                replacement.replace(dependency)
                self.assertNotEqual(dependency.stat().st_ino, before.st_ino)
                self.assertEqual(dependency.stat().st_mtime_ns, before.st_mtime_ns)
                result = self.apply(plan, approval, ok=False)
                self.assertIn('changed', result.stderr)
                self.assertEqual(primary.read_bytes(), original_primary)
                self.assertEqual((primary.stat().st_ino, primary.stat().st_mtime_ns), primary_identity)
                self.assertEqual((self.settings / 'state.md').read_bytes(), state)
                self.assertFalse((self.settings / 'journal.md').exists())
                self.assertFalse((self.settings / 'transcript-archive').exists())

    def test_persisted_closed_period_binding_rechecks_changed_dependencies(self):
        fixture = self.terminology_fixture()
        report = self.composite_preview(fixture)
        self.apply(*self.save_plan(report))
        primary = Path(self.data(report.stdout)['meetings'][0]['composite_publication']['primary'])
        original_primary = primary.read_bytes()
        primary_stamp = primary.stat().st_mtime_ns
        state = (self.settings / 'state.md').read_bytes()
        for dependency in (fixture.dictionary, fixture.approval, fixture.spelling, fixture.review):
            with self.subTest(dependency=dependency.name):
                retry = self.review_existing('--granola-dir', fixture.granola.parent)
                plan, approval = self.save_plan(retry)
                original = dependency.read_bytes()
                original_stat = dependency.stat()
                dependency.write_bytes(original + b'\n')
                try:
                    self.apply(plan, approval, ok=False)
                    self.review_existing('--granola-dir', fixture.granola.parent, ok=False)
                    self.assertEqual(primary.read_bytes(), original_primary)
                    self.assertEqual(primary.stat().st_mtime_ns, primary_stamp)
                    self.assertEqual((self.settings / 'state.md').read_bytes(), state)
                    self.assertFalse((self.settings / 'journal.md').exists())
                    self.assertFalse((self.settings / 'transcript-archive').exists())
                finally:
                    dependency.write_bytes(original)
                    os.utime(dependency, ns=(original_stat.st_atime_ns, original_stat.st_mtime_ns))

    def literal_fixture(self, issue_kind='lexical-uncertainty'):
        fixture = self.terminology_fixture()
        source_span = dict(component_id='g', entry_index=0, start=0, end=len(fixture.source_text))
        fixture.spec['turns'][0]['parts'] = [source_span, fixture.spec['turns'][0]['parts'][-1]]
        fixture.derived.write_text(fixture.derived.read_text().replace('UECRM', 'юсрм'))
        fixture.spec['derived_sha256'] = composite.sha(fixture.derived.read_bytes())
        fixture.save()
        del fixture.spec['terminology']  # V2 review is required; dictionary is not.
        review = self.data(fixture.review.read_text())
        review['regions'][0]['disposition'] = 'literal'
        review['issues'] = [dict(kind=issue_kind, disposition='retain-literal',
                                refs=[source_span], reason='Synthetic unknown recognition retained')]
        fixture.review.write_text(workflow.markdown(review, 'Literal review'))
        fixture.spec['review']['sha256'] = composite.sha(fixture.review.read_bytes())
        fixture.recipe.write_text(workflow.markdown(fixture.spec, 'Recipe'))
        return fixture

    def test_literal_garble_review_is_nonblocking_without_optional_dictionary(self):
        fixture = self.literal_fixture()
        report = self.composite_preview(fixture)
        meeting = self.data(report.stdout)['meetings'][0]
        binding = meeting['composite_candidate']
        self.assertEqual(meeting['status'], 'composite-publication')
        self.assertIn('literal-lexical-uncertainty', binding['review']['summary']['warnings'])
        self.assertFalse(binding['review']['summary']['audio_completeness_verified'])
        self.assertNotIn('юсрм', report.stdout)
        self.apply(*self.save_plan(report))
        primary = Path(meeting['composite_publication']['primary'])
        self.assertEqual(primary.read_bytes(), fixture.derived.read_bytes())
        self.assertIn('юсрм и юсрм.', primary.read_text())
        state = self.data((self.settings / 'state.md').read_text())
        self.assertEqual(state['meetings'][0]['composite'], binding)
        retry = self.review_existing('--granola-dir', fixture.granola.parent)
        self.assertEqual(self.data(retry.stdout)['meetings'][0]['composite_candidate'], binding)

    def test_actual_meeting_scope_issue_cannot_use_literal_uncertainty_escape(self):
        fixture = self.literal_fixture(issue_kind='meeting-boundary')
        report = self.composite_preview(fixture, ok=False)
        self.assertRegex(report.stderr, r'(scope|boundary|blocking|unresolved)')
        self.assertFalse((self.project / 'meetings').exists())
        self.assertFalse((self.settings / 'state.md').exists())
        self.assertFalse((self.settings / 'journal.md').exists())

    def test_calendar_requires_exact_whole_preview_approval_before_publishing_v2(self):
        fixture = self.terminology_fixture()
        report = self.composite_preview(fixture)
        plan, approval = self.save_plan(report)
        # An approval of a different batch is not dictionary/rule authority and
        # cannot authorize this calendar mutation, even with valid dependencies.
        self.apply(plan, '0' * 64, ok=False)
        self.assertFalse((self.project / 'meetings').exists())
        self.assertFalse((self.settings / 'state.md').exists())
        self.assertFalse((self.settings / 'journal.md').exists())
        self.apply(plan, approval)
        primary = Path(self.data(report.stdout)['meetings'][0]['composite_publication']['primary'])
        self.assertEqual(primary.read_bytes(), fixture.derived.read_bytes())


if __name__ == '__main__':
    unittest.main()
