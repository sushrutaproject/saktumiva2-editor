"""
Saktumiva editor -- local server.

Serves the editing screen in your web browser and reads/writes the TEI files of one
section folder at a time on your own computer. Nothing is sent anywhere else, except
that "Check for updates" asks GitHub for the latest release, the Monier-Williams dictionary is
downloaded from GitHub the first time you look a word up, and your browser fetches manuscript
images from the archives' IIIF servers.

Every save:
  * refuses if the file's content changed on disk since it was loaded,
  * refuses if the new file is not well-formed XML or has duplicate xml:ids,
  * writes the file, then commits it to git if the folder is in a git repo,
    and says so when git refuses the commit.
A save of several files (merge, split) writes all of them or, if one fails, none.
Changes not yet saved are kept as a recovery copy with the editor's own files (not in the
project), so that a browser crash or a closed window does not lose them.
Requests made by a page of another website are refused.
Only the Python standard library is used.
"""

import hashlib
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import xml.etree.ElementTree as ET
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from . import __version__, dictionary, patches, paths, pdfexport, project, translation, updates
from .project import CONFIG_NAME, load_config

HERE = Path(__file__).resolve().parent
APP_DIR = HERE / 'app'
XMLID = '{http://www.w3.org/XML/1998/namespace}id'
TEI = '{http://www.tei-c.org/ns/1.0}'
BLOCK_RE = r'[A-Za-z0-9_.\-]+'
# Saktumiva files the editor uses; the rest of the submodule is not served
SAKTUMIVA_SERVED = ('saktumiva/lib/', 'saktumiva/editmode/openseadragon/')

mimetypes.add_type('text/javascript', '.mjs')
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('application/xml', '.xml')


def publish_target(cfg: dict, folder: Path = None) -> str:
    """Where the edition with the full apparatus is written (inside the section folder): "publishTo" if it is
    set; for a working file named …_working.xml, the same name without _working (unless that is the edition, a
    witness, or a file of another kind already in the folder, or the section has already published to the
    other name); else <working file>_with-apparatus.xml."""
    if cfg.get('publishTo'):
        return cfg['publishTo']
    stem = Path(cfg.get('edition') or 'edition.xml').stem
    fallback = f'{stem}_with-apparatus.xml'
    plain = project.plain_name(cfg.get('edition'))
    if plain and plain not in [cfg.get('edition')] + list(cfg.get('witnesses') or []):
        if folder is None or not ((folder / fallback).exists() or ((folder / plain).exists() and not project.has_apparatus(folder / plain))):
            return plain
    return fallback


# ------------------------------------------------------------------ git

def git(folder: Path, *args, check=False):
    try:
        return subprocess.run(['git', *args], cwd=folder, capture_output=True, text=True,
                              timeout=30, check=check, **_no_window())
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
        return None


def _no_window():
    # on Windows, don't flash a console window for every git command
    return {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}


def in_git_repo(folder: Path) -> bool:
    r = git(folder, 'rev-parse', '--is-inside-work-tree')
    return bool(r and r.returncode == 0 and r.stdout.strip() == 'true')


# a remote on GitHub, in any of the forms git accepts: https://github.com/owner/repo(.git),
# git@github.com:owner/repo(.git), ssh://git@github.com/owner/repo(.git) (and a user name or token before the host)
GITHUB_REMOTE = re.compile(r'^(?:(?:https?|ssh|git)://(?:[^@/]*@)?(?:www\.)?github\.com(?::\d+)?/|(?:[^@/:]+@)?github\.com:)'
                           r'([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$', re.IGNORECASE)


def github_repo(url: str):
    """'owner/repo' if `url` is a GitHub remote, else None. Nothing else of the URL (a token, say) is kept."""
    m = GITHUB_REMOTE.match((url or '').strip())
    return f'{m.group(1)}/{m.group(2)}' if m else None


def github_status(folder) -> dict:
    """Whether the section's XML files are in a git repository that has a GitHub remote, which Publish
    needs: the published edition goes on the web from GitHub (GitHub Pages). Answers
    {'github': True, 'repo': 'owner/repo', 'remote': name} or {'github': False, 'reason': why}."""
    if not folder:
        return {'github': False, 'reason': 'No section is open.'}
    folder = Path(folder)
    if git(folder, '--version') is None:
        return {'github': False, 'reason': 'git was not found on this computer.'}
    if not in_git_repo(folder):
        return {'github': False, 'reason': 'The section folder is not in a git repository.'}
    r = git(folder, 'remote', '-v')
    remotes = {}
    for line in (r.stdout if r and r.returncode == 0 else '').splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] not in remotes:
            remotes[parts[0]] = parts[1]
    for name in sorted(remotes, key=lambda n: (n != 'origin', n)):      # origin first
        repo = github_repo(remotes[name])
        if repo:
            return {'github': True, 'repo': repo, 'remote': name}
    return {'github': False, 'reason': 'The git repository of the section folder has no remote on GitHub.' if remotes
            else 'The git repository of the section folder is not connected to any repository on GitHub (it has no remote).'}


# ------------------------------------------------------------------ the version of a file on disk

