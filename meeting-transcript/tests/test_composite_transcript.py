"""Synthetic mechanical provenance, archive/promotion and calendar lifecycle tests."""
import copy
import hashlib
import os
from pathlib import Path
import subprocess
import shutil
import sys
import unittest
import json

import test_external_obs_transcripts as fixtures
from test_calendar_import import CANONICAL

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import calendar_import as workflow
import composite_transcript as composite


class CompositeTests(unittest.TestCase):
    _setup = fixtures.ExternalOBS._setup
    setUp = fixtures.ExternalOBS.setUp
    event = fixtures.ExternalOBS.event
    save_calendar = fixtures.ExternalOBS.save_calendar
    run_cli = fixtures.ExternalOBS.run_cli
    preview = fixtures.ExternalOBS.preview
    review_existing = fixtures.ExternalOBS.review_existing
    data = fixtures.ExternalOBS.data
    metadata = fixtures.ExternalOBS.metadata
    package = fixtures.ExternalOBS.package
    granola_export = fixtures.ExternalOBS.granola_export
    save_plan = fixtures.ExternalOBS.save_plan
    save_data = fixtures.ExternalOBS.save_data
    apply = fixtures.ExternalOBS.apply
    recording = fixtures.ExternalOBS.recording
    start_checkpoint = fixtures.ExternalOBS.start_checkpoint
    fake_ffprobe = fixtures.ExternalOBS.fake_ffprobe

    def recipe_fixture(self):
        obs = self.root / 'obs-canonical.md'
        obs.write_text(CANONICAL.replace('  - amanu', '  - obs'))
        granola = self.granola_export()
        derived = self.root / 'derived.md'
        text = CANONICAL.replace('  - amanu', '  - composite').split('## Transcript\n\n')[0] + '## Transcript\n\nUnknown: Keep this exact. Принято.\n'
        derived.write_text(text)
        recipe = self.root / 'recipe.md'
        spec = dict(version=1, kind='meeting-composite-recipe', derived_path=str(derived),
                    derived_sha256=composite.sha(derived.read_bytes()),
                    components=[dict(id='obs', provider='obs', path=str(obs), sha256=composite.sha(obs.read_bytes())),
                                dict(id='granola', provider='granola', path=str(granola), sha256=composite.sha(granola.read_bytes()))],
                    turns=[dict(speaker='Unknown', join=' ', parts=[dict(component_id='obs', entry_index=0, start=0, end=len('Keep this exact.')),
                                                                  dict(component_id='granola', entry_index=1, start=0, end=len('Принято.'))])])
        self.write_recipe(recipe, spec)
        return recipe, spec, derived, obs, granola

    def write_recipe(self, path, spec):
        path.write_text(workflow.markdown(spec, 'Operator-reviewed phrase selections'))

    def composite_preview(self, recipe, granola, *flags, existing=False, ok=True, env=None):
        preview = self.review_existing if existing else self.preview
        key = self.data(preview('--granola-dir', granola.parent, env=env).stdout)['meetings'][0]['event']['key']
        return preview('--granola-dir', granola.parent, '--composite-transcript', f'{key}={recipe}', *flags, ok=ok, env=env)

    def test_truthful_two_provider_recipe_exact_spans_no_speech_in_plan(self):
        recipe, spec, derived, obs, granola = self.recipe_fixture()
        binding = composite.prepare_recipe(recipe, roots=(self.obs, granola.parent))
        self.assertEqual(composite.validate_recipe(binding), derived.read_bytes())
        self.assertEqual({x['provider'] for x in binding['components']}, {'obs', 'granola'})
        report = self.composite_preview(recipe, granola)
        self.assertNotIn('Keep this exact.', report.stdout)
        plan = self.data(report.stdout)
        meeting = plan['meetings'][0]
        self.assertEqual(meeting['status'], 'composite-publication')
        self.assertEqual(meeting['composite_members'], sorted(meeting['artifact_ids']))
        self.assertEqual(plan['artifacts'][0]['type'], 'granola')
        self.assertEqual(plan['artifacts'][0]['transcripts'][0]['format'], 'canonical_granola')
        raw_sources = obs.read_bytes(), granola.read_bytes()
        self.apply(*self.save_plan(report))
        output = next((self.project / 'meetings').rglob('transcript.md'))
        self.assertEqual(output.read_bytes(), derived.read_bytes())
        self.assertEqual(raw_sources, (obs.read_bytes(), granola.read_bytes()))
        self.assertFalse((self.settings / 'transcript-archive').exists())

    def test_recipe_rejects_invention_attribution_ranges_provider_and_hashes(self):
        recipe, original, derived, obs, granola = self.recipe_fixture()
        original_output = derived.read_bytes()
        mutations = [
            lambda s: s['components'][0].update(provider='granola'),
            lambda s: s['components'][0].update(sha256='0' * 64),
            lambda s: s.update(derived_sha256='0' * 64),
            lambda s: s['turns'][0]['parts'][0].update(start=-1),
            lambda s: s['turns'][0]['parts'][0].update(end=999),
            lambda s: s['turns'][0]['parts'][0].update(entry_index=True),
            lambda s: s['turns'][0].update(join=' invented speech '),
            lambda s: s['turns'][0].update(attribution_component='obs', attribution_entry=0),
        ]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                spec = copy.deepcopy(original)
                mutate(spec)
                self.write_recipe(recipe, spec)
                with self.assertRaises((workflow.Error, ValueError, TypeError)):
                    composite.prepare_recipe(recipe)
        invented = original_output.replace(b'Keep this exact.', b'Invented speech.')
        derived.write_bytes(invented)
        spec = copy.deepcopy(original)
        spec['derived_sha256'] = composite.sha(invented)
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'verbatim'):
            composite.prepare_recipe(recipe)
        derived.write_bytes(original_output.replace(b'Unknown:', b'Made Up Person:'))
        spec['derived_sha256'] = composite.sha(derived.read_bytes())
        spec['turns'][0]['speaker'] = 'Made Up Person'
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'Unknown or attributed'):
            composite.prepare_recipe(recipe)
        derived.write_bytes(original_output.replace(b'Unknown:', b'Alice:'))
        spec['derived_sha256'] = composite.sha(derived.read_bytes())
        spec['turns'][0].update(speaker='Alice', attribution_component='obs', attribution_entry=0)
        self.write_recipe(recipe, spec)
        composite.prepare_recipe(recipe)  # Exact source label only; identity truth is not inferred.

    def test_heterogeneous_part_separators_preserve_exact_canonical_roundtrip(self):
        recipe, spec, derived, obs, _ = self.recipe_fixture()
        expected = 'Keep this exact.\nSecond line.\n\nПринято.'
        header = derived.read_text().split('## Transcript\n\n')[0] + '## Transcript\n\n'
        raw = (header + 'Unknown: ' + expected + '\n').replace('\n', '\r\n').encode()
        derived.write_bytes(raw)
        spec['derived_sha256'] = composite.sha(raw)
        spec['turns'][0]['parts'] = [
            dict(component_id='obs', entry_index=0, start=0, end=2),
            dict(component_id='obs', entry_index=0, start=2, end=4, separator_before=''),
            dict(component_id='obs', entry_index=0, start=5, end=16),
            dict(component_id='obs', entry_index=0, start=17, end=29, separator_before='\n'),
            dict(component_id='granola', entry_index=1, start=0, end=len('Принято.'), separator_before='\n\n'),
        ]
        self.write_recipe(recipe, spec)
        binding = composite.prepare_recipe(recipe)
        output = composite.validate_recipe(binding)
        self.assertEqual(output, raw)
        parsed = composite.canonical.parse_transcript(output.decode())
        self.assertEqual(parsed['transcript'], [dict(speaker='Unknown', text=expected)])
        # Without the explicit empty separator, the unchanged per-turn default
        # would invent a space inside Keep and must fail exact-text validation.
        del spec['turns'][0]['parts'][1]['separator_before']
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'verbatim'):
            composite.prepare_recipe(recipe)

    def test_part_separators_cannot_introduce_speech_or_undeclared_whitespace(self):
        recipe, original, _, _, _ = self.recipe_fixture()
        for separator in ('invented', ' invented ', '\t', '\r\n', '\n\nx', '  ', 7, False):
            with self.subTest(separator=separator):
                spec = copy.deepcopy(original)
                spec['turns'][0]['parts'][1]['separator_before'] = separator
                self.write_recipe(recipe, spec)
                with self.assertRaisesRegex(workflow.Error, 'separator_before'):
                    composite.prepare_recipe(recipe)

    def test_double_newline_separator_cannot_smuggle_an_extra_canonical_turn(self):
        recipe, spec, derived, obs, _ = self.recipe_fixture()
        obs.write_bytes(obs.read_bytes().replace(b'Second line.', b'Bob: source phrase.'))
        spec['components'][0]['sha256'] = composite.sha(obs.read_bytes())
        text = composite.canonical.parse_transcript(obs.read_text())['transcript'][0]['text']
        header = derived.read_text().split('## Transcript\n\n')[0] + '## Transcript\n\n'
        derived.write_text(header + 'Unknown: Принято.\n\nBob: source phrase.\n')
        spec['derived_sha256'] = composite.sha(derived.read_bytes())
        spec['turns'][0]['parts'] = [
            dict(component_id='granola', entry_index=1, start=0, end=len('Принято.')),
            dict(component_id='obs', entry_index=0, start=text.index('Bob:'), end=len(text), separator_before='\n\n'),
        ]
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'turn count'):
            composite.prepare_recipe(recipe)

    def test_mixed_or_duplicate_declared_source_providers_are_rejected(self):
        recipe, spec, derived, obs, _ = self.recipe_fixture()
        original_derived = derived.read_bytes()
        derived.write_bytes(original_derived.replace(b'  - composite\n', b'  - composite\n  - obs\n'))
        spec['derived_sha256'] = composite.sha(derived.read_bytes())
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'exactly one declared provider'):
            composite.prepare_recipe(recipe)
        derived.write_bytes(original_derived)
        spec['derived_sha256'] = composite.sha(original_derived)
        obs.write_bytes(obs.read_bytes().replace(b'  - obs\n', b'  - obs\nsource: granola\n'))
        spec['components'][0]['sha256'] = composite.sha(obs.read_bytes())
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'exactly one declared provider'):
            composite.prepare_recipe(recipe)

    def test_unresolved_material_blocks_drafts_and_attribution_can_use_another_source(self):
        recipe, spec, derived, obs, granola = self.recipe_fixture()
        spec['unresolved_material'] = ['material discrepancy still awaiting batch review']
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'unresolved composite material'):
            composite.prepare_recipe(recipe)
        self.composite_preview(recipe, granola, ok=False)
        spec['unresolved_material'] = []
        # Better-aligned speech may have Unknown speaker labels. The original Alice
        # label is copied from another source; semantic voice alignment is NOT proven.
        granola.write_bytes(granola.read_bytes().replace(b'Bob:', b'Unknown:'))
        spec['components'][1]['sha256'] = composite.sha(granola.read_bytes())
        header = derived.read_text().split('## Transcript\n\n')[0] + '## Transcript\n\n'
        derived.write_text(header + 'Alice: Принято.\n\nUnknown: Keep this exact.\n')
        spec['derived_sha256'] = composite.sha(derived.read_bytes())
        spec['turns'] = [dict(speaker='Alice', join='', attribution_component='obs', attribution_entry=0,
                              parts=[dict(component_id='granola', entry_index=1, start=0, end=len('Принято.'))]),
                         dict(speaker='Unknown', join='', parts=[dict(component_id='obs', entry_index=0, start=0, end=len('Keep this exact.'))])]
        self.write_recipe(recipe, spec)
        composite.prepare_recipe(recipe)

    def test_recipe_and_components_reject_unsafe_paths_and_source_root_derived(self):
        recipe, original, derived, obs, granola = self.recipe_fixture()
        for kind in ('symlink', 'fifo'):
            with self.subTest(kind=kind):
                unsafe = self.root / 'unsafe.md'
                if kind == 'symlink':
                    unsafe.symlink_to(obs)
                else:
                    os.mkfifo(unsafe)
                spec = copy.deepcopy(original)
                spec['components'][0]['path'] = str(unsafe)
                self.write_recipe(recipe, spec)
                with self.assertRaises((workflow.Error, OSError)):
                    composite.prepare_recipe(recipe)
                unsafe.unlink()
        self.write_recipe(recipe, original)
        link = self.root / 'recipe-link.md'
        link.symlink_to(recipe)
        with self.assertRaises((workflow.Error, OSError)):
            composite.prepare_recipe(link)
        linked_parent = self.root / 'linked-parent'
        linked_parent.symlink_to(self.root, target_is_directory=True)
        spec = copy.deepcopy(original)
        spec['components'][0]['path'] = str(linked_parent / obs.name)
        self.write_recipe(recipe, spec)
        with self.assertRaises((workflow.Error, OSError)):
            composite.prepare_recipe(recipe)
        spec = copy.deepcopy(original)
        spec['derived_path'] = str(granola.parent / 'derived.md')
        Path(spec['derived_path']).write_bytes(derived.read_bytes())
        self.write_recipe(recipe, spec)
        with self.assertRaisesRegex(workflow.Error, 'outside source roots'):
            composite.prepare_recipe(recipe, roots=(granola.parent,))
        self.write_recipe(recipe, original)
        with self.assertRaisesRegex(workflow.Error, 'outside source roots'):
            composite.prepare_recipe(recipe, roots=(recipe.parent,))

    def import_original(self):
        self.package()
        self.apply(*self.save_plan(self.preview()))
        primary = next((self.project / 'meetings').rglob('transcript.md'))
        return primary, primary.read_bytes(), self.data((self.settings / 'state.md').read_text())

    def test_ignored_component_snapshots_and_recipe_workspace_are_supported(self):
        primary, original, _ = self.import_original()
        recipe, spec, derived, obs, granola = self.recipe_fixture()
        for component in spec['components']:
            target = self.settings / 'transcript-archive' / 'components' / component['sha256'] / 'transcript.md'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(Path(component['path']).read_bytes())
            target.chmod(0o400)
            component['path'] = str(target)
        workspace = self.settings / 'transcript-archive' / 'fusion-work'
        workspace.mkdir()
        safe_derived = workspace / 'derived.md'
        safe_derived.write_bytes(derived.read_bytes())
        spec['derived_path'] = str(safe_derived)
        safe_recipe = workspace / 'recipe.md'
        self.write_recipe(safe_recipe, spec)
        report = self.composite_preview(safe_recipe, granola, existing=True)
        self.apply(*self.save_plan(report))
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertEqual(len(list((self.settings / 'transcript-archive' / 'components').rglob('transcript.md'))), 2)
        self.assertTrue(all(Path(c['path']).read_bytes() for c in spec['components']))

    def test_existing_primary_promoted_archived_copy_once_retry_preserves_boundary(self):
        primary, original, before = self.import_original()
        original_inode = primary.stat().st_ino
        recipe, _, derived, obs, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        key = self.data(report.stdout)['meetings'][0]['event']['key']
        self.apply(*self.save_plan(report))
        archive = self.settings / 'transcript-archive' / key / composite.sha(original) / 'transcript.md'
        self.assertEqual(archive.read_bytes(), original)
        self.assertNotEqual(archive.stat().st_ino, original_inode)
        self.assertNotEqual(archive.stat().st_ino, primary.stat().st_ino)
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        archive_stamp = archive.stat().st_mtime_ns
        primary_stamp = primary.stat().st_mtime_ns
        retry = self.composite_preview(recipe, granola, existing=True)
        self.apply(*self.save_plan(retry))
        self.assertEqual(archive.stat().st_mtime_ns, archive_stamp)
        self.assertEqual(primary.stat().st_mtime_ns, primary_stamp)
        self.assertEqual(list((self.settings / 'transcript-archive').rglob('transcript.md')), [archive])
        after = self.data((self.settings / 'state.md').read_text())
        self.assertEqual(after['period_end'], before['period_end'])
        self.assertEqual(after['meetings'][0]['composite']['format'], 'canonical_composite')
        # A normal review retains and validates the persisted composite without implicit promotion.
        repeat = self.review_existing('--granola-dir', granola.parent)
        self.apply(*self.save_plan(repeat))
        self.assertEqual(primary.read_bytes(), derived.read_bytes())

    def test_changed_component_or_prior_primary_refuses_before_archive_or_state(self):
        primary, original, _ = self.import_original()
        recipe, _, derived, obs, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        plan, approval = self.save_plan(report)
        state = (self.settings / 'state.md').read_bytes()
        old = obs.read_bytes()
        obs.write_bytes(old.replace(b'exact', b'other'))
        self.apply(plan, approval, ok=False)
        self.assertEqual((self.settings / 'state.md').read_bytes(), state)
        self.assertFalse((self.settings / 'transcript-archive').exists())
        obs.write_bytes(old)
        report = self.composite_preview(recipe, granola, existing=True)
        primary.write_bytes(original + b'\nChanged primary\n')
        self.apply(*self.save_plan(report), ok=False)
        self.assertFalse((self.settings / 'transcript-archive').exists())
        self.assertEqual((self.settings / 'state.md').read_bytes(), state)

    def test_persisted_composite_dependencies_revalidated_even_already_imported(self):
        recipe, _, _, obs, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola)
        self.apply(*self.save_plan(report))
        retry = self.review_existing('--granola-dir', granola.parent)
        before = (self.settings / 'state.md').read_bytes()
        obs.unlink()
        self.apply(*self.save_plan(retry), ok=False)
        self.assertEqual((self.settings / 'state.md').read_bytes(), before)
        self.review_existing('--granola-dir', granola.parent, ok=False)

    def test_composite_cannot_diverge_from_meeting_candidates_or_members(self):
        recipe, _, _, _, granola = self.recipe_fixture()
        original = self.data(self.composite_preview(recipe, granola).stdout)
        for mutation in ('candidate', 'members', 'publication'):
            with self.subTest(mutation=mutation):
                plan = copy.deepcopy(original)
                meeting = plan['meetings'][0]
                if mutation == 'candidate':
                    meeting['transcripts'][-1]['sha256'] = '0' * 64
                elif mutation == 'members':
                    meeting['composite_members'] = []
                else:
                    meeting['composite_publication']['binding']['sha256'] = '0' * 64
                self.apply(*self.save_data(plan), ok=False)
                self.assertFalse((self.settings / 'journal.md').exists())
                self.assertFalse((self.settings / 'state.md').exists())

    def test_unverified_obs_member_metadata_still_bound_without_external_obs_candidate(self):
        recipe, _, _, _, granola = self.recipe_fixture()
        recording, artifact_id = self.recording()
        metadata = recording.with_name(recording.name + '.meeting.toml')
        metadata.write_text('schema = "unknown"\n')
        event_key = self.data(self.preview().stdout)['meetings'][0]['event']['key']
        report = self.composite_preview(recipe, granola, '--match', f'{artifact_id}={event_key}')
        plan = self.data(report.stdout)
        member = next(a for a in plan['artifacts'] if a['id'] == artifact_id)
        self.assertEqual(member['status'], 'unverified')
        self.assertIn('content_sha256', member['snapshot'])
        metadata.write_text('schema = "changed"\n')
        self.apply(*self.save_plan(report), ok=False)
        self.assertFalse((self.settings / 'state.md').exists())
        self.assertFalse((self.project / 'meetings').exists())

    def member_drift_at_publication(self, mutation, checkpoint='composite-before-publication', *, new=False):
        if new:
            primary = None
            original = None
        else:
            primary, original, _ = self.import_original()
        recording = self.obs / 'member.mkv'
        recording.write_bytes(b'independent synthetic OBS recording')
        metadata = self.metadata(recording)
        recipe, _, derived, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=not new)
        plan = self.data(report.stdout)
        target = Path(plan['meetings'][0]['composite_publication']['primary'])
        before = (self.settings / 'state.md').read_bytes() if (self.settings / 'state.md').exists() else None
        process = self.start_checkpoint(*self.save_plan(report), checkpoint)
        if checkpoint == 'composite-after-exchange':
            self.assertEqual(target.read_bytes(), derived.read_bytes())
        if mutation == 'metadata':
            metadata.write_text('schema = "changed while publisher paused"\n')
        elif mutation == 'parent':
            moved = self.root / 'moved-obs'
            self.obs.rename(moved)
            self.obs.symlink_to(moved, target_is_directory=True)
        else:
            package_transcript = self.amanu / 'package' / 'transcript.md'
            package_transcript.write_bytes(package_transcript.read_bytes() + b'\nchanged package bytes\n')
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertRegex(stderr, r'(member metadata changed|member source.*changed|source roots must be canonical)')
        if new:
            self.assertFalse(target.exists())
            self.assertFalse((self.settings / 'state.md').exists())
        else:
            self.assertEqual(primary.read_bytes(), original)
            self.assertEqual((self.settings / 'state.md').read_bytes(), before)

    def test_obs_member_metadata_drift_before_exchange_preserves_primary(self):
        self.member_drift_at_publication('metadata')

    def test_obs_source_parent_symlink_swap_before_exchange_preserves_primary(self):
        self.member_drift_at_publication('parent')

    def test_member_package_drift_before_exchange_preserves_primary(self):
        self.member_drift_at_publication('package')

    def test_member_failure_after_exchange_rolls_back_prior_primary(self):
        self.member_drift_at_publication('metadata', 'composite-after-exchange')

    def test_member_failure_after_new_link_rolls_back_new_primary(self):
        self.member_drift_at_publication('metadata', 'composite-after-exchange', new=True)

    def test_archive_collision_and_unsafe_archive_parent_preserve_primary(self):
        primary, original, _ = self.import_original()
        recipe, _, derived, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        plan = self.data(report.stdout)
        publication = plan['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b'different existing archive')
        self.apply(*self.save_plan(report), ok=False)
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(archive.read_bytes(), b'different existing archive')
        # Retry the exact journaled transaction; replacing the conflict with a FIFO must not hang.
        archive.unlink()
        os.mkfifo(archive)
        self.apply(*self.save_plan(report), ok=False)
        self.assertEqual(primary.read_bytes(), original)

    def test_matching_writable_archive_is_rejected_without_permission_repair(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        publication = self.data(report.stdout)['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        archive.parent.mkdir(parents=True)
        archive.write_bytes(original)
        archive.chmod(0o600)
        inode = archive.stat().st_ino
        self.assertNotEqual(inode, primary.stat().st_ino)
        result = self.apply(*self.save_plan(report), ok=False)
        self.assertIn('read-only mode 0400', result.stderr)
        self.assertEqual(archive.stat().st_ino, inode)
        self.assertEqual(archive.stat().st_mode & 0o777, 0o600)
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual(primary.read_bytes(), original)

    def archive_identity_race(self, replacement, checkpoint='composite-before-publication'):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        publication = self.data(report.stdout)['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        before = (self.settings / 'state.md').read_bytes()
        process = self.start_checkpoint(*self.save_plan(report), checkpoint)
        if replacement == 'copy':
            other = archive.with_name('independent-replacement.md')
            other.write_bytes(original)
            other.chmod(0o400)
            self.assertNotEqual(other.stat().st_ino, archive.stat().st_ino)
            other.replace(archive)
        else:
            old = primary
            if checkpoint == 'composite-after-exchange':
                old_inode = publication['expected_primary']['snapshot']['inode']
                old = next(p for p in archive.parent.glob('.composite-*') if p.stat().st_ino == old_inode)
            archive.unlink()
            os.link(old, archive)
            archive.chmod(0o400)
        raced_inode = archive.stat().st_ino
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertRegex(stderr, r'(archive identity changed|must not share mutable primary inode)')
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(archive.read_bytes(), original)
        self.assertEqual(archive.stat().st_ino, raced_inode)
        self.assertEqual((self.settings / 'state.md').read_bytes(), before)

    def test_matching_readonly_archive_replacement_before_exchange_is_rejected(self):
        self.archive_identity_race('copy')

    def test_archive_hardlink_to_old_primary_before_exchange_is_rejected(self):
        self.archive_identity_race('hardlink')

    def test_archive_hardlink_to_displaced_old_primary_rolls_back_exchange(self):
        self.archive_identity_race('hardlink', 'composite-after-exchange')

    def test_archive_symlink_parent_refused_before_primary_replace(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        outside = self.root / 'outside'
        outside.mkdir()
        (self.settings / 'transcript-archive').symlink_to(outside, target_is_directory=True)
        self.apply(*self.save_plan(report), ok=False)
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(list(outside.iterdir()), [])

    def test_archive_ignore_is_restored_before_any_backup_directory_is_created(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        ignore = self.project / '.gitignore'
        rule = b'/.meeting-transcript/transcript-archive/'
        ignore.write_bytes(ignore.read_bytes().replace(rule + b'\n', b''))
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-archive')
        self.assertIn(rule, ignore.read_bytes().splitlines())
        self.assertFalse((self.settings / 'transcript-archive').exists())
        self.assertEqual(primary.read_bytes(), original)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertEqual(process.returncode, 0, stdout + stderr)
        self.assertEqual(next((self.settings / 'transcript-archive').rglob('transcript.md')).read_bytes(), original)
        self.assertFalse((self.project / 'versions').exists())
        self.assertFalse((primary.parent / 'versions').exists())

    def test_unsafe_ignore_replacement_at_archive_boundary_refuses_before_backup(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-archive')
        ignore = self.project / '.gitignore'
        outside = self.root / 'outside-ignore'
        outside.write_bytes(b'never change this file\n')
        ignore.unlink()
        ignore.symlink_to(outside)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('.gitignore must be a regular file', stderr)
        self.assertFalse((self.settings / 'transcript-archive').exists())
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(outside.read_bytes(), b'never change this file\n')

    def test_archive_parent_swap_after_copy_refuses_promotion(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        publication = self.data(report.stdout)['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        process = self.start_checkpoint(*self.save_plan(report), 'composite-after-archive')
        moved = self.root / 'moved-archive'
        archive.parent.rename(moved)
        outside = self.root / 'outside-archive'
        outside.mkdir()
        archive.parent.symlink_to(outside, target_is_directory=True)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('unsafe', stderr)
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual((moved / 'transcript.md').read_bytes(), original)
        self.assertEqual(list(outside.iterdir()), [])

    def test_archive_changed_at_publication_checkpoint_cannot_destroy_old_primary(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        publication = self.data(report.stdout)['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-publication')
        archive.chmod(0o600)
        archive.write_bytes(b'concurrent archive change must be preserved')
        archive.chmod(0o400)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('archive conflict', stderr)
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(archive.read_bytes(), b'concurrent archive change must be preserved')

    def test_existing_archive_must_not_be_a_hardlink_to_mutable_old_primary(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        publication = self.data(report.stdout)['meetings'][0]['composite_publication']
        archive = composite.archive_path(self.project, publication['archive_key'], publication['expected_primary'])
        archive.parent.mkdir(parents=True)
        os.link(primary, archive)
        result = self.apply(*self.save_plan(report), ok=False)
        self.assertIn('must not share mutable primary inode', result.stderr)
        self.assertEqual(primary.read_bytes(), original)
        self.assertEqual(primary.stat().st_ino, archive.stat().st_ino)

    def failure_recovery(self, failpoint):
        primary, original, before = self.import_original()
        recipe, _, derived, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        plan, approval = self.save_plan(report)
        result = self.apply(plan, approval, ok=False, env={'MEETING_TRANSCRIPT_TEST_FAILPOINT': failpoint})
        self.assertEqual(result.returncode, 86)
        self.assertTrue((self.settings / 'journal.md').exists())
        if failpoint == 'composite-after-archive':
            self.assertEqual(primary.read_bytes(), original)
        else:
            self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.apply(plan, approval)
        self.assertFalse((self.settings / 'journal.md').exists())
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertEqual(next((self.settings / 'transcript-archive').rglob('transcript.md')).read_bytes(), original)
        self.assertEqual(self.data((self.settings / 'state.md').read_text())['period_end'], before['period_end'])

    def test_recover_after_archive(self):
        self.failure_recovery('composite-after-archive')

    def test_recover_after_promotion(self):
        self.failure_recovery('composite-after-promotion')

    @unittest.skipUnless(shutil.which('lsof'), 'calibrated native release needs system lsof')
    def test_native_obs_rename_with_composite_keeps_stable_dependencies(self):
        recipe, _, derived, obs, granola = self.recipe_fixture()
        recording = self.obs / 'raw.mov'
        recording.write_bytes(b'synthetic OBS container')
        env = self.fake_ffprobe(dict(format=dict(duration='3480', tags=dict(creation_time='2026-08-01T09:01:00Z'))))
        initial = self.data(self.preview('--granola-dir', granola.parent, env=env).stdout)
        artifact = next(a for a in initial['artifacts'] if a['type'] == 'obs')
        key = initial['meetings'][0]['event']['key']
        # Existing calibrated release code remains exercised in its own native tests.
        # Synthetic CLI probe supplies the complete structure fields for release validation.
        binary = self.root / 'bin' / 'ffprobe'
        binary.write_text('#!' + sys.executable + '\nimport json\nprint(json.dumps({"format":{"duration":"3480","format_name":"mov","nb_streams":1,"tags":{"creation_time":"2026-08-01T09:01:00Z"}},"streams":[{"index":0,"codec_type":"video"}]}))\n')
        binary.chmod(0o700)
        # Real lsof observes only a disposable synthetic container. ffprobe remains
        # a fixture: no media decoding occurs and release guards are not bypassed.
        env['PATH'] += os.pathsep + os.environ.get('PATH', '')
        report = self.preview('--granola-dir', granola.parent, '--composite-transcript', f'{key}={recipe}',
                              '--match', f'{artifact["id"]}={key}', '--rename', artifact['id'], '--idle-source', artifact['id'],
                              '--rename-name', f'{artifact["id"]}=reviewed.mov', env=env)
        self.assertEqual(self.data(report.stdout)['artifacts'][0]['rename_blocked'], '')
        self.apply(*self.save_plan(report), '--allow-source-renames', env=env)
        self.assertFalse(recording.exists())
        self.assertTrue((self.obs / 'reviewed.mov').exists())
        self.assertEqual(next((self.project / 'meetings').rglob('transcript.md')).read_bytes(), derived.read_bytes())
        retry = self.review_existing('--granola-dir', granola.parent, env=env)
        self.assertEqual(self.data(retry.stdout)['meetings'][0]['composite_candidate']['components'][0]['path'], str(obs))

    def test_atomic_exchange_restores_unexpected_concurrent_primary(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        before = (self.settings / 'state.md').read_bytes()
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-publication')
        unexpected = primary.with_name('human-work.md')
        unexpected.write_bytes(b'concurrent human primary, never overwrite')
        unexpected.replace(primary)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('unexpected primary raced atomic exchange', stderr)
        self.assertEqual(primary.read_bytes(), b'concurrent human primary, never overwrite')
        self.assertEqual((self.settings / 'state.md').read_bytes(), before)
        self.assertEqual(next((self.settings / 'transcript-archive').rglob('transcript.md')).read_bytes(), original)

    def test_primary_parent_swap_is_refused_without_publication(self):
        primary, original, _ = self.import_original()
        recipe, _, _, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-publication')
        moved = self.root / 'moved-primary-parent'
        primary.parent.rename(moved)
        outside = self.root / 'unrelated'
        outside.mkdir()
        primary.parent.symlink_to(outside, target_is_directory=True)
        stdout, stderr = process.communicate('\n', timeout=10)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('directory changed', stderr)
        self.assertEqual((moved / 'transcript.md').read_bytes(), original)
        self.assertEqual(list(outside.iterdir()), [])

    def test_component_swap_immediately_before_publication_refuses_promotion(self):
        primary, original, _ = self.import_original()
        recipe, _, _, obs, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        process = self.start_checkpoint(*self.save_plan(report), 'composite-before-publication')
        obs.unlink()
        os.mkfifo(obs)
        stdout, stderr = process.communicate('\n', timeout=5)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertIn('regular file', stderr)
        self.assertEqual(primary.read_bytes(), original)

    def test_new_preview_reconciles_completed_promotion_and_keeps_dependencies(self):
        primary, original, _ = self.import_original()
        recipe, _, derived, _, granola = self.recipe_fixture()
        report = self.composite_preview(recipe, granola, existing=True)
        result = self.apply(*self.save_plan(report), ok=False, env={'MEETING_TRANSCRIPT_TEST_FAILPOINT': 'composite-after-promotion'})
        self.assertEqual(result.returncode, 86)
        # A fresh fixed-period plan recognizes the completed journaled operation;
        # no explicit replacement is inferred or executed a second time.
        retry = self.review_existing('--granola-dir', granola.parent)
        self.assertEqual(self.data(retry.stdout)['meetings'][0]['status'], 'imported')
        self.apply(*self.save_plan(retry))
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertEqual(next((self.settings / 'transcript-archive').rglob('transcript.md')).read_bytes(), original)
        self.assertTrue(self.data((self.settings / 'state.md').read_text())['meetings'][0]['composite'])

    def instrumented_publication(self, mode, *, fail_archive_sync=False):
        if mode == 'calendar':
            primary, original, _ = self.import_original()
            recipe, _, _, _, granola = self.recipe_fixture()
            report = self.composite_preview(recipe, granola, existing=True)
            plan_path, approval = self.save_plan(report)
        else:
            recipe, _, _, _, _ = self.recipe_fixture()
            primary = self.project / 'manual' / 'transcript.md'
            primary.parent.mkdir()
            primary.write_text(CANONICAL)
            original = primary.read_bytes()
            # Exercise installation of a new settings directory as well as a
            # completely new archive hierarchy, using fixture files only.
            self.config.unlink()
            self.settings.rmdir()
            plan = composite.prepare_publication(self.project, primary, composite.prepare_recipe(recipe),
                                                 archive_key='manual-durability', allow_promotion=True)
            document = composite.publication_markdown(plan)
            plan_path = self.root / 'manual-durability-plan.md'
            plan_path.write_text(document)
            approval = composite.sha(document.encode())
        code = r'''
import errno, json, os, stat, sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0, sys.argv[1])
import calendar_import as w
import composite_transcript as c
plan_path, approval, mode, calendar, fail = sys.argv[2:]
plan = w.load_markdown(plan_path)
publication = plan['meetings'][0]['composite_publication'] if mode == 'calendar' else plan
project = Path(publication['project'])
settings = project / '.meeting-transcript'
journal = settings / ('journal.md' if mode == 'calendar' else 'composite-publication.md')
archive = c.archive_path(project, publication['archive_key'], publication['expected_primary'])
events, required = [], {}
real_fsync, real_link, real_atomic, real_swap = os.fsync, os.link, w.canonical.atomic_write, c.swap

def signature(value):
    current = os.fstat(value) if isinstance(value, int) else Path(value).stat()
    return [current.st_dev, current.st_ino]

def fsync(descriptor):
    current = os.fstat(descriptor)
    identity = signature(descriptor)
    if fail == 'yes' and stat.S_ISDIR(current.st_mode) and archive.parent.parent.exists() and identity == signature(archive.parent.parent):
        events.append(['durability_failure', *identity])
        raise OSError(errno.EINVAL, 'instrumented unsupported directory fsync')
    real_fsync(descriptor)
    events.append(['fsync', *identity])

def link(source, destination, **kwargs):
    result = real_link(source, destination, **kwargs)
    parent = kwargs.get('dst_dir_fd')
    if parent is not None:
        identity = os.stat(destination, dir_fd=parent, follow_symlinks=False)
        if str(destination) == journal.name:
            events.append(['journal_install', identity.st_dev, identity.st_ino])
        elif str(destination) == archive.name and archive.parent.exists() and signature(parent) == signature(archive.parent):
            events.append(['archive_install', identity.st_dev, identity.st_ino])
    return result

def atomic(path, content):
    result = real_atomic(path, content)
    if Path(path) == journal:
        events.append(['journal_install', *signature(path)])
    return result

def exchange(*args):
    paths = dict(journal=journal, archive=archive, leaf=archive.parent, key=archive.parent.parent,
                 archive_root=archive.parent.parent.parent, settings=settings, project=project)
    required.update({name: signature(path) for name, path in paths.items()})
    events.append(['exchange'])
    return real_swap(*args)

error = ''
try:
    with mock.patch('os.fsync', fsync), mock.patch('os.link', link), mock.patch.object(w.canonical, 'atomic_write', atomic), mock.patch.object(c, 'swap', exchange):
        if mode == 'calendar':
            w.apply(SimpleNamespace(plan=plan_path, approve=approval, calendar=calendar, allow_source_renames=False))
        else:
            c.publish(plan, approve=approval)
except w.Error as exc:
    error = str(exc)
print(json.dumps(dict(events=events, required=required, error=error)))
'''
        result = subprocess.run([sys.executable, '-c', code, str(Path(__file__).resolve().parents[1] / 'scripts'),
                                 str(plan_path), approval, mode, str(self.calendar), 'yes' if fail_archive_sync else 'no'],
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout.strip().splitlines()[-1])
        if fail_archive_sync:
            self.assertIn('durability', report['error'])
            self.assertFalse(any(event[0] == 'exchange' for event in report['events']))
            self.assertTrue(any(event[0] == 'durability_failure' for event in report['events']))
            self.assertEqual(primary.read_bytes(), original)
            return
        self.assertEqual(report['error'], '')
        events = report['events']
        exchange = next(index for index, event in enumerate(events) if event[0] == 'exchange')
        prefix = events[:exchange]
        required = report['required']
        journal_install = max(index for index, event in enumerate(prefix) if event[0] == 'journal_install' and event[1:] == required['journal'])
        archive_install = max(index for index, event in enumerate(prefix) if event[0] == 'archive_install' and event[1:] == required['archive'])

        def assert_sync_order(names, after):
            cursor = after + 1
            for name in names:
                matches = [index for index in range(cursor, len(prefix)) if prefix[index] == ['fsync', *required[name]]]
                self.assertTrue(matches, f'missing ordered durable {name} before exchange: {prefix}')
                cursor = matches[0] + 1

        assert_sync_order(['journal', 'settings', 'project'], journal_install)
        assert_sync_order(['archive', 'leaf', 'key', 'archive_root', 'settings', 'project'], archive_install)

    def test_manual_journal_and_archive_full_ancestry_are_fsynced_before_exchange(self):
        self.instrumented_publication('manual')

    def test_calendar_journal_and_archive_full_ancestry_are_fsynced_before_exchange(self):
        self.instrumented_publication('calendar')

    def test_manual_unsupported_archive_ancestor_fsync_refuses_exchange(self):
        self.instrumented_publication('manual', fail_archive_sync=True)

    def test_calendar_unsupported_archive_ancestor_fsync_refuses_exchange(self):
        self.instrumented_publication('calendar', fail_archive_sync=True)

    def test_plain_import_cannot_silently_publish_composite(self):
        recipe, _, derived, _, _ = self.recipe_fixture()
        result = subprocess.run([sys.executable, str(Path(__file__).resolve().parents[1] / 'scripts' / 'meeting_transcript.py'),
                                 'import', str(derived), '--out', str(self.project / 'plain')],
                                text=True, capture_output=True, timeout=10)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('explicit validated recipe', result.stderr)
        self.assertFalse((self.project / 'plain').exists())

    def manual_failure_recovery(self, failpoint):
        recipe, _, derived, _, _ = self.recipe_fixture()
        primary = self.project / 'manual' / 'transcript.md'
        primary.parent.mkdir()
        primary.write_text(CANONICAL)
        binding = composite.prepare_recipe(recipe)
        plan = composite.prepare_publication(self.project, primary, binding, archive_key='manual-session', allow_promotion=True)
        document = composite.publication_markdown(plan)
        path = self.root / 'manual-plan.md'
        path.write_text(document)
        approval = composite.sha(document.encode())
        code = ('import sys; sys.path.insert(0, sys.argv[1]); '
                'import calendar_import as w, composite_transcript as c; '
                'c.publish(w.load_markdown(sys.argv[2]), approve=sys.argv[3])')
        command = [sys.executable, '-c', code, str(Path(__file__).resolve().parents[1] / 'scripts'), str(path), approval]
        failed = subprocess.run(command, text=True, capture_output=True, timeout=15,
                                env={**os.environ, 'MEETING_TRANSCRIPT_TEST_FAILPOINT': failpoint})
        self.assertEqual(failed.returncode, 86, failed.stderr)
        self.assertTrue((self.settings / 'composite-publication.md').exists())
        retry = subprocess.run(command, text=True, capture_output=True, timeout=15)
        self.assertEqual(retry.returncode, 0, retry.stderr)
        self.assertFalse((self.settings / 'composite-publication.md').exists())
        self.assertFalse((self.settings / 'state.md').exists())
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertEqual(next((self.settings / 'transcript-archive' / 'manual-session').rglob('transcript.md')).read_text(), CANONICAL)

    def test_manual_journal_recovers_after_archive(self):
        self.manual_failure_recovery('composite-after-archive')

    def test_manual_journal_recovers_after_promotion(self):
        self.manual_failure_recovery('composite-after-promotion')

    def test_publication_cannot_destroy_a_component_or_its_primary_hardlink(self):
        recipe, spec, _, obs, _ = self.recipe_fixture()
        primary = self.project / 'manual' / 'transcript.md'
        primary.parent.mkdir()
        primary.write_bytes(obs.read_bytes())
        spec['components'][0]['path'] = str(primary)
        self.write_recipe(recipe, spec)
        binding = composite.prepare_recipe(recipe)
        with self.assertRaisesRegex(workflow.Error, 'immutable composite dependency'):
            composite.prepare_publication(self.project, primary, binding, archive_key='manual', allow_promotion=True)
        obs.unlink()
        os.link(primary, obs)
        spec['components'][0]['path'] = str(obs)
        self.write_recipe(recipe, spec)
        binding = composite.prepare_recipe(recipe)
        with self.assertRaisesRegex(workflow.Error, 'independent snapshots'):
            composite.prepare_publication(self.project, primary, binding, archive_key='manual', allow_promotion=True)

    def test_manual_publication_requires_exact_approval_and_captured_old_primary(self):
        recipe, _, derived, _, _ = self.recipe_fixture()
        binding = composite.prepare_recipe(recipe)
        primary = self.project / 'manual' / 'transcript.md'
        plan = composite.prepare_publication(self.project, primary, binding, archive_key='manual-session')
        with self.assertRaisesRegex(workflow.Error, 'approval'):
            composite.publish(plan, approve='not-approved')
        composite.publish(plan, approve=composite.sha(composite.publication_markdown(plan).encode()))
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertFalse((self.settings / 'state.md').exists())
        primary.chmod(0o600)
        prior_bytes = CANONICAL.replace('\n', '\r\n').encode() + b'\r\n\r\n'
        primary.write_bytes(prior_bytes)
        with self.assertRaisesRegex(workflow.Error, 'explicit approved promotion'):
            composite.prepare_publication(self.project, primary, binding, archive_key='manual-session')
        plan = composite.prepare_publication(self.project, primary, binding, archive_key='manual-session', allow_promotion=True)
        composite.publish(plan, approve=composite.sha(composite.publication_markdown(plan).encode()))
        self.assertEqual(primary.read_bytes(), derived.read_bytes())
        self.assertEqual(next((self.settings / 'transcript-archive').rglob('transcript.md')).read_bytes(), prior_bytes)


if __name__ == '__main__':
    unittest.main()
