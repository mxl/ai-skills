"""External OBS canonical bindings and exact basename approval; synthetic files only."""
import os
import unittest
import copy
import sys
from types import SimpleNamespace
from test_calendar_import import CalendarWorkflowTests as Helpers, CANONICAL
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
import calendar_import as workflow


class ExternalOBS(unittest.TestCase):
    _setup = Helpers.setUp

    def setUp(self):
        self._setup()
        for name, value in list(vars(self).items()):
            if isinstance(value, Path):
                setattr(self, name, value.resolve())

    event = Helpers.event
    save_calendar = Helpers.save_calendar
    run_cli = Helpers.run_cli
    preview = Helpers.preview
    data = Helpers.data
    metadata = Helpers.metadata
    package = Helpers.package
    save_plan = Helpers.save_plan
    apply = Helpers.apply
    granola_export = Helpers.granola_export
    start_checkpoint = Helpers.start_checkpoint

    def save_data(self, plan):
        return self.save_plan(SimpleNamespace(stdout=workflow.markdown(plan, 'Meeting calendar preview')))

    def recording(self, name='part.mkv'):
        path = self.obs / name
        path.write_bytes(b'synthetic recording')
        self.metadata(path)
        plan = self.data(self.preview().stdout)
        artifact = next(a for a in plan['artifacts'] if a['path'] == str(path))
        return path, artifact['id']

    def transcript(self):
        path = self.root / 'asr.md'
        path.write_bytes(CANONICAL.replace('  - amanu', '  - obs\noriginal_source: original OBS recording\nspeaker_labels: source-preserved').replace('\n', '\r\n').encode() + b'\r\n')
        return path

    def attached(self):
        recording, artifact = self.recording()
        transcript = self.transcript()
        return recording, artifact, transcript, self.preview('--obs-transcript', f'{artifact}={transcript}')

    def test_attach_import_exact_bytes_once_and_persisted_retry(self):
        recording, artifact, source, report = self.attached()
        before = source.read_bytes()
        plan = self.data(report.stdout)
        candidate = plan['meetings'][0]['transcripts'][0]
        self.assertEqual(candidate['format'], 'external_obs')
        self.assertEqual(candidate['source_snapshot'], plan['artifacts'][0]['snapshot'])
        self.apply(*self.save_plan(report))
        output = next((self.project / 'meetings').rglob('transcript.md'))
        self.assertEqual(output.read_bytes(), before)
        stamp = output.stat().st_mtime_ns
        retry = self.preview('--until', '2026-08-03T00:00:00Z', start=False)
        self.assertEqual(self.data(retry.stdout)['meetings'][0]['transcripts'][0], candidate)
        self.apply(*self.save_plan(retry))
        self.assertEqual(output.stat().st_mtime_ns, stamp)
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(recording.read_bytes(), b'synthetic recording')

    def test_changed_missing_or_replaced_attachment_refuses_before_state(self):
        for change in ('changed', 'missing', 'symlink'):
            with self.subTest(change=change):
                _, _, source, report = self.attached()
                plan, approval = self.save_plan(report)
                original = source.read_bytes()
                if change == 'changed':
                    st = source.stat()
                    source.write_bytes(original.replace(b'exact', b'other'))
                    os.utime(source, ns=(st.st_atime_ns, st.st_mtime_ns))
                else:
                    source.unlink()
                    if change == 'symlink':
                        other = self.root / 'other.md'
                        other.write_bytes(original)
                        source.symlink_to(other)
                self.apply(plan, approval, ok=False)
                self.assertFalse((self.settings / 'state.md').exists())
                self.assertFalse((self.settings / 'journal.md').exists())
                self.assertFalse((self.project / 'meetings').exists())
                source.unlink(missing_ok=True)

    def test_persisted_binding_does_not_adopt_modified_input_or_video(self):
        recording, _, source, report = self.attached()
        self.apply(*self.save_plan(report))
        source.write_bytes(source.read_bytes().replace(b'exact', b'other'))
        self.preview('--until', '2026-08-03T00:00:00Z', start=False, ok=False)
        source.write_bytes(source.read_bytes().replace(b'other', b'exact'))
        recording.write_bytes(b'changed video')
        self.preview('--until', '2026-08-03T00:00:00Z', start=False, ok=False)
        source.unlink()
        self.preview('--until', '2026-08-03T00:00:00Z', start=False, ok=False)

    def test_attachment_requires_existing_obs_and_safe_canonical_obs_source(self):
        _, artifact = self.recording()
        source = self.transcript()
        self.preview('--obs-transcript', f'unknown={source}', ok=False)
        self.package()
        amanu = next(a for a in self.data(self.preview().stdout)['artifacts'] if a['type'] == 'amanu')
        self.preview('--obs-transcript', f'{amanu["id"]}={source}', ok=False)
        source.write_text(CANONICAL)
        self.preview('--obs-transcript', f'{artifact}={source}', ok=False)
        source.write_text('Not canonical')
        self.preview('--obs-transcript', f'{artifact}={source}', ok=False)
        source.unlink()
        os.mkfifo(source)
        self.preview('--obs-transcript', f'{artifact}={source}', ok=False)
        source.unlink()
        source = self.transcript()
        link = self.root / 'linked.md'
        link.symlink_to(source)
        self.preview('--obs-transcript', f'{artifact}={link}', ok=False)
        nested = self.obs / 'asr.md'
        nested.write_bytes(source.read_bytes())
        self.preview('--obs-transcript', f'{artifact}={nested}', ok=False)

    def test_competition_requires_explicit_selection_and_retains_pending_binding(self):
        self.package()
        _, artifact, source, report = self.attached()
        meeting = self.data(report.stdout)['meetings'][0]
        self.assertEqual(meeting['status'], 'pending')
        self.apply(*self.save_plan(report))
        candidate = next(t for t in meeting['transcripts'] if t['path'] == str(source))
        retry = self.preview('--until', '2026-08-03T00:00:00Z', '--transcript', f'{meeting["event"]["key"]}={candidate["id"]}', start=False)
        self.assertEqual(self.data(retry.stdout)['meetings'][0]['status'], 'ready')
        self.apply(*self.save_plan(retry))
        self.assertEqual(next((self.project / 'meetings').rglob('transcript.md')).read_bytes(), source.read_bytes())

    def test_rename_names_validate_basename_extension_type_and_corresponding_request(self):
        _, artifact = self.recording()
        self.preview('--rename-name', f'{artifact}=part-one.mkv', ok=False)
        for name in ('', '.', '..', '../part.mkv', 'a/b.mkv', 'a\\b.mkv', 'a.mp4', 'a.mkv ', 'a\n.mkv'):
            with self.subTest(name=name):
                self.preview('--rename', artifact, '--rename-name', f'{artifact}={name}', ok=False)
        self.preview('--rename', 'unknown', '--rename-name', 'unknown=one.mkv', ok=False)
        export = self.granola_export()
        granola = next(a for a in self.data(self.preview('--granola-dir', export.parent).stdout)['artifacts'] if a['type'] == 'granola')
        self.preview('--granola-dir', export.parent, '--rename', granola['id'], '--rename-name', f'{granola["id"]}=renamed.md', ok=False)

    def test_multipart_custom_names_are_distinct_and_duplicates_blocked(self):
        first, a = self.recording('part1.mkv')
        second, b = self.recording('part2.mkv')
        report = self.preview('--rename', a, '--rename', b, '--idle-source', a, '--idle-source', b,
                              '--rename-name', f'{a}=meeting-part1.mkv', '--rename-name', f'{b}=meeting-part2.mkv')
        artifacts = self.data(report.stdout)['artifacts']
        self.assertTrue(all(not x['rename_blocked'] for x in artifacts))
        self.apply(*self.save_plan(report), '--allow-source-renames')
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())
        self.assertTrue((self.obs / 'meeting-part1.mkv').exists())
        self.assertTrue((self.obs / 'meeting-part2.mkv').exists())
        report = self.preview('--until', '2026-08-03T00:00:00Z', '--rename', a, '--rename', b,
                              '--idle-source', a, '--idle-source', b, '--rename-name', f'{a}=same.mkv', '--rename-name', f'{b}=same.mkv', start=False)
        self.assertTrue(all('duplicate planned' in x['rename_blocked'] for x in self.data(report.stdout)['artifacts']))
        self.apply(*self.save_plan(report), '--allow-source-renames')
        self.assertFalse((self.obs / 'same.mkv').exists())

    def test_plan_rejects_divergent_candidate_membership_and_duplicate_ids(self):
        _, _, source, report = self.attached()
        base = self.data(report.stdout)
        other = self.root / 'different.md'
        other.write_bytes(source.read_bytes().replace(b'exact', b'other'))
        replacement = copy.deepcopy(base['meetings'][0]['transcripts'][0])
        raw, snapshot = workflow.external_obs_prepare(other)
        replacement.update(path=str(other), sha256=workflow.digest(raw), content_sha256=workflow.digest(raw), input_snapshot=snapshot)
        mutations = (
            lambda p: p['meetings'][0]['transcripts'].__setitem__(0, replacement),
            lambda p: p['artifacts'].append(copy.deepcopy(p['artifacts'][0])),
            lambda p: p['artifacts'][0]['transcripts'].append(copy.deepcopy(p['artifacts'][0]['transcripts'][0])),
            lambda p: p['meetings'][0]['artifact_ids'].clear(),
            lambda p: p['meetings'][0]['transcripts'].clear(),
            lambda p: p['meetings'][0].update(selected_transcript='not-a-candidate'),
        )
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                plan = copy.deepcopy(base)
                mutate(plan)
                self.apply(*self.save_data(plan), ok=False)
                self.assertFalse((self.settings / 'journal.md').exists())
                self.assertFalse((self.settings / 'state.md').exists())
                self.assertFalse((self.project / 'meetings').exists())

    def test_apply_rechecks_outside_source_roots_even_when_plan_copies_agree(self):
        _, artifact, source, report = self.attached()
        plan = self.data(report.stdout)
        inside = self.obs / 'canonical.md'
        inside.write_bytes(source.read_bytes())
        raw, snapshot = workflow.external_obs_prepare(inside)
        candidate = plan['artifacts'][0]['transcripts'][0]
        candidate.update(path=str(inside), id=workflow.key('external_obs', artifact, str(inside)),
                         input_snapshot=snapshot, sha256=workflow.digest(raw), content_sha256=workflow.digest(raw))
        plan['meetings'][0]['transcripts'] = [copy.deepcopy(candidate)]
        plan['meetings'][0]['selected_transcript'] = candidate['id']
        result = self.apply(*self.save_data(plan), ok=False)
        self.assertIn('outside original source roots', result.stderr)
        self.assertFalse((self.settings / 'state.md').exists())

    def test_unverified_metadata_bytes_and_absence_are_bound_independently(self):
        recording, artifact = self.recording()
        metadata = recording.with_name(recording.name + '.meeting.toml')
        source = self.transcript()
        event_key = self.data(self.preview().stdout)['meetings'][0]['event']['key']
        for mutation in ('changed', 'deleted', 'appeared'):
            with self.subTest(mutation=mutation):
                if mutation == 'appeared':
                    metadata.unlink(missing_ok=True)
                else:
                    metadata.write_text('schema = "unknown-schema"\n')
                report = self.preview('--obs-transcript', f'{artifact}={source}', '--match', f'{artifact}={event_key}', env={'PATH': ''})
                plan = self.data(report.stdout)
                self.assertEqual(plan['artifacts'][0]['status'], 'unverified')
                self.assertEqual(plan['meetings'][0]['status'], 'ready')
                if mutation == 'deleted':
                    metadata.unlink()
                else:
                    metadata.write_text('schema = "different-schema"\n')
                result = self.apply(*self.save_plan(report), ok=False)
                self.assertIn('metadata changed', result.stderr)
                self.assertFalse((self.settings / 'state.md').exists())
                self.assertFalse((self.project / 'meetings').exists())

    def check_external_reopen(self, replacement):
        _, _, source, report = self.attached()
        plan, approval = self.save_plan(report)
        process = self.start_checkpoint(plan, approval, 'before-import')
        source.unlink()
        if replacement == 'fifo':
            os.mkfifo(source)
        else:
            # The target is itself a FIFO: following the symlink would block an unsafe reader.
            target = self.root / 'never-open.md'
            os.mkfifo(target)
            source.symlink_to(target)
        stdout, stderr = process.communicate('\n', timeout=5)
        self.assertNotEqual(process.returncode, 0, stdout)
        self.assertRegex(stderr, r'(regular file|symbolic links|symlink)')
        self.assertFalse((self.settings / 'state.md').exists())
        self.assertFalse((self.project / 'meetings').exists())

    def test_external_before_import_reopen_rejects_fifo_promptly(self):
        self.check_external_reopen('fifo')

    def test_external_before_import_reopen_never_follows_symlink(self):
        self.check_external_reopen('symlink')

    def test_external_rename_and_repeat_preserves_binding_and_original_sidecar(self):
        recording, artifact, source, _ = self.attached()
        metadata = recording.with_name(recording.name + '.meeting.toml')
        metadata_bytes = metadata.read_bytes()
        original = source.read_bytes()
        report = self.preview('--obs-transcript', f'{artifact}={source}', '--rename', artifact,
                              '--idle-source', artifact, '--rename-name', f'{artifact}=custom-part1.mkv')
        candidate_id = self.data(report.stdout)['meetings'][0]['selected_transcript']
        self.apply(*self.save_plan(report), '--allow-source-renames')
        destination = self.obs / 'custom-part1.mkv'
        retry = self.preview('--until', '2026-08-03T00:00:00Z', start=False)
        persisted = self.data(retry.stdout)['artifacts'][0]
        self.assertEqual(persisted['id'], artifact)
        self.assertEqual(persisted['original_path'], str(recording))
        self.assertEqual(persisted['metadata_path'], str(metadata))
        self.assertEqual(persisted['path'], str(destination))
        binding = persisted['transcripts'][0]
        self.assertEqual(binding['id'], candidate_id)
        self.assertEqual(binding['source_path'], str(destination))
        self.assertEqual(binding['source_snapshot'], workflow.artifact_snapshot(destination, True))
        self.apply(*self.save_plan(retry))
        self.assertEqual(metadata.read_bytes(), metadata_bytes)
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(next((self.project / 'meetings').rglob('transcript.md')).read_bytes(), original)

    def test_two_identical_videos_keep_separate_bindings_and_dedupe_shared_canonical(self):
        first, a = self.recording('first.mkv')
        second, b = self.recording('second.mkv')
        self.assertNotEqual(first.stat().st_ino, second.stat().st_ino)
        self.assertEqual(first.read_bytes(), second.read_bytes())
        source = self.transcript()
        separate = self.root / 'separate.md'
        separate.write_bytes(source.read_bytes().replace(b'exact', b'other'))
        competing = self.preview('--obs-transcript', f'{a}={source}', '--obs-transcript', f'{b}={separate}')
        self.assertEqual(self.data(competing.stdout)['meetings'][0]['reason'], 'choose competing transcripts')
        flags = ['--obs-transcript', f'{a}={source}', '--obs-transcript', f'{b}={source}',
                 '--rename', a, '--rename', b, '--idle-source', a, '--idle-source', b,
                 '--rename-name', f'{a}=first-renamed.mkv', '--rename-name', f'{b}=second-renamed.mkv']
        report = self.preview(*flags)
        plan = self.data(report.stdout)
        meeting = plan['meetings'][0]
        self.assertEqual(meeting['status'], 'ready')
        self.assertEqual(len(meeting['transcripts']), 2)
        self.assertEqual(len({t['id'] for t in meeting['transcripts']}), 2)
        self.assertEqual(len({t['content_sha256'] for t in meeting['transcripts']}), 1)
        self.apply(*self.save_plan(report), '--allow-source-renames')
        retry = self.preview('--until', '2026-08-03T00:00:00Z', start=False)
        persisted = self.data(retry.stdout)
        self.assertEqual({t['id'] for t in persisted['meetings'][0]['transcripts']}, {t['id'] for t in meeting['transcripts']})
        self.assertEqual({x['id'] for x in persisted['artifacts']}, {a, b})
        for artifact in persisted['artifacts']:
            self.assertEqual(artifact['transcripts'][0]['source_path'], artifact['path'])
            self.assertEqual(artifact['transcripts'][0]['source_snapshot'], artifact['snapshot'])
        self.apply(*self.save_plan(retry))
        self.assertEqual(len(list((self.project / 'meetings').rglob('transcript.md'))), 1)

    def test_after_rename_recovery_relocates_external_binding_without_provenance_changes(self):
        recording, artifact, source, _ = self.attached()
        metadata = recording.with_name(recording.name + '.meeting.toml')
        original_metadata = metadata.read_bytes()
        original_transcript = source.read_bytes()
        report = self.preview('--obs-transcript', f'{artifact}={source}', '--rename', artifact,
                              '--idle-source', artifact, '--rename-name', f'{artifact}=recovered.mkv')
        plan, approval = self.save_plan(report)
        candidate_id = self.data(report.stdout)['meetings'][0]['selected_transcript']
        failed = self.apply(plan, approval, '--allow-source-renames', ok=False,
                            env={'MEETING_TRANSCRIPT_TEST_FAILPOINT': 'after-rename'})
        self.assertEqual(failed.returncode, 86)
        self.assertTrue((self.settings / 'journal.md').exists())
        self.assertFalse(recording.exists())
        retry = self.preview('--until', '2026-08-03T00:00:00Z')
        persisted = self.data(retry.stdout)['artifacts'][0]
        self.assertEqual(persisted['id'], artifact)
        self.assertEqual(persisted['original_path'], str(recording))
        self.assertEqual(persisted['metadata_path'], str(metadata))
        self.assertEqual(persisted['transcripts'][0]['id'], candidate_id)
        self.assertEqual(persisted['transcripts'][0]['source_path'], str(self.obs / 'recovered.mkv'))
        self.assertEqual(persisted['transcripts'][0]['source_snapshot'], persisted['snapshot'])
        self.apply(*self.save_plan(retry))
        self.assertFalse((self.settings / 'journal.md').exists())
        self.assertEqual(metadata.read_bytes(), original_metadata)
        self.assertEqual(source.read_bytes(), original_transcript)
        self.assertEqual(next((self.project / 'meetings').rglob('transcript.md')).read_bytes(), original_transcript)

    def review_existing(self, *flags, ok=True, env=None):
        return self.run_cli('preview', '--project', self.project, '--global-config', self.global_config,
                            '--calendar', self.calendar, '--existing-period', *flags, ok=ok, env=env)

    def test_existing_period_requires_successful_state_and_rejects_range_overrides(self):
        result = self.review_existing(ok=False)
        self.assertIn('requires existing successful state', result.stderr)
        self.assertFalse((self.settings / 'state.md').exists())
        self.apply(*self.save_plan(self.preview()))
        for flag, value in (('--since', '2026-08-01T00:00:00Z'), ('--until', '2026-08-02T00:00:00Z')):
            result = self.review_existing(flag, value, ok=False)
            self.assertIn('conflicts with --since/--until', result.stderr)
        self.assertFalse((self.project / 'meetings').exists())

    def test_existing_period_attach_import_and_rename_preserves_successful_boundary(self):
        self.events.append(self.event('two', title='Other'))
        self.save_calendar()
        self.package()
        self.apply(*self.save_plan(self.preview()))
        before = self.data((self.settings / 'state.md').read_text())
        first_output = next((self.project / 'meetings').rglob('transcript.md'))
        original_output = first_output.read_bytes()
        first, second = self.obs / 'old-event.mkv', self.obs / 'pending-event.mkv'
        first.write_bytes(b'synthetic old recording')
        second.write_bytes(b'synthetic pending recording')
        self.metadata(first)
        self.metadata(second, event=self.events[1])
        discovered = self.data(self.review_existing().stdout)['artifacts']
        a = next(x['id'] for x in discovered if x['path'] == str(first))
        b = next(x['id'] for x in discovered if x['path'] == str(second))
        source = self.transcript()
        report = self.review_existing('--obs-transcript', f'{a}={source}', '--obs-transcript', f'{b}={source}',
                                      '--rename', a, '--rename', b, '--idle-source', a, '--idle-source', b,
                                      '--rename-name', f'{a}=old-reviewed.mkv', '--rename-name', f'{b}=pending-reviewed.mkv')
        plan = self.data(report.stdout)
        self.assertTrue(plan['existing_period'])
        self.assertEqual(plan['period_start'], before['initial_start'])
        self.assertEqual(plan['period_end'], before['period_end'])
        self.assertEqual(plan['state_generation'], before['generation'])
        self.assertEqual({m['status'] for m in plan['meetings']}, {'ready', 'imported'})
        self.apply(*self.save_plan(report), '--allow-source-renames')
        after = self.data((self.settings / 'state.md').read_text())
        self.assertEqual(after['period_end'], before['period_end'])
        self.assertEqual(after['initial_start'], before['initial_start'])
        self.assertEqual(after['generation'], before['generation'] + 1)
        self.assertFalse(first.exists())
        self.assertFalse(second.exists())
        self.assertTrue((self.obs / 'old-reviewed.mkv').exists())
        self.assertTrue((self.obs / 'pending-reviewed.mkv').exists())
        self.assertEqual(first_output.read_bytes(), original_output)
        self.assertEqual(len(list((self.project / 'meetings').rglob('transcript.md'))), 2)
        retry = self.review_existing()
        self.apply(*self.save_plan(retry))
        self.assertEqual(self.data((self.settings / 'state.md').read_text())['period_end'], before['period_end'])

    def test_existing_period_excludes_new_native_work_and_default_remains_incremental(self):
        self.package()
        self.apply(*self.save_plan(self.preview()))
        state_before = (self.settings / 'state.md').read_bytes()
        self.events.append(self.event('new', title='New meeting', start='2026-08-02T09:00:00Z', end='2026-08-02T10:00:00Z'))
        self.save_calendar()
        recording = self.obs / 'raw.mov'
        recording.write_bytes(b'synthetic later container')
        env = self.fake_ffprobe(dict(format=dict(duration='3480', tags=dict(creation_time='2026-08-02T09:01:00Z'))))
        review = self.review_existing(env=env)
        plan = self.data(review.stdout)
        native = next(a for a in plan['artifacts'] if a['type'] == 'obs')
        self.assertEqual(native['event_key'], '')
        self.assertIn('outside existing-period cutoff', native['warning'])
        self.assertEqual(len(plan['meetings']), 1)
        self.assertFalse(any(native['id'] in m['artifact_ids'] for m in plan['meetings']))
        self.assertEqual((self.settings / 'state.md').read_bytes(), state_before)
        result = self.preview(start=False, env=env, ok=False)
        self.assertIn('period end must be after period start', result.stderr)
        incremental = self.data(self.preview('--until', '2026-08-03T00:00:00Z', start=False, env=env).stdout)
        self.assertFalse(incremental['existing_period'])
        self.assertEqual(incremental['period_start'], '2026-08-02T00:00:00+00:00')
        self.assertEqual(incremental['period_end'], '2026-08-03T00:00:00+00:00')
        self.assertEqual(len(incremental['meetings']), 2)
        self.apply(*self.save_plan(review), env=env)
        self.assertEqual(self.data((self.settings / 'state.md').read_text())['period_end'], plan['period_end'])
        self.assertEqual(len(list((self.project / 'meetings').rglob('transcript.md'))), 1)

    def test_native_obs_without_sidecars_keeps_release_independent(self):
        recording = self.obs / 'raw.mov'
        recording.write_bytes(b'synthetic container')
        env = self.fake_ffprobe(dict(format=dict(duration='3480', tags=dict(creation_time='2026-08-01T09:01:00Z'))))
        initial = self.data(self.preview(env=env).stdout)
        artifact = initial['artifacts'][0]
        source = self.transcript()
        event_key = initial['meetings'][0]['event']['key']
        report = self.preview('--obs-transcript', f'{artifact["id"]}={source}', '--match', f'{artifact["id"]}={event_key}', '--rename', artifact['id'], env=env)
        plan = self.data(report.stdout)
        self.assertEqual(plan['meetings'][0]['status'], 'ready')
        self.assertFalse(plan['artifacts'][0]['safe'])
        self.assertIn('--idle-source', plan['artifacts'][0]['rename_blocked'])
        self.apply(*self.save_plan(report), env=env)
        self.assertEqual(list(self.obs.iterdir()), [recording])
        retry = self.preview('--until', '2026-08-03T00:00:00Z', start=False, env=env)
        self.assertEqual(len(self.data(retry.stdout)['meetings'][0]['transcripts']), 1)
        source.unlink()
        before = (self.settings / 'state.md').read_bytes()
        self.apply(*self.save_plan(retry), env=env, ok=False)
        self.assertEqual((self.settings / 'state.md').read_bytes(), before)
        self.preview('--until', '2026-08-03T00:00:00Z', start=False, env=env, ok=False)

    fake_ffprobe = Helpers.fake_ffprobe

    def test_edited_proposed_path_cannot_override_approved_basename(self):
        _, artifact = self.recording()
        report = self.preview('--rename', artifact, '--idle-source', artifact, '--rename-name', f'{artifact}=one.mkv')
        report.stdout = report.stdout.replace(str(self.obs / 'one.mkv'), str(self.obs / 'two.mkv'))
        result = self.apply(*self.save_plan(report), '--allow-source-renames', ok=False)
        self.assertIn('rename destination differs', result.stderr)
        self.assertFalse((self.settings / 'state.md').exists())


# Avoid collecting the imported helper TestCase a second time.
del Helpers

if __name__ == '__main__':
    unittest.main()