def file_stamp(path: Path) -> str:
    """What the page is given as the version of a file it loaded ("mtimes" in the API): the modification
    time and a fingerprint of the content. A save is refused when the file's content is no longer the one
    the page loaded, even if the time stamp is the same (a restored Dropbox version, a copy made by
    cp -p or rsync); a file only touched, with the same content, can still be saved over."""
    return f'{os.stat(path).st_mtime_ns}-{hashlib.sha256(path.read_bytes()).hexdigest()[:20]}'


def unchanged_since(path: Path, base) -> bool:
    """Whether the file on disk is still the version `base` (a stamp from file_stamp) stands for."""
    try:
        now = file_stamp(path)
    except OSError:
        return False
    base = str(base or '')
    if '-' not in base:          # a bare modification time
        return base == now.split('-')[0]
    return base.split('-', 1)[1] == now.split('-', 1)[1]


class WriteFailed(OSError):
    """A save could not be written. `message` says what happened, and whether the files are as they were."""
    def __init__(self, message):
        super().__init__(message)
        self.message = message


def replace_together(pairs):
    """Write each (path, text) pair, all or none: every text goes to a temporary file first, and then the
    files are swapped in. If anything fails, the files already swapped get their old content back and the
    temporary files are removed. Raises WriteFailed."""
    tmps, done, old = [], [], {}
    try:
        for path, text in pairs:
            tmp = path.with_name(path.name + '.saving')
            tmps.append(tmp)
            tmp.write_text(text, encoding='utf-8', newline='')
            if path.exists():
                try:
                    shutil.copymode(path, tmp)      # keep the file's permissions (git records them)
                except OSError:
                    pass
        old = {path: path.read_bytes() if path.exists() else None for path, _ in pairs}
        for (path, _), tmp in zip(pairs, tmps):
            os.replace(tmp, path)
            done.append(path)
    except OSError as e:
        lost = []
        for path in reversed(done):
            try:
                if old[path] is None:
                    path.unlink()
                else:
                    back = path.with_name(path.name + '.restoring')
                    back.write_bytes(old[path])
                    os.replace(back, path)
            except OSError:
                lost.append(path.name)
        names = ', '.join(p.name for p, _ in pairs)
        if lost:
            raise WriteFailed(f'{names} could not be written ({e}), and {", ".join(lost)} could not be put back as '
                              'it was: restore it from git (History) before going on.') from e
        raise WriteFailed(f'{names} could not be written ({e}). Nothing was changed: the files are as they were.') from e
    finally:
        for tmp in tmps:
            try:
                tmp.unlink()
            except OSError:
                pass


# ------------------------------------------------------------------ checks

def check_xml(text: str, name: str):
    """Return list of problems (empty = fine)."""
    try:
        root = ET.fromstring(text.encode('utf-8'))
    except ET.ParseError as e:
        return [f'{name} would not be well-formed XML: {e}']
    seen, dups = set(), set()
    for el in root.iter():
        i = el.get(XMLID)
        if i:
            if i in seen:
                dups.add(i)
            seen.add(i)
    probs = [f'{name}: duplicate xml:id "{d}"' for d in sorted(dups)]
    return probs


def note_warnings(text: str):
    """Warnings (not refusals) about note targets that point nowhere."""
    try:
        root = ET.fromstring(text.encode('utf-8'))
    except ET.ParseError:
        return []
    ids = {el.get(XMLID) for el in root.iter() if el.get(XMLID)}
    out = []
    for so in root.iter(TEI + 'standOff'):
        if so.get('type') == 'apparatus':
            continue
        for n in so.iter(TEI + 'note'):
            for t in (n.get('target') or '').split():
                if t.lstrip('#') not in ids:
                    out.append(f'note target {t} matches no xml:id')
    return out


def check_alignments(aligns: dict):
    errors = []
    for block, xml in aligns.items():
        if not re.fullmatch(BLOCK_RE, block):
            errors.append(f'bad passage id {block!r}')
        else:
            errors += check_xml(xml, f'alignment {block}')
    return errors


# ------------------------------------------------------------------ server

