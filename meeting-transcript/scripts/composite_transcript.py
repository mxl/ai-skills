"""Mechanical phrase provenance and explicit, journaled composite publication.

No alignment, linguistic reconciliation or source acquisition occurs here. Offsets
are zero-based Unicode code points in parse_transcript's LF-normalized turn text.
Cross-source chronology and the truth of source speaker labels are operator claims.

Recipe: one Markdown heading and one fenced TOML block. Required top-level fields:
version=1, kind="meeting-composite-recipe", derived_path, derived_sha256,
components=[{id, provider, path, sha256}], turns=[{speaker, join, parts}].
Each part is {component_id, entry_index, start, end}, with half-open Unicode spans,
and optional separator_before exactly "", " ", LF, or LF+LF. Its default is empty
for the first part and the turn's join for subsequent parts. Composition must
match the parsed derived turn exactly, including heterogeneous whitespace.
A turn optionally supplies attribution_component and attribution_entry together;
the output speaker must equal that original label even when its phrases came
from another source. Without attribution the only permitted label is Unknown.
Join is exactly "", " ", or LF. Optional unresolved_material must be an EMPTY
list; unresolved draft entries never grant publication permission. Dependencies
must remain immutable after approval: use new recipe/derived paths for revisions.

Version 2 additionally requires scope={project,domain,team} and pinned review=
{path,sha256}. Optional terminology={path,sha256} permits a part to add all of
rule_id, rule_version, expected and output. Only exact dictionary-approved single
Unicode-letter tokens may change; original coordinates/order remain authoritative.
Review and terminology dependencies/applied coordinates are retained in the binding,
not source speech. Version 1 remains the original extractive-only contract.

Public manual API: prepare_recipe -> prepare_publication -> publication_markdown
-> external exact SHA-256 approval -> publish(plan, approve=approved_sha256).
Only the latter writes, under the shared project writer lock and its own Markdown
journal. Calendar integration durably journals before calling publish_reviewed.
"""
from __future__ import annotations

import copy
import ctypes
import fcntl
import hashlib
import os
from pathlib import Path
import re
import secrets
import stat
import sys
import tomllib

import meeting_transcript as canonical

Error = canonical.MeetingError


def workflow():
    # Lazy import keeps the standalone canonical parser free of calendar dependencies.
    import calendar_import
    return calendar_import


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def read_regular(path, *, required_mode=None, distinct_from=None):
    """Pinned ancestry, no-follow/nonblocking file read, with replacement checks."""
    path = Path(path)
    if not path.is_absolute() or '..' in path.parts:
        raise Error('composite dependencies require absolute paths without ..')
    w = workflow()
    with w.directory_anchor(path.parent, label='composite dependency') as (parent, verify):
        descriptor = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(descriptor, 'rb') as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise Error('composite dependency requires a regular file')
            if distinct_from is not None and w.file_identity(before) == distinct_from:
                raise Error('archive must not share mutable primary inode')
            if required_mode is not None and stat.S_IMODE(before.st_mode) != required_mode:
                raise Error('prior-primary archive must be read-only mode 0400; never repair user files')
            raw = handle.read()
            after = os.fstat(handle.fileno())
            current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
            fields = ('st_dev', 'st_ino', 'st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
            if any(getattr(before, field) != getattr(after, field) or getattr(before, field) != getattr(current, field) for field in fields):
                raise Error('composite dependency changed while reading')
            verify()
            snapshot = dict(device=before.st_dev, inode=before.st_ino, size=before.st_size, mtime_ns=before.st_mtime_ns)
            return raw, dict(path=str(path), sha256=sha(raw), snapshot=snapshot)


def outside(path, roots):
    for root in roots:
        root = Path(root)
        if not root.is_absolute() or '..' in root.parts or root.resolve() != root:
            raise Error('composite source roots must be canonical absolute paths')
        if Path(path).is_relative_to(root):
            raise Error('composite recipe and derived transcript must be outside source roots')


def parse_document(raw, label):
    """Read the shared Markdown/TOML envelope; schemas remain domain-specific."""
    try:
        match = re.fullmatch(r'# [^\n]+\n\n```toml\n(.*)```\n', raw.decode('utf-8'), re.S)
        if not match:
            raise Error(f'{label} requires Markdown with one fenced TOML block')
        return tomllib.loads(match[1])
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise Error(f'invalid {label} document') from exc


def exact_fields(value, required, optional=()):
    if not isinstance(value, dict) or set(value) - set(required) - set(optional) or set(required) - set(value):
        raise Error('invalid composite recipe fields')


def integer(value):
    if type(value) is not int or value < 0:
        raise Error('composite offsets/indices must be nonnegative integers')
    return value


def parse_canonical(raw):
    content = raw.decode('utf-8').replace('\r\n', '\n')
    parsed = canonical.parse_transcript(content)
    frontmatter = canonical.TRANSCRIPT_RE.fullmatch(content.rstrip('\n'))['frontmatter'].splitlines()
    headers = [index for index, line in enumerate(frontmatter) if re.match(r'''^(?:source|["']source["'])\s*:''', line)]
    types = [line for line in frontmatter if re.match(r'''^(?:type|["']type["'])\s*:''', line)]
    if len(headers) != 1 or frontmatter[headers[0]] != 'source:' or types != ['type: source']:
        raise Error('composite canonical dependencies require exactly one declared provider')
    for line in frontmatter[headers[0] + 2:]:
        if not line.strip():
            continue
        if line.startswith((' ', '\t')):
            raise Error('composite canonical dependencies require exactly one declared provider')
        break
    return parsed


def prepare_recipe(path, *, roots=()):
    """Return a speech-free immutable dependency binding; never write or fuse text."""
    roots = tuple(roots)
    outside(path, roots)
    raw, recipe_dependency = read_regular(path)
    recipe = parse_document(raw, 'composite recipe')
    v2 = type(recipe.get('version')) is int and recipe['version'] == 2
    exact_fields(recipe, ('version', 'kind', 'derived_path', 'derived_sha256', 'components', 'turns'),
                 ('unresolved_material', 'scope', 'terminology', 'review') if v2 else ('unresolved_material',))
    if v2:
        import transcript_terminology
        transcript_terminology.scope(recipe.get('scope'))
        if 'review' not in recipe:
            raise Error('version 2 composite requires an explicit pinned review')
    if 'unresolved_material' in recipe and (not isinstance(recipe['unresolved_material'], list) or recipe['unresolved_material']):
        raise Error('unresolved composite material blocks preparation/publication; resolve the draft first')
    if type(recipe['version']) is not int or recipe['version'] not in (1, 2) or recipe['kind'] != 'meeting-composite-recipe':
        raise Error('unsupported composite recipe')
    outside(recipe['derived_path'], roots)
    output, derived_dependency = read_regular(recipe['derived_path'])
    if derived_dependency['sha256'] != recipe['derived_sha256']:
        raise Error('composite derived hash mismatch')
    derived = parse_canonical(output)
    if derived['source'] != 'composite':
        raise Error('derived canonical source must be composite')
    if not isinstance(recipe['components'], list) or len(recipe['components']) < 2:
        raise Error('composite requires at least two canonical components')
    components = {}
    dependencies = []
    component_files = set()
    for component in recipe['components']:
        exact_fields(component, ('id', 'provider', 'path', 'sha256'))
        identifier = component['id']
        if not isinstance(identifier, str) or not identifier or identifier in components:
            raise Error('component IDs must be unique nonempty strings')
        content, dependency = read_regular(component['path'])
        identity = (dependency['snapshot']['device'], dependency['snapshot']['inode'])
        if identity in component_files:
            raise Error('component files must be distinct; duplicate paths/inodes are not independent components')
        component_files.add(identity)
        parsed = parse_canonical(content)
        if parsed['source'] != component['provider'] or component['provider'] not in ('obs', 'amanu', 'granola'):
            raise Error('component provider must truthfully match its original canonical source')
        if dependency['sha256'] != component['sha256']:
            raise Error('composite component hash mismatch')
        if component['path'] == recipe['derived_path']:
            raise Error('derived transcript cannot be its own component')
        components[identifier] = parsed
        dependencies.append(dict(id=identifier, provider=component['provider'], **dependency))
    terminology = None
    if 'terminology' in recipe:
        terminology_state, terminology = transcript_terminology.prepare(
            recipe['terminology'], recipe['scope'], components, read_regular, exact_fields, parse_document)
    turns = recipe['turns']
    if not isinstance(turns, list) or len(turns) != len(derived['transcript']):
        raise Error('recipe turn count differs from derived canonical transcript')
    positions = {}
    used = set()
    for turn, actual in zip(turns, derived['transcript']):
        exact_fields(turn, ('speaker', 'join', 'parts'), ('attribution_component', 'attribution_entry'))
        if turn['join'] not in ('', ' ', '\n') or not isinstance(turn['parts'], list) or not turn['parts']:
            raise Error('composite parts require an explicit safe whitespace join')
        if turn['speaker'] != actual['speaker']:
            raise Error('composite speaker differs from derived turn')
        attribution = {'attribution_component', 'attribution_entry'} & set(turn)
        if attribution:
            if len(attribution) != 2:
                raise Error('speaker attribution requires component and entry')
            try:
                label = components[turn['attribution_component']]['transcript'][integer(turn['attribution_entry'])]['speaker']
            except (KeyError, IndexError) as exc:
                raise Error('invalid original speaker attribution') from exc
            if turn['speaker'] != label:
                raise Error('composite speaker must preserve the attributed original label')
        elif turn['speaker'] != 'Unknown':
            raise Error('speaker must be Unknown or attributed to an original source label')
        phrases = []
        for index, part in enumerate(turn['parts']):
            transformed = v2 and 'rule_id' in part
            exact_fields(part, ('component_id', 'entry_index', 'start', 'end') +
                         (('rule_id', 'rule_version', 'expected', 'output') if transformed else ()), ('separator_before',))
            separator = part.get('separator_before', '' if index == 0 else turn['join'])
            if separator not in ('', ' ', '\n', '\n\n'):
                raise Error('part separator_before must be empty, one space, LF or LF+LF; speech is prohibited')
            identifier = part['component_id']
            entry_index, start, end = (integer(part[field]) for field in ('entry_index', 'start', 'end'))
            try:
                text = components[identifier]['transcript'][entry_index]['text']
            except (KeyError, IndexError) as exc:
                raise Error('invalid component turn reference') from exc
            if not start < end <= len(text) or (entry_index, start) < positions.get(identifier, (0, 0)):
                raise Error('composite phrase range is invalid, overlapping or out of source order')
            positions[identifier] = (entry_index, end)
            used.add(identifier)
            phrase = text[start:end]
            if transformed:
                if terminology is None:
                    raise Error('lexical transformations require a terminology dictionary')
                phrase = transcript_terminology.apply(terminology_state, part, text,
                                                       {d['id']: d['sha256'] for d in dependencies})
                terminology['applied'].append({field: part[field] for field in
                                              ('component_id', 'entry_index', 'start', 'end', 'rule_id', 'rule_version')})
            phrases.append(separator + phrase)
        if ''.join(phrases) != actual['text']:
            raise Error('derived speech is not composed verbatim from selected original phrases')
    if len(used) < 2:
        raise Error('composite must select phrases from at least two components')
    extra = {}
    if terminology is not None:
        extra['terminology'] = terminology
    if 'review' in recipe:
        import transcript_reconciliation
        extra['review'] = transcript_reconciliation.prepare_review(recipe['review'], recipe, components, roots=roots)
    return dict(format='canonical_composite', id=workflow().key('composite', str(path)),
                path=str(recipe['derived_path']), sha256=sha(output), content_sha256=sha(output),
                relative_path='', recipe=recipe_dependency, derived=derived_dependency, components=dependencies, **extra)


def validate_recipe(binding, *, roots=()):
    fresh = prepare_recipe(binding['recipe']['path'], roots=roots)
    if fresh != binding:
        raise Error('composite recipe, derived transcript or component dependency changed')
    output, dependency = read_regular(binding['path'])
    if dependency != binding['derived'] or sha(output) != binding['sha256']:
        raise Error('composite derived transcript changed after validation')
    return output


def primary_path(project, primary):
    project, primary = Path(project), Path(primary)
    if (not project.is_absolute() or not project.is_dir() or project.resolve() != project or not primary.is_absolute()
            or '..' in primary.parts or not primary.is_relative_to(project) or primary.name != 'transcript.md'
            or primary.is_relative_to(project / '.meeting-transcript')):
        raise Error('composite primary must be project-contained transcript.md outside settings')
    return primary


def capture_primary(project, primary):
    primary = primary_path(project, primary)
    # Missing ancestors are permitted only for a new target, never a symlink edge.
    ancestor = primary.parent
    while not ancestor.exists() and not ancestor.is_symlink():
        ancestor = ancestor.parent
    with workflow().directory_anchor(ancestor, label='composite primary ancestry'):
        pass
    if ancestor != primary.parent:
        return dict(path=str(primary), exists=False)
    with workflow().directory_anchor(primary.parent, label='composite primary capture') as (parent, verify):
        try:
            os.stat(primary.name, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            verify()
            return dict(path=str(primary), exists=False)
        raw, dependency = read_regular(primary)
        verify()
    return dict(exists=True, **dependency)


def archive_path(project, archive_key, expected):
    if not isinstance(archive_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', archive_key):
        raise Error('archive key must be a safe explicit meeting key or manual slug')
    if not re.fullmatch(r'[0-9a-f]{64}', expected['sha256']):
        raise Error('invalid prior-primary hash')
    return Path(project) / '.meeting-transcript' / 'transcript-archive' / archive_key / expected['sha256'] / 'transcript.md'


def independent_primary(primary, binding, expected):
    dependencies = [binding['recipe'], binding['derived'], *binding['components']]
    if 'terminology' in binding:
        dependencies.extend(binding['terminology']['dependencies'])
    if 'review' in binding:
        dependencies.append(binding['review']['dependency'])
    for dependency in dependencies:
        if Path(dependency['path']) == Path(primary):
            raise Error('primary must not overwrite an immutable composite dependency')
        if expected['exists'] and (dependency['snapshot']['device'], dependency['snapshot']['inode']) == (expected['snapshot']['device'], expected['snapshot']['inode']):
            raise Error('composite dependencies must be independent snapshots, not mutable old-primary hardlinks')


def prepare_publication(project, primary, binding, *, archive_key, allow_promotion=False, roots=()):
    """Read-only manual plan. Approve SHA256(publication_markdown(plan).encode())."""
    project = Path(project)
    roots = tuple(roots)
    if not isinstance(archive_key, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', archive_key):
        raise Error('archive key must be a safe explicit meeting key or manual slug')
    output = validate_recipe(binding, roots=roots)
    expected = capture_primary(project, primary)
    independent_primary(primary, binding, expected)
    if expected['exists'] and expected['sha256'] != sha(output) and not allow_promotion:
        raise Error('conflicting primary requires explicit approved promotion with captured snapshot')
    return dict(version=1, kind='composite-publication', project=str(project), primary=str(primary),
                archive_key=archive_key, binding=copy.deepcopy(binding), expected_primary=expected,
                source_roots=[str(Path(root)) for root in roots])


def validate_publication_shape(plan):
    exact_fields(plan, ('version', 'kind', 'project', 'primary', 'archive_key', 'binding', 'expected_primary', 'source_roots'))
    if type(plan['version']) is not int or plan['version'] != 1 or plan['kind'] != 'composite-publication':
        raise Error('unsupported composite publication plan')
    if not isinstance(plan['source_roots'], list) or not all(isinstance(root, str) for root in plan['source_roots']):
        raise Error('composite source roots must be a path list')
    expected = plan['expected_primary']
    exact_fields(expected, ('path', 'exists'), ('sha256', 'snapshot'))
    if type(expected['exists']) is not bool or expected['path'] != plan['primary']:
        raise Error('invalid expected prior-primary binding')
    if expected['exists'] and ('sha256' not in expected or not isinstance(expected.get('snapshot'), dict)):
        raise Error('existing prior-primary binding requires a hash and snapshot')
    if not isinstance(plan['archive_key'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}', plan['archive_key']):
        raise Error('invalid publication archive key')


def publication_markdown(plan):
    return workflow().markdown(plan, 'Composite publication approval')


def check_lock(project, lock):
    current = Path(project) / '.meeting-transcript' / 'meeting-transcript.lock'
    if lock is None or workflow().file_identity(os.fstat(lock.fileno())) != workflow().file_identity(current.lstat()) or not stat.S_ISREG(current.lstat().st_mode):
        raise Error('composite publication requires the project writer lock')
    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)


def verify_archive(project, archive_key, expected, *, archive_binding=None):
    path = archive_path(project, archive_key, expected)
    old_identity = (expected['snapshot']['device'], expected['snapshot']['inode'])
    raw, binding = read_regular(path, required_mode=0o400, distinct_from=old_identity)
    if sha(raw) != expected['sha256']:
        raise Error('prior-primary archive conflict; never overwrite')
    if archive_binding is not None and binding != archive_binding:
        raise Error('prior-primary archive identity changed during publication')
    return binding


def publication_status(plan):
    """Recognize only journaled old/new bytes, requiring the backup after promotion."""
    validate_publication_shape(plan)
    current = capture_primary(plan['project'], plan['primary'])
    expected = plan['expected_primary']
    if current == expected:
        return 'pending'
    if current.get('sha256') == plan['binding']['sha256']:
        if expected['exists'] and expected['sha256'] != current['sha256']:
            verify_archive(plan['project'], plan['archive_key'], expected)
        return 'published'
    raise Error('primary changed from approved old/new identity; manual reconciliation required')


def swap(parent, name, staging, stage):
    library = ctypes.CDLL(None, use_errno=True)
    if sys.platform == 'darwin' and hasattr(library, 'renameatx_np'):
        function, flags = library.renameatx_np, 2  # RENAME_SWAP
    elif sys.platform.startswith('linux') and hasattr(library, 'renameat2'):
        function, flags = library.renameat2, 2  # RENAME_EXCHANGE
    else:
        raise Error('atomic exchange required for safe composite promotion on this platform')
    function.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    if function(parent, os.fsencode(name), staging, os.fsencode(stage), flags):
        raise Error('atomic composite exchange failed without replacing primary')


def stage_bytes(directory, content):
    name = '.composite-' + secrets.token_hex(16)
    descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400, dir_fd=directory)
    with os.fdopen(descriptor, 'wb') as handle:
        identity = workflow().file_identity(os.fstat(handle.fileno()))
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    return name, identity


def sync_reachable(project, path, *, directory=False):
    """Fsync a file, then every pinned parent bottom-up through the existing project.

    Every newly created archive/settings entry is made reachable before destructive
    promotion. Unsupported directory/file fsync fails closed; this is an OS API
    ordering guarantee, not a claim about hardware power-loss behavior.
    """
    project, path = Path(project), Path(path)
    if not project.is_absolute() or not path.is_absolute() or '..' in path.parts or not path.is_relative_to(project):
        raise Error('durability target must remain inside the existing project')
    w = workflow()
    target_directory = path if directory else path.parent
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_NONBLOCK
    with w.directory_anchor(project, label='composite durability root') as (root, verify_root):
        descriptors = [root]
        edges = []
        leaf = None

        def verify():
            verify_root()
            for parent, name, child in edges:
                current = os.stat(name, dir_fd=parent, follow_symlinks=False)
                if not stat.S_ISDIR(current.st_mode) or w.file_identity(current) != w.file_identity(os.fstat(child)):
                    raise Error('durability ancestry changed; refusing publication')
            if leaf is not None:
                current = os.stat(path.name, dir_fd=descriptors[-1], follow_symlinks=False)
                if not stat.S_ISREG(current.st_mode) or w.file_identity(current) != w.file_identity(os.fstat(leaf)):
                    raise Error('durability file identity changed; refusing publication')

        try:
            for component in target_directory.relative_to(project).parts:
                verify()
                parent = descriptors[-1]
                child = os.open(component, flags, dir_fd=parent)
                descriptors.append(child)
                edges.append((parent, component, child))
            if not directory:
                leaf = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptors[-1])
                if not stat.S_ISREG(os.fstat(leaf).st_mode):
                    raise Error('durable recovery/archive inputs must be regular files')
                verify()
                os.fsync(leaf)
            for descriptor in reversed(descriptors):
                verify()
                os.fsync(descriptor)
            verify()
        except OSError as exc:
            raise Error('required recovery/archive durability operation failed or is unsupported') from exc
        finally:
            if leaf is not None:
                os.close(leaf)
            for descriptor in reversed(descriptors[1:]):
                os.close(descriptor)


def publish_reviewed(plan, lock, *, roots=(), validate_members=None):
    """Calendar integration: caller MUST durably journal this exact intent first.

    validate_members rechecks the relevant original recordings/packages/metadata
    immediately before publication and inside the post-exchange rollback guard.
    Manual publication has no calendar members; recipe dependencies are rechecked
    in both places regardless of whether this callback is supplied.
    """
    w = workflow()
    validate_publication_shape(plan)
    project = Path(plan['project'])
    primary = primary_path(project, plan['primary'])
    check_lock(project, lock)
    roots = tuple(roots) + tuple(plan.get('source_roots', []))
    output = validate_recipe(plan['binding'], roots=roots)
    independent_primary(primary, plan['binding'], plan['expected_primary'])
    status = publication_status(plan)
    if validate_members is not None:
        validate_members()
    if status == 'published' or plan['expected_primary'].get('sha256') == sha(output):
        return 'unchanged'
    expected = plan['expected_primary']
    old = read_regular(primary)[0] if expected['exists'] else None
    if capture_primary(project, primary) != expected:
        raise Error('primary changed before composite publication')
    settings = project / '.meeting-transcript'
    # Enforce privacy at the actual archive-creation boundary too, independently
    # of whether the calendar/manual caller already ran project setup.
    w.ensure_project_ignores(project)
    with w.directory_anchor(settings, label='composite staging') as (staging, verify_staging):
        if old is not None:
            w.checkpoint('composite-before-archive')
            w.ensure_project_ignores(project)
            archive = archive_path(project, plan['archive_key'], expected)
            with w.directory_anchor(archive.parent, create=True, label='composite archive') as (archive_fd, verify_archive_parent):
                name, identity = stage_bytes(archive_fd, old)  # COPY, never link the mutable primary inode.
                created_archive = False
                try:
                    verify_staging()
                    verify_archive_parent()
                    try:
                        os.link(name, archive.name, src_dir_fd=archive_fd, dst_dir_fd=archive_fd, follow_symlinks=False)
                        created_archive = True
                    except FileExistsError:
                        pass
                    verify_staging()
                    verify_archive_parent()
                    archive_binding = verify_archive(project, plan['archive_key'], expected)
                    sync_reachable(project, archive)
                    verify_archive(project, plan['archive_key'], expected, archive_binding=archive_binding)
                except BaseException:
                    if created_archive and w.file_identity(os.stat(archive.name, dir_fd=archive_fd, follow_symlinks=False)) == identity:
                        os.unlink(archive.name, dir_fd=archive_fd)
                    raise
                finally:
                    if w.file_identity(os.stat(name, dir_fd=archive_fd, follow_symlinks=False)) == identity:
                        os.unlink(name, dir_fd=archive_fd)
            w.failpoint('composite-after-archive')
            w.checkpoint('composite-after-archive')
        # Promotion staging also stays inside the ignored archive: an OS-level
        # interruption immediately after exchange cannot expose displaced old speech
        # in a versionable settings temporary file.
        staging_path = archive.parent if old is not None else settings
        with w.directory_anchor(staging_path, label='composite publication staging') as (publish_fd, verify_publish), w.directory_anchor(primary.parent, create=True, label='composite primary') as (parent, verify_parent):
            name, identity = stage_bytes(publish_fd, output)
            exchanged = False
            linked = False
            try:
                verify_publish()
                verify_parent()
                if capture_primary(project, primary) != expected:
                    raise Error('primary changed before atomic composite publication')
                validate_recipe(plan['binding'], roots=roots)
                w.checkpoint('composite-before-publication')
                validate_recipe(plan['binding'], roots=roots)
                verify_publish()
                verify_parent()
                if old is not None:
                    sync_reachable(project, archive)
                    verify_archive(project, plan['archive_key'], expected, archive_binding=archive_binding)
                if validate_members is not None:
                    validate_members()
                verify_publish()
                verify_parent()
                if old is None:
                    os.link(name, primary.name, src_dir_fd=publish_fd, dst_dir_fd=parent, follow_symlinks=False)
                    linked = True
                else:
                    swap(parent, primary.name, publish_fd, name)
                    exchanged = True
                    displaced, displaced_binding = read_regular(staging_path / name)
                    if displaced != old or displaced_binding['snapshot'] != expected['snapshot']:
                        raise Error('unexpected primary raced atomic exchange; refusing promotion')
                w.checkpoint('composite-after-exchange')
                validate_recipe(plan['binding'], roots=roots)
                if validate_members is not None:
                    validate_members()
                verify_publish()
                verify_parent()
                if w.file_identity(os.stat(primary.name, dir_fd=parent, follow_symlinks=False)) != identity or read_regular(primary)[0] != output:
                    raise Error('composite publication result changed')
                if old is not None:
                    verify_archive(project, plan['archive_key'], expected, archive_binding=archive_binding)
                sync_reachable(project, primary)
                os.fsync(publish_fd)
            except BaseException:
                if exchanged and w.file_identity(os.stat(primary.name, dir_fd=parent, follow_symlinks=False)) == identity:
                    swap(parent, primary.name, publish_fd, name)
                    exchanged = False
                    sync_reachable(project, primary)
                    os.fsync(publish_fd)
                elif linked and w.file_identity(os.stat(primary.name, dir_fd=parent, follow_symlinks=False)) == identity:
                    os.unlink(primary.name, dir_fd=parent)
                    sync_reachable(project, primary.parent, directory=True)
                raise
            finally:
                # After a successful exchange the displaced primary is already copied
                # into the verified archive. On rollback this is our own staged output.
                try:
                    current = os.stat(name, dir_fd=publish_fd, follow_symlinks=False)
                    allowed = identity if not exchanged else (expected['snapshot']['device'], expected['snapshot']['inode'])
                    if w.file_identity(current) == allowed:
                        os.unlink(name, dir_fd=publish_fd)
                except FileNotFoundError:
                    pass
    w.failpoint('composite-after-promotion')
    w.checkpoint('composite-after-promotion')
    return 'published'


def publish(plan, *, approve):
    """Standalone/manual API: exact-plan approval, writer lock and durable Markdown journal.

    Replay the same approved plan after an interruption; unexpected old/new bytes
    or archive changes fail closed. No calendar identity or state is manufactured.
    """
    w = workflow()
    if sha(publication_markdown(plan).encode()) != approve or plan.get('kind') != 'composite-publication':
        raise Error('composite approval must match the exact publication plan')
    validate_publication_shape(plan)
    project = Path(plan['project'])
    primary_path(project, plan['primary'])
    settings = project / '.meeting-transcript'
    with w.directory_anchor(settings, create=True, label='composite settings'):
        pass
    with w.project_lock_file(settings / 'meeting-transcript.lock') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (settings / 'journal.md').exists() or (settings / 'journal.md').is_symlink():
            raise Error('calendar recovery journal requires reconciliation before manual publication')
        validate_recipe(plan['binding'], roots=plan.get('source_roots', []))
        journal = settings / 'composite-publication.md'
        expected_journal = publication_markdown(plan).encode()
        if journal.exists() or journal.is_symlink():
            if read_regular(journal)[0] != expected_journal:
                raise Error('another composite publication requires reconciliation')
        else:
            if capture_primary(project, plan['primary']) != plan['expected_primary']:
                raise Error('primary changed since manual composite approval')
            w.ensure_project_ignores(project)
            with w.directory_anchor(settings) as (parent, verify):
                name, _ = stage_bytes(parent, expected_journal)
                try:
                    verify()
                    os.link(name, journal.name, src_dir_fd=parent, dst_dir_fd=parent, follow_symlinks=False)
                    verify()
                    os.fsync(parent)
                finally:
                    os.unlink(name, dir_fd=parent)
        _, journal_binding = read_regular(journal)
        sync_reachable(project, journal)
        publication_status(plan)
        w.ensure_project_ignores(project)
        result = publish_reviewed(plan, lock)
        with w.directory_anchor(settings, label='composite journal completion') as (parent, verify):
            if read_regular(journal)[1] != journal_binding:
                raise Error('composite recovery journal changed; refusing cleanup')
            verify()
            os.unlink(journal.name, dir_fd=parent)
            os.fsync(parent)
        return result