class Handler(SimpleHTTPRequestHandler):
    folder: Path = None          # the section being edited (None: the project chooser is shown)
    port: int = 8800
    lock = threading.Lock()

    def log_message(self, fmt, *args):
        # keep the terminal quiet: only saves and real errors are shown
        msg = fmt % args if args else fmt
        if '/api/save' in msg or (fmt.startswith('code') and args and args[0] not in (404, HTTPStatus.NOT_FOUND)):
            sys.stderr.write(msg + '\n')

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def _json(self, obj, status=200):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _body(self, data: bytes, ctype: str):
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_json(self):
        length = int(self.headers.get('Content-Length', 0))
        return json.loads(self.rfile.read(length).decode('utf-8'))

    def _safe(self, rel: str) -> Path:
        base = self.folder.resolve()
        p = (base / rel).resolve()
        if base not in p.parents and p != base:
            raise PermissionError(rel)
        return p

    # Only pages served by this server may use it: refuse other host names (DNS rebinding)
    # and requests from an editor window still open on a section that is no longer the current one.
    def _host_ok(self) -> bool:
        host = (self.headers.get('Host') or '').lower()
        return host in {f'127.0.0.1:{self.port}', f'localhost:{self.port}', f'[::1]:{self.port}'}

    # Browsers say with every request where it comes from. A page of another website (or of another
    # program on this computer) must not read the project's files or use the API; a request typed into
    # the address bar ("none"), one from the editor's own pages, and one from a program that is not a
    # browser (no such header) are let through.
    def _foreign(self) -> bool:
        return (self.headers.get('Sec-Fetch-Site') or '').lower() in ('cross-site', 'same-site')

    def _stale(self) -> bool:
        sent = unquote(self.headers.get('X-Saktumiva-Folder') or '')
        return bool(sent) and (self.folder is None or sent != str(self.folder))

    def _refuse_stale(self):
        return self._json({'ok': False, 'stale': True, 'errors': [
            'The editor has been switched to another section in a different window. '
            'Nothing was saved here. Reload this page.']}, 409)

    def translate_path(self, path):
        path = unquote(urlparse(path).path)
        if path in ('', '/'):
            return str(APP_DIR / ('index.html' if self.folder else 'chooser.html'))
        if path == '/choose':
            return str(APP_DIR / 'chooser.html')
        if path.startswith('/project/'):
            if not self.folder:
                raise PermissionError(path)
            return str(self._safe(path[len('/project/'):]))
        p = (APP_DIR / path.lstrip('/')).resolve()
        if APP_DIR not in p.parents:
            raise PermissionError(path)
        rel = p.relative_to(APP_DIR).as_posix()
        if rel.startswith('saktumiva/') and not rel.startswith(SAKTUMIVA_SERVED):
            raise PermissionError(path)
        return str(p)

    def do_GET(self):
        if not self._host_ok():
            return self.send_error(HTTPStatus.FORBIDDEN, 'Unknown host')
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path.startswith('/api/') or u.path.startswith('/project/'):
            if self._foreign():
                return self.send_error(HTTPStatus.FORBIDDEN, 'Request from another website')
            if self._stale():
                return self._refuse_stale()
        if u.path == '/api/state':
            return self._json({'app': 'saktumiva-editor', 'version': __version__, 'folder': str(self.folder) if self.folder else None,
                               'section': self.folder.name if self.folder else None,
                               'install': updates.install_kind(), 'patchProblems': patches.check_all()})
        if u.path == '/api/recent':
            return self._json({'recent': project.recent()})
        if u.path == '/api/prefs':
            return self._json({'prefs': project.prefs()})
        if u.path == '/api/browse':
            return self._browse(q.get('path'))
        if u.path == '/api/project':
            try:
                return self._json({'ok': True, **project.discover(Path(q.get('path') or ''))})
            except (FileNotFoundError, OSError) as e:
                return self._json({'ok': False, 'errors': [str(e)]}, 404)
        if u.path == '/api/setup':
            return self._setup_info(q.get('path'))
        if u.path == '/api/update-check':
            return self._json(updates.check())
        if u.path == '/api/dictionary/status':
            return self._json(dictionary.status())
        if u.path == '/api/dictionary/lookup':
            if dictionary.status()['state'] != 'ready':
                return self._json({'ok': False, 'errors': ['The dictionary has not been downloaded yet.']}, 409)
            return self._json(dictionary.lookup(q.get('q', ''), exact=q.get('exact') == '1'))
        if u.path == '/api/translation':
            if not self.folder:
                return self._json({'ok': False, 'noFolder': True}, 409)
            return self._translation([i for i in (q.get('ids') or '').split(',') if i])
        if u.path == '/api/config':
            if not self.folder:
                return self._json({'ok': False, 'noFolder': True}, 409)
            cfg = load_config(self.folder)
            files = [cfg.get('edition')] + list(cfg.get('witnesses', []))
            mtimes = {}
            for f in files:
                if f and (self.folder / f).exists():
                    mtimes[f] = file_stamp(self.folder / f)
            root = project.find_project_root(self.folder)
            return self._json({'config': cfg, 'publishTo': publish_target(cfg, self.folder), 'renameTo': project.working_name(cfg.get('edition')), 'folder': str(self.folder),
                               'section': self.folder.name, 'project': project.project_name(root),
                               'mtimes': mtimes, 'git': in_git_repo(self.folder), 'version': __version__})
        if u.path == '/api/cache':
            f = self._cache_file(q.get('block', ''))
            if f and f.exists():
                data = json.loads(f.read_text(encoding='utf-8'))
                if data.get('key') == q.get('key'):
                    return self._body(data['xml'].encode('utf-8'), 'application/xml; charset=utf-8')
            return self.send_error(HTTPStatus.NOT_FOUND)
        if u.path == '/api/recovery':
            return self._json({'recovery': self._recovery()})
        if u.path == '/api/tex':
            return self._json(pdfexport.tex_status())   # can the PDF be made on this computer?
        if u.path == '/api/github':
            return self._json(github_status(self.folder))   # can the section be published?
        if u.path == '/api/export-file':
            return self._export_file(q.get('name', ''))
        if u.path == '/api/history':
            if not self.folder:
                return self._json({'commits': []})
            cfg = load_config(self.folder)
            r = git(self.folder, 'log', '-n', '30', '--follow', '--date=format:%Y-%m-%d %H:%M',
                    '--format=%h\t%ad\t%s', '--', cfg['edition'])   # --follow: from before a rename too
            lines = [l.split('\t') for l in (r.stdout.splitlines() if r and r.returncode == 0 else [])]
            return self._json({'commits': lines})
        try:
            local = Path(self.translate_path(self.path))
        except PermissionError:
            return self.send_error(HTTPStatus.FORBIDDEN)
        if local.is_file() and APP_DIR / 'saktumiva' in local.parents:
            rel = local.relative_to(APP_DIR / 'saktumiva').as_posix()
            ctype = mimetypes.guess_type(local.name)[0] or 'application/octet-stream'
            return self._body(patches.serve(rel, local), ctype)
        try:
            return super().do_GET()
        except PermissionError:
            self.send_error(HTTPStatus.FORBIDDEN)

    def _cache_file(self, block):
        if not self.folder or not re.fullmatch(BLOCK_RE, block or ''):
            return None
        d = paths.cache_dir() / hashlib.sha1(str(self.folder).encode()).hexdigest()[:12]
        return d / f'{block}.json'

    # ---------------------------------------------------------- unsaved changes
    # The page sends its unsaved state every few seconds while there are changes; it is kept with the
    # editor's cache (not in the project: nothing for git or Dropbox to pick up) and offered again when
    # the section is next opened. One copy per section folder.
    def _recovery_file(self):
        if not self.folder:
            return None
        return paths.cache_dir() / hashlib.sha1(str(self.folder).encode()).hexdigest()[:12] / 'unsaved-changes.recovery'

    def _recovery(self):
        f = self._recovery_file()
        try:
            data = json.loads(f.read_text(encoding='utf-8')) if f and f.is_file() else None
        except (OSError, ValueError):
            return None
        return data if isinstance(data, dict) and data.get('folder') == str(self.folder) else None

    def _set_recovery(self, req):
        f = self._recovery_file()
        if not isinstance(req, dict):
            return self._json({'ok': False, 'errors': ['bad request']}, 400)
        if req.get('clear'):
            try:
                f.unlink()
            except OSError:
                pass
            return self._json({'ok': True})
        cfg = load_config(self.folder)
        if req.get('file') != cfg.get('edition') or not isinstance(req.get('doc'), str) or not isinstance(req.get('log'), list):
            return self._json({'ok': False, 'errors': ['not a recovery copy of this edition']}, 400)
        data = {'folder': str(self.folder), 'file': req['file'], 'base': str(req.get('base') or ''),
                'doc': req['doc'], 'content': req.get('content') if isinstance(req.get('content'), str) else None,
                'log': [str(l) for l in req['log']], 'saved': time.strftime('%Y-%m-%d %H:%M')}
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f.name + '.saving')
            tmp.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
            os.replace(tmp, f)
        except OSError as e:
            return self._json({'ok': False, 'errors': [str(e)]}, 500)
        return self._json({'ok': True, 'saved': data['saved']})

    def _save_copy(self, req):
        """The edition as the page has it, written beside the edition file under a new name: for changes
        that cannot be saved into the file itself because it has changed on disk. Not committed to git."""
        cfg = load_config(self.folder)
        edition, content = req.get('file'), req.get('content')
        if edition != cfg.get('edition') or not isinstance(content, str):
            return self._json({'ok': False, 'errors': ['only a copy of the edition can be saved']}, 400)
        errors = check_xml(content, edition)
        if errors:
            return self._json({'ok': False, 'errors': errors[:20]}, 422)
        src = self._safe(edition)
        stamp = time.strftime('%Y-%m-%d-%H%M%S')
        for n in range(100):
            path = src.with_name(f'{src.stem}.unsaved-{stamp}{f"-{n}" if n else ""}{src.suffix}')
            if not path.exists():
                break
        try:
            replace_together([(path, content)])
        except WriteFailed as e:
            return self._json({'ok': False, 'errors': [e.message]}, 500)
        return self._json({'ok': True, 'copy': os.path.relpath(path, self.folder)})

    def _rename_working(self, req):
        """Give a working file named in the old way (…_new.xml) its new name (…_working.xml), once: the file
        itself (with git mv, so that its history goes with it), the section's editor.config.json and the
        alignment files that name it, in one commit. The published file keeps its name and its place: if
        Publish wrote to a name made from the old one, editor.config.json now names that file. Nothing is
        changed unless all of it can be."""
        cfg = load_config(self.folder)
        old = cfg.get('edition')
        if req.get('file') != old:
            return self._json({'ok': False, 'errors': ['only the working file of this section can be renamed']}, 400)
        new = project.working_name(old)
        if not new:
            return self._json({'ok': False, 'errors': [f'{old} is not named in the old way (…_new)']}, 400)
        src, dst = self._safe(old), self._safe(new)
        refuse = lambda why: self._json({'ok': False, 'errors': [why + ' Nothing was renamed.']}, 409)
        if dst.exists():
            return refuse(f'There is already a file called {new}.')
        if new in cfg.get('witnesses', []) or new == publish_target(cfg, self.folder):
            return refuse(f'{new} is already the name of a witness or of the published file.')
        rec = self._recovery()
        if rec and rec.get('file') == old and rec.get('log'):
            return refuse(f'{old} has unsaved changes. Save or discard them first.')
        if not unchanged_since(src, req.get('baseMtime')):
            return refuse(f'{old} has changed on disk since you opened it. Reload the page first.')

        # what changes besides the file itself
        own = dict(project.read_section_config(self.folder) or {})
        own['edition'] = new
        old_target = publish_target(cfg, self.folder)
        if not cfg.get('publishTo') and (self.folder / old_target).exists():
            own['publishTo'] = old_target          # Publish goes on writing to the file it wrote before
        pairs = [(self.folder / CONFIG_NAME, json.dumps(own, indent=2, ensure_ascii=False) + '\n')]
        adir = self._safe(cfg.get('alignmentsDir', 'alignments'))
        attr = lambda name: 'source="' + name.replace('&', '&amp;').replace('"', '&quot;') + '"'
        if adir.is_dir():
            for a in sorted(adir.glob('*.xml')):
                try:
                    text = a.read_text(encoding='utf-8')
                except (OSError, UnicodeDecodeError):
                    continue
                if attr(old) in text:
                    pairs.append((a, text.replace(attr(old), attr(new))))

        tracked = False
        if in_git_repo(self.folder):
            r = git(self.folder, 'ls-files', '--error-unmatch', '--', old)
            tracked = bool(r and r.returncode == 0)

        def move(a, b):
            """Rename a to b (with git mv where git knows the file). Raises OSError."""
            if tracked:
                r = git(self.folder, 'mv', '--', a, b)
                if r is None or r.returncode != 0:
                    raise OSError(((r.stderr or r.stdout).strip() if r else '') or 'git did not answer')
            else:
                os.rename(self._safe(a), self._safe(b))
        try:
            move(old, new)
        except OSError as e:
            return self._json({'ok': False, 'errors': [f'{old} could not be renamed ({e}). Nothing was changed.']}, 500)
        try:
            replace_together(pairs)
        except WriteFailed as e:
            try:
                move(new, old)
            except OSError:
                return self._json({'ok': False, 'errors': [f'{e.message} The working file is now called {new}, '
                                                           f'but {CONFIG_NAME} still names {old}: rename it back by hand.']}, 500)
            return self._json({'ok': False, 'errors': [f'{e.message} {old} keeps its name.']}, 500)
        rel = lambda p: Path(os.path.relpath(p, self.folder)).as_posix()
        written = [new] + [rel(p) for p, _ in pairs]
        merged = load_config(self.folder)
        return self._json({'ok': True, 'edition': new, 'publishTo': publish_target(merged, self.folder),
                           'written': written,
                           **self._commit(written, f'Working file renamed: {old} is now {new}',
                                          gone=[old] if tracked else [])})

    # ---------------------------------------------------------- project chooser
    def _translation(self, ids):
        """The translation of these passages, read from its LaTeX files (translation.py); with no ids, only
        whether there is a translation. Nothing is written there."""
        named = load_config(self.folder, create=False).get('translation')
        root = project.find_project_root(self.folder)
        chosen = (self.folder / Path(named).expanduser()).resolve() if isinstance(named, str) and named else None
        folder = translation.find_folder(root, chosen)
        if not folder:
            return self._json({'ok': True, 'found': False})
        if not ids:
            return self._json({'ok': True, 'found': True, 'folder': str(folder)})
        try:
            return self._json({'ok': True, 'found': True, **translation.lookup(folder, ids, translation.starred(root))})
        except (OSError, RecursionError) as e:
            return self._json({'ok': False, 'errors': [f'The translation could not be read: {e}']}, 500)

    def _browse(self, path):
        p = Path(path).expanduser() if path else Path.home()
        try:
            p = p.resolve()
            dirs = [{'name': d.name, 'path': str(d), 'section': project.is_section(d, {})}
                    for d in project.subdirs(p)]
        except OSError as e:
            return self._json({'ok': False, 'errors': [str(e)]}, 404)
        roots = []
        if sys.platform == 'win32':
            roots = [f'{c}:\\' for c in 'CDEFGHIJKLMNOPQRSTUVWXYZ' if os.path.exists(f'{c}:\\')]
        return self._json({'ok': True, 'path': str(p), 'parent': str(p.parent) if p.parent != p else None,
                           'home': str(Path.home()), 'roots': roots, 'dirs': dirs,
                           'here': project.is_section(p, {})})

    def _setup_info(self, path):
        folder = Path(path or '').expanduser().resolve()
        if not folder.is_dir():
            return self._json({'ok': False, 'errors': [f'Folder not found: {folder}']}, 404)
        own = project.read_section_config(folder)
        return self._json({'ok': True, 'folder': str(folder), 'name': folder.name, 'exists': own is not None,
                           'config': own if own is not None else project.guess_config(folder),
                           'files': project.candidate_files(folder)})

    def _setup(self, req):
        folder = Path(req.get('folder') or '').expanduser().resolve()
        if not folder.is_dir():
            return self._json({'ok': False, 'errors': [f'Folder not found: {folder}']}, 404)
        cfg = req.get('config')
        if not isinstance(cfg, dict):
            return self._json({'ok': False, 'errors': ['config must be an object']}, 400)
        own = project.read_section_config(folder) or project.guess_config(folder)
        own.update({k: cfg[k] for k in ('edition', 'witnesses', 'publishTo') if k in cfg})
        if not own.get('publishTo'):
            own.pop('publishTo', None)
        probs = project.config_problems(folder, own)
        if own.get('edition') in own.get('witnesses', []):
            probs.append('the edition cannot also be a witness')
        if own.get('publishTo') and own['publishTo'] in [own.get('edition')] + own.get('witnesses', []):
            probs.append('the published file must not be the edition or a witness')
        if probs:
            return self._json({'ok': False, 'errors': probs}, 422)
        project.write_config(folder, own)
        return self._json({'ok': True, **self._commit([CONFIG_NAME], 'Saktumiva editor: section set up', folder)})

    def _open(self, req):
        folder = Path(req.get('folder') or '').expanduser().resolve()
        if not folder.is_dir():
            return self._json({'ok': False, 'errors': [f'Folder not found: {folder}']}, 404)
        if project.read_section_config(folder) is None:
            return self._json({'ok': False, 'needsSetup': True, 'errors': [f'{folder.name} is not set up yet']}, 409)
        probs = project.config_problems(folder, load_config(folder, create=False))
        if probs:
            return self._json({'ok': False, 'needsSetup': True, 'errors': probs}, 422)
        Handler.folder = folder
        project.remember(project.find_project_root(folder), folder)
        print(f'Editing {folder}')
        return self._json({'ok': True, 'folder': str(folder)})

    # ---------------------------------------------------------- writing
    def do_POST(self):
        if not self._host_ok():
            return self.send_error(HTTPStatus.FORBIDDEN, 'Unknown host')
        if self._foreign():
            return self.send_error(HTTPStatus.FORBIDDEN, 'Request from another website')
        if (self.headers.get('Content-Type') or '').split(';')[0].strip() != 'application/json':
            return self.send_error(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
        u = urlparse(self.path)
        try:
            req = self._read_json()
        except Exception as e:
            return self._json({'ok': False, 'errors': [f'bad request: {e}']}, 400)
        if u.path == '/api/open':
            with self.lock:
                return self._open(req)
        if u.path == '/api/setup':
            with self.lock:
                return self._setup(req)
        if u.path == '/api/prefs':
            if not isinstance(req, dict):
                return self._json({'ok': False, 'errors': ['bad request']}, 400)
            with self.lock:
                return self._json({'ok': True, 'prefs': project.set_prefs(req)})
        if u.path == '/api/dictionary/install':
            return self._json(dictionary.install())   # the download goes on in the background
        if u.path == '/api/recent/forget':
            project.forget(str(req.get('section') or req.get('root') or ''))
            return self._json({'ok': True})
        if self._stale():
            return self._refuse_stale()
        if not self.folder:
            return self._json({'ok': False, 'noFolder': True, 'errors': ['No section is open.']}, 409)
        if u.path == '/api/cache':
            try:
                f = self._cache_file(req.get('block'))
                if f:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(json.dumps({'key': req['key'], 'xml': req['xml']}, ensure_ascii=False), encoding='utf-8')
            except Exception as e:
                return self._json({'ok': False, 'error': str(e)}, 400)
            return self._json({'ok': True})
        if u.path == '/api/recovery':
            return self._set_recovery(req)   # not under the lock: it touches nothing in the project
        if u.path == '/api/export-pdf':
            return self._export_pdf(req)   # not under the lock: typesetting takes a while and writes nothing in the project
        handlers = {'/api/publish': self._publish, '/api/config': self._set_config, '/api/save': self._save,
                    '/api/restructure': self._restructure, '/api/save-copy': self._save_copy,
                    '/api/rename-working': self._rename_working,
                    '/api/alignments': lambda r: self._write_alignments(r.get('alignments') or {}, r.get('message'))}
        if u.path not in handlers:
            return self.send_error(HTTPStatus.NOT_FOUND)
        with self.lock:
            return handlers[u.path](req)

    def _publish(self, req):
        cfg = load_config(self.folder)
        target = publish_target(cfg, self.folder)
        if target == cfg.get('edition') or target in cfg.get('witnesses', []):
            return self._json({'ok': False, 'errors': ['publishTo must not be the edition or a witness file']}, 400)
        try:
            path = self._safe(target)
        except PermissionError:
            return self._json({'ok': False, 'errors': [f'publishTo must be inside the section folder: {target}']}, 400)
        content = req.get('content') or ''
        aligns = req.get('alignments') or {}
        errors = check_xml(content, target) + check_alignments(aligns)
        if errors:
            return self._json({'ok': False, 'errors': errors[:20]}, 422)
        written = []
        if aligns and cfg.get('writeAlignments', True) is not False:
            written += self._store_alignments(cfg, aligns)
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            replace_together([(path, content)])
        except WriteFailed as e:
            return self._json({'ok': False, 'errors': [e.message]}, 500)
        written.append(target)
        return self._json({'ok': True, 'target': target, 'written': len(written),
                           **self._commit(written, req.get('message') or f'Published {target} with apparatus')})

    # ---------------------------------------------------------- PDF export
    # The files are kept with the editor's cache, not in the project, and fetched by name.
    def _export_dir(self) -> Path:
        d = paths.cache_dir() / 'export'
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _export_pdf(self, req):
        """A chapter, prepared by the editor, as a PDF; or as LaTeX source where there is no XeLaTeX."""
        name = re.sub(r'[^A-Za-z0-9_.-]+', '_', str(req.get('name') or 'edition')).strip('._')[:80] or 'edition'
        try:
            tex, info = pdfexport.to_latex(req.get('xml') or '', req.get('options') or {})
        except ET.ParseError as e:
            return self._json({'ok': False, 'errors': [f'the chapter is not well-formed XML: {e}']}, 400)
        except ValueError as e:     # a page option out of bounds
            return self._json({'ok': False, 'errors': [str(e)]}, 400)
        out = {'ok': True, **info}
        reason = None
        if not req.get('source'):
            pdf, reason = pdfexport.typeset(name, tex)
            if pdf:
                (self._export_dir() / f'{name}.pdf').write_bytes(pdf)
                return self._json({**out, 'kind': 'pdf', 'file': f'{name}.pdf'})
            out.update(noTeX=pdfexport.find_xelatex() is None, reason=reason, fontMissing=pdfexport.font_missing(reason))
        (self._export_dir() / f'{name}-latex.zip').write_bytes(pdfexport.source_zip(name, tex, ' '.join(str((req.get('options') or {}).get('font') or '').split()),
                                                                                   pdfexport.roman_font(req.get('options'))))
        return self._json({**out, 'kind': 'zip', 'file': f'{name}-latex.zip'})

    def _export_file(self, name):
        if not re.fullmatch(r'[A-Za-z0-9_.-]+\.(pdf|zip)', name or ''):
            return self.send_error(HTTPStatus.NOT_FOUND)
        f = self._export_dir() / name
        if not f.is_file():
            return self.send_error(HTTPStatus.NOT_FOUND)
        data = f.read_bytes()
        self.send_response(200)
        self.send_header('Content-Type', 'application/pdf' if name.endswith('.pdf') else 'application/zip')
        self.send_header('Content-Disposition', f'{"inline" if name.endswith(".pdf") else "attachment"}; filename="{name}"')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _set_config(self, req):
        """Store the settings chosen in the editor (collation, apparatus) in editor.config.json."""
        cfg = project.read_section_config(self.folder) or {}
        for key in ('collation', 'apparatus', 'pdf'):
            if key in req:
                if not isinstance(req[key], dict):
                    return self._json({'ok': False, 'errors': [f'{key} must be an object']}, 400)
                cfg[key] = req[key]
        project.write_config(self.folder, cfg)
        return self._json({'ok': True, **self._commit([CONFIG_NAME], 'Editor settings changed')})

    def _store_alignments(self, cfg, aligns):
        adir = self._safe(cfg.get('alignmentsDir', 'alignments'))
        adir.mkdir(exist_ok=True)
        written = []
        for block, xml in aligns.items():
            (adir / f'{block}.xml').write_text(xml, encoding='utf-8', newline='')
            written.append(os.path.relpath(adir / f'{block}.xml', self.folder))
        return written

    def _write_alignments(self, aligns, message):
        cfg = load_config(self.folder)
        if cfg.get('writeAlignments', True) is False:
            return self._json({'ok': True, 'written': []})
        errors = check_alignments(aligns)
        if errors:
            return self._json({'ok': False, 'errors': errors}, 422)
        written = self._store_alignments(cfg, aligns)
        return self._json({'ok': True, 'written': written, **self._commit(written, message or 'Alignment files (generated)')})

    def _commit(self, written, msg, folder=None, gone=()):
        """Commit the files just written (and `gone`: paths already taken out of git, e.g. by git mv).
        Returns the fields for the answer to the page:
        {'commit': hash}; {'commit': None} where there is no git or nothing changed; or
        {'commit': None, 'commitError': why} where git refused, so the page can say that the
        save is not in git's history."""
        folder = folder or self.folder
        if not written or not in_git_repo(folder):
            return {'commit': None}
        ident = []
        who = git(folder, 'config', 'user.email')
        if not (who and who.stdout.strip()):
            ident = ['-c', 'user.name=Saktumiva editor', '-c', 'user.email=editor@localhost']
        r = git(folder, 'add', '--', *written)
        if r is None or r.returncode != 0:
            return self._commit_failed(r)
        staged = git(folder, 'diff', '--cached', '--quiet', '--', *written, *gone)
        if staged is not None and staged.returncode == 0:
            return {'commit': None}         # the files are as in the last commit: nothing to record
        r = git(folder, *ident, 'commit', '-m', msg.strip(), '--', *written, *gone)
        if r is None or r.returncode != 0:
            return self._commit_failed(r)
        h = git(folder, 'rev-parse', '--short', 'HEAD')
        return {'commit': h.stdout.strip() if h else None}

    @staticmethod
    def _commit_failed(r):
        if r is None:
            why = 'git did not answer'
        else:
            lines = [l.strip() for l in ((r.stderr or '') + '\n' + (r.stdout or '')).splitlines() if l.strip()]
            why = ' '.join(lines[:3])[:300] or f'git stopped with code {r.returncode}'
        sys.stderr.write(f'Saved, but not committed to git: {why}\n')
        return {'commit': None, 'commitError': why}

    def _restructure(self, req):
        """Passages merged or split: the edition and the witness files change together, in one commit.
        Nothing is written unless every file is as the page loaded it and every new text is sound."""
        cfg = load_config(self.folder)
        allowed = [cfg['edition']] + list(cfg.get('witnesses', []))
        files = req.get('files')
        if not isinstance(files, list) or not files:
            return self._json({'ok': False, 'errors': ['no files to save']}, 400)
        names = [f.get('file') if isinstance(f, dict) else None for f in files]
        if any(n not in allowed for n in names) or len(set(names)) != len(names):
            return self._json({'ok': False, 'errors': ['only the edition and witness files can be saved']}, 400)
        if any(not isinstance(f.get('content'), str) for f in files):
            return self._json({'ok': False, 'errors': ['no content to save']}, 400)
        paths = {n: self._safe(n) for n in names}
        changed = [f['file'] for f in files if not unchanged_since(paths[f['file']], f.get('baseMtime'))]
        if changed:
            return self._json({'ok': False, 'conflict': True, 'errors': [
                f'{", ".join(changed)} changed on disk since you opened the section (perhaps in another editor). '
                'Nothing was saved. Reload the page to pick up the new version.']}, 409)
        remove = [str(b) for b in (req.get('removeAlignments') or [])]
        errors = [e for f in files for e in check_xml(f['content'], f['file'])]
        errors += [f'bad passage id {b!r}' for b in remove if not re.fullmatch(BLOCK_RE, b)]
        if errors:
            return self._json({'ok': False, 'errors': errors[:20]}, 422)

        try:
            replace_together([(paths[f['file']], f['content']) for f in files])
        except WriteFailed as e:
            return self._json({'ok': False, 'errors': [e.message]}, 500)
        written = list(names)
        # the alignment files of passages that no longer exist, or whose text is now different
        removed = []
        if remove and cfg.get('writeAlignments', True):
            adir = self._safe(cfg.get('alignmentsDir', 'alignments'))
            for b in remove:
                p = adir / f'{b}.xml'
                if not p.is_file():
                    continue
                rel = Path(os.path.relpath(p, self.folder)).as_posix()   # forward slashes on Windows too
                tracked = git(self.folder, 'ls-files', '--error-unmatch', '--', rel)
                p.unlink()
                removed.append(rel)
                if tracked and tracked.returncode == 0:
                    written.append(rel)
        return self._json({'ok': True, 'mtimes': {n: file_stamp(paths[n]) for n in names},
                           'written': names, 'removed': removed,
                           **self._commit(written, req.get('message') or 'Passages merged or split via Saktumiva editor')})

    def _save(self, req):
        cfg = load_config(self.folder)
        edition = req.get('file')
        if edition not in [cfg['edition']] + list(cfg.get('witnesses', [])):
            return self._json({'ok': False, 'errors': ['only the edition and witness files can be saved']}, 400)
        path = self._safe(edition)
        if not unchanged_since(path, req.get('baseMtime')):
            return self._json({'ok': False, 'conflict': True, 'errors': [
                f'{edition} has changed on disk since you opened it (perhaps in another editor). '
                'Nothing was saved. Reload the page to pick up the new version.']}, 409)
        content = req.get('content')
        if not isinstance(content, str):
            return self._json({'ok': False, 'errors': ['no content to save']}, 400)
        aligns = req.get('alignments') or {}
        errors = check_xml(content, edition) + check_alignments(aligns)
        if errors:
            return self._json({'ok': False, 'errors': errors}, 422)

        written = []
        try:
            replace_together([(path, content)])
        except WriteFailed as e:
            return self._json({'ok': False, 'errors': [e.message]}, 500)
        written.append(edition)
        if cfg.get('writeAlignments', True) and aligns:
            written += self._store_alignments(cfg, aligns)

        return self._json({'ok': True, 'mtime': file_stamp(path),
                           'written': written, **self._commit(written, req.get('message') or 'Edit via Saktumiva editor'),
                           'warnings': note_warnings(content)})


def make_server(port: int, tries: int = 10):
    """Bind to 127.0.0.1 on `port`, or the next free port."""
    last = None
    for p in range(port, port + tries):
        try:
            srv = ThreadingHTTPServer(('127.0.0.1', p), Handler)
            Handler.port = srv.server_address[1]     # port 0: any free port (used by the tests)
            return srv, Handler.port
        except OSError as e:
            last = e
    raise OSError(f'No free port between {port} and {port + tries - 1}: {last}')
