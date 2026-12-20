import json
import os
import subprocess
from pathlib import Path
from urllib.parse import quote

from saktumiva_editor.server import Handler


def setup_and_open(server, folder, **cfg):
    st, info = server.get('/api/setup?path=' + quote(str(folder)))
    assert st == 200
    config = {**info['config'], **cfg}
    st, r = server.post('/api/setup', {'folder': str(folder), 'config': config})
    assert st == 200, r
    st, r = server.post('/api/open', {'folder': str(folder)})
    assert st == 200, r


def test_chooser_until_a_section_is_open(server):
    st, page = server.get('/')
    assert st == 200 and b'chooser.mjs' in page
    st, r = server.get('/api/config')
    assert st == 409 and r['noFolder']


def test_setup_open_and_save(server, rasendra):
    folder = rasendra / 'chapter1'
    st, r = server.post('/api/open', {'folder': str(folder)})
    assert st == 409 and r['needsSetup']
    setup_and_open(server, folder)
    assert (folder / 'editor.config.json').exists()
    log = subprocess.run(['git', 'log', '--format=%s'], cwd=rasendra, capture_output=True, text=True).stdout
    assert 'section set up' in log

    st, info = server.get('/api/config')
    assert st == 200 and info['section'] == 'chapter1' and info['git']
    ed = info['config']['edition']
    st, raw = server.get('/project/' + ed)
    text = raw.decode()
    hdr = {'X-Saktumiva-Folder': quote(info['folder'])}
    new = text.replace('natvā', 'natvāX', 1)
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': new, 'message': 'test edit'}, headers=hdr)
    assert st == 200 and r['commit'], r
    assert (folder / ed).read_bytes() == new.encode('utf-8')   # written exactly as sent, line endings too
    # the file is now newer than what the page loaded: refused
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': text}, headers=hdr)
    assert st == 409 and r['conflict']


def test_save_refuses_bad_xml_and_duplicate_ids(server, rasendra):
    folder = rasendra / 'chapter1'
    setup_and_open(server, folder)
    st, info = server.get('/api/config')
    ed = info['config']['edition']
    base = info['mtimes'][ed]
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': base, 'content': '<TEI><unclosed></TEI>'})
    assert st == 422
    dup = '<TEI xmlns="http://www.tei-c.org/ns/1.0"><p xml:id="a"/><p xml:id="a"/></TEI>'
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': base, 'content': dup})
    assert st == 422 and 'duplicate' in r['errors'][0]
    st, r = server.post('/api/save', {'file': '../../etc/passwd', 'baseMtime': base, 'content': dup})
    assert st == 400


def test_window_on_another_section_cannot_save(server, rasendra, sushruta):
    setup_and_open(server, rasendra / 'chapter1')
    st, info = server.get('/api/config')
    st, r = server.post('/api/open', {'folder': str(sushruta / '03-su.sa')})
    assert st == 200
    ed = info['config']['edition']
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': '<TEI/>'},
                        headers={'X-Saktumiva-Folder': quote(info['folder'])})
    assert st == 409 and r['stale']
    st, r = server.get('/project/' + ed, headers={'X-Saktumiva-Folder': quote(info['folder'])})
    assert st == 409


def test_setup_needs_an_edition(server, rasendra):
    folder = rasendra / 'chapter2'
    st, r = server.post('/api/setup', {'folder': str(folder), 'config': {'edition': None, 'witnesses': ['l_london_ch2.txt']}})
    assert st == 422 and 'no edition file is chosen' in r['errors']
    assert not (folder / 'editor.config.json').exists()
    st, r = server.post('/api/setup', {'folder': str(folder), 'config': {'edition': 'l_london_ch2.txt', 'witnesses': ['g_gondal_34_ch2.txt']}})
    assert st == 200


def test_settings_keep_project_defaults_out_of_the_section_file(server, rasendra):
    (rasendra / 'saktumiva-project.json').write_text(json.dumps({'defaults': {'extraIgnoreTags': ['trailer']}}), encoding='utf-8')
    folder = rasendra / 'chapter1'
    setup_and_open(server, folder)
    st, r = server.post('/api/config', {'apparatus': {'normlem': False}})
    assert st == 200
    own = json.loads((folder / 'editor.config.json').read_text(encoding='utf-8'))
    assert own['apparatus'] == {'normlem': False}
    assert 'trailer' not in own.get('extraIgnoreTags', [])


def test_project_and_browse_api(server, rasendra):
    st, r = server.get('/api/project?path=' + quote(str(rasendra)))
    assert st == 200 and [s['rel'] for s in r['sections']] == ['chapter1', 'chapter2']
    st, r = server.get('/api/browse?path=' + quote(str(rasendra)))
    assert st == 200 and {d['name'] for d in r['dirs']} == {'chapter1', 'chapter2'}
    assert all(d['section'] for d in r['dirs'])


def test_serves_patched_saktumiva_and_nothing_else_of_it(server):
    st, body = server.get('/saktumiva/lib/apparatus.mjs')
    assert st == 200 and b'opts.equivalent(id, newstr, lemma, trimmed, lemmatrimmed)' in body
    st, _ = server.get('/saktumiva/editmode/openseadragon/openseadragon.min.mjs')
    assert st == 200
    st, _ = server.get('/saktumiva/readme.md')
    assert st == 403


def test_serves_the_stemma_view(server):
    st, page = server.get('/stemma.mjs')
    assert st == 200 and b'export function findStemmata' in page


def test_refuses_other_host_names(server):
    st, _ = server.get('/api/state', headers={'Host': 'attacker.example'})
    assert st == 403
    st, r = server.get('/api/state', headers={'Host': f'localhost:{Handler.port}'})
    assert st == 200 and r['version']


def test_cache_goes_to_the_editor_home(server, rasendra, editor_home):
    setup_and_open(server, rasendra / 'chapter1')
    st, r = server.post('/api/cache', {'block': 'ch1.1', 'key': 'k', 'xml': '<x/>'})
    assert st == 200
    st, body = server.get('/api/cache?block=ch1.1&key=k')
    assert st == 200 and body == b'<x/>'
    assert list((editor_home / 'cache').rglob('ch1.1.json'))
    assert not any(p.name == 'ch1.1.json' for p in rasendra.rglob('*'))


def test_running_copies_are_found(server):
    from saktumiva_editor import instances
    found = instances.find_running(server.port, tries=1)
    assert found and found[0]['port'] == server.port and found[0]['folder'] is None


def test_cli_reuses_a_running_copy(server, monkeypatch, capsys):
    from saktumiva_editor import cli
    opened = []
    monkeypatch.setattr(cli.webbrowser, 'open', opened.append)
    cli.main(['--port', str(server.port)])          # returns at once instead of starting a second server
    assert opened == [f'http://127.0.0.1:{server.port}/'] and 'already running' in capsys.readouterr().out


def test_no_free_port_message():
    from saktumiva_editor.cli import no_port_message
    assert 'other programs' in no_port_message(8800, [])
    msg = no_port_message(8800, [{'port': 8801, 'folder': '/x/03-su.sa', 'version': '0.3.0'}])
    assert '8801' in msg and '03-su.sa' in msg and 'pkill' in msg


def test_cli_does_not_reuse_an_older_copy(server, monkeypatch, capsys):
    from saktumiva_editor import cli, instances
    monkeypatch.setattr(instances, 'find_running', lambda start, tries=10: [{'port': server.port, 'version': '0.1.0', 'folder': None}])
    started = []
    class FakeSrv:
        def serve_forever(self): started.append(True)
        def server_close(self): pass
    monkeypatch.setattr(cli, 'make_server', lambda port: (FakeSrv(), server.port + 1))
    monkeypatch.setattr(cli.webbrowser, 'open', lambda url: None)
    monkeypatch.setattr(cli.threading, 'Timer', lambda *a, **k: type('T', (), {'start': lambda self: None})())
    cli.main(['--port', str(server.port), '--no-browser'])
    out = capsys.readouterr().out
    assert started and 'older copy' in out and '0.1.0' in out


def test_restructure_writes_several_files_in_one_commit_or_none(server, sushruta):
    folder = sushruta / '03-su.sa'
    st, r = server.post('/api/open', {'folder': str(folder)})
    assert st == 200, r
    st, info = server.get('/api/config')
    ed, wit = info['config']['edition'], info['config']['witnesses'][0]
    hdr = {'X-Saktumiva-Folder': quote(info['folder'])}
    texts = {f: (folder / f).read_text(encoding='utf-8') for f in (ed, wit)}
    new = {f: t.replace('</TEI>', '<!-- changed --></TEI>') for f, t in texts.items()}
    body = lambda content, mt=info['mtimes']: {  # noqa: E731
        'files': [{'file': f, 'baseMtime': mt[f], 'content': content[f]} for f in (ed, wit)],
        'removeAlignments': ['SS.3.1.1', 'SS.3.1.2', 'no.such.passage'], 'message': 'SS.3.1.1 + SS.3.1.2 merged'}

    # one unsound file: nothing at all is written
    bad = {ed: new[ed], wit: '<TEI><unclosed></TEI>'}
    st, r = server.post('/api/restructure', body(bad), headers=hdr)
    assert st == 422
    assert (folder / ed).read_text(encoding='utf-8') == texts[ed] and (folder / 'alignments' / 'SS.3.1.1.xml').exists()
    # one file changed on disk meanwhile: nothing is written
    st, r = server.post('/api/restructure', body(new, {**info['mtimes'], wit: '1'}), headers=hdr)
    assert st == 409 and r['conflict'] and wit in r['errors'][0]
    assert (folder / ed).read_text(encoding='utf-8') == texts[ed]
    # only the edition and the witnesses
    st, r = server.post('/api/restructure', {'files': [{'file': 'editor.config.json', 'baseMtime': '1', 'content': '<TEI/>'}]}, headers=hdr)
    assert st == 400

    st, r = server.post('/api/restructure', body(new), headers=hdr)
    assert st == 200 and r['commit'], r
    assert set(r['mtimes']) == {ed, wit}
    assert sorted(r['removed']) == ['alignments/SS.3.1.1.xml', 'alignments/SS.3.1.2.xml']
    for f in (ed, wit):
        assert (folder / f).read_bytes() == new[f].encode('utf-8')
    assert not (folder / 'alignments' / 'SS.3.1.1.xml').exists() and (folder / 'alignments' / 'SS.3.4.96.xml').exists()
    show = subprocess.run(['git', 'show', '--name-status', '--format=%s', 'HEAD'], cwd=sushruta, capture_output=True, text=True).stdout
    assert show.startswith('SS.3.1.1 + SS.3.1.2 merged')
    assert f'M\t03-su.sa/{ed}' in show and f'M\t03-su.sa/{wit}' in show and 'D\t03-su.sa/alignments/SS.3.1.1.xml' in show
    assert subprocess.run(['git', 'status', '--porcelain'], cwd=sushruta, capture_output=True, text=True).stdout.strip() == ''


def _open_edition(server, rasendra):
    folder = rasendra / 'chapter1'
    setup_and_open(server, folder)
    st, info = server.get('/api/config')
    ed = info['config']['edition']
    hdr = {'X-Saktumiva-Folder': quote(info['folder'])}
    return folder, info, ed, (folder / ed).read_bytes().decode('utf-8'), hdr


def test_save_says_when_git_refuses_the_commit(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    lock = rasendra / '.git' / 'index.lock'      # as left behind by a git that crashed, or by a sync
    lock.write_text('')
    try:
        st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed],
                                          'content': text.replace('natvā', 'natvāX', 1)}, headers=hdr)
    finally:
        lock.unlink()
    assert st == 200 and r['ok']                      # the file is saved …
    assert (folder / ed).read_text(encoding='utf-8') != text
    assert r['commit'] is None and r['commitError']   # … and the page is told that git has no record of it
    assert 'index.lock' in r['commitError']


def test_nothing_to_commit_is_not_an_error(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': text}, headers=hdr)
    assert st == 200 and r['commit'] is None and 'commitError' not in r


def test_save_refuses_a_change_on_disk_that_kept_the_time_stamp(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    p = folder / ed
    before = os.stat(p)
    p.write_text(text.replace('natvā', 'OTHER-EDITOR', 1), encoding='utf-8')   # e.g. a restored Dropbox version
    os.utime(p, ns=(before.st_atime_ns, before.st_mtime_ns))
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed],
                                      'content': text.replace('natvā', 'natvāZ', 1)}, headers=hdr)
    assert st == 409 and r['conflict']
    assert 'OTHER-EDITOR' in p.read_text(encoding='utf-8')


def test_a_file_only_touched_can_still_be_saved(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    p = folder / ed
    os.utime(p, ns=(os.stat(p).st_atime_ns, os.stat(p).st_mtime_ns + 5_000_000_000))   # same content, newer time
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed],
                                      'content': text.replace('natvā', 'natvāZ', 1)}, headers=hdr)
    assert st == 200 and r['ok'], r


def test_restructure_puts_everything_back_when_a_file_cannot_be_replaced(server, sushruta, monkeypatch):
    from saktumiva_editor import server as srv
    folder = sushruta / '03-su.sa'
    st, r = server.post('/api/open', {'folder': str(folder)})
    assert st == 200, r
    st, info = server.get('/api/config')
    ed, wit = info['config']['edition'], info['config']['witnesses'][0]
    hdr = {'X-Saktumiva-Folder': quote(info['folder'])}
    texts = {f: (folder / f).read_bytes() for f in (ed, wit)}
    real, calls = os.replace, []

    def failing_replace(a, b):        # the second file cannot be swapped in (disk full, file locked …)
        calls.append(Path(b).name)
        if Path(b).name == wit:
            raise PermissionError(13, 'Permission denied', str(b))
        return real(a, b)
    monkeypatch.setattr(srv.os, 'replace', failing_replace)
    files = [{'file': f, 'baseMtime': info['mtimes'][f],
              'content': texts[f].decode('utf-8').replace('</TEI>', '<!-- changed --></TEI>')} for f in (ed, wit)]
    st, r = server.post('/api/restructure', {'files': files, 'message': 'merge'}, headers=hdr)
    monkeypatch.setattr(srv.os, 'replace', real)
    assert st == 500 and not r['ok'] and 'Nothing was changed' in r['errors'][0], r
    assert ed in calls                                     # the edition had been swapped in …
    for f in (ed, wit):                                    # … and was put back
        assert (folder / f).read_bytes() == texts[f]
    assert not list(folder.glob('*.saving')) and not list(folder.glob('*.restoring'))
    assert subprocess.run(['git', 'status', '--porcelain'], cwd=sushruta, capture_output=True, text=True).stdout.strip() == ''


def test_a_save_keeps_the_file_permissions(server, rasendra):
    if os.name == 'nt':
        return
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    os.chmod(folder / ed, 0o755)
    st, info = server.get('/api/config')
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed],
                                      'content': text.replace('natvā', 'natvāX', 1)}, headers=hdr)
    assert st == 200 and r['ok']
    assert os.stat(folder / ed).st_mode & 0o777 == 0o755


def test_requests_from_another_website_are_refused(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    for site in ('cross-site', 'same-site'):       # a page of another website; another program's page on this computer
        other = {'Sec-Fetch-Site': site}
        assert server.get('/api/config', headers=other)[0] == 403
        assert server.get('/project/' + quote(ed), headers=other)[0] == 403      # the project's files cannot be read
        st, _ = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': text}, headers=other)
        assert st == 403
    assert (folder / ed).read_text(encoding='utf-8') == text
    # the editor's own pages, the address bar, and programs that are not browsers are served as before
    for own in ({'Sec-Fetch-Site': 'same-origin'}, {'Sec-Fetch-Site': 'none'}, {}):
        assert server.get('/api/config', headers=own)[0] == 200
        assert server.get('/project/' + quote(ed), headers=own)[0] == 200
    # a link to the editor on another website still opens the page itself
    assert server.get('/', headers={'Sec-Fetch-Site': 'cross-site', 'Sec-Fetch-Mode': 'navigate'})[0] == 200


def test_unsaved_changes_are_kept_outside_the_project(server, rasendra, editor_home):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    assert server.get('/api/recovery')[1] == {'recovery': None}
    before = sorted(p.name for p in folder.iterdir())
    rec = {'file': ed, 'base': info['mtimes'][ed], 'doc': '<TEI ed-k="0"/>', 'content': text.replace('natvā', 'natvāR', 1),
           'log': ['ch1.1: read “natvāR”']}
    st, r = server.post('/api/recovery', rec, headers=hdr)
    assert st == 200 and r['ok'] and r['saved']
    st, r = server.get('/api/recovery')
    assert {k: r['recovery'][k] for k in rec} == rec
    # in the editor's own folder: nothing new in the section, nothing for git to see
    assert sorted(p.name for p in folder.iterdir()) == before
    assert list((editor_home / 'cache').rglob('unsaved-changes.recovery'))
    assert subprocess.run(['git', 'status', '--porcelain'], cwd=rasendra, capture_output=True, text=True).stdout == ''
    # another section has none of it
    other = rasendra / 'chapter2'
    setup_and_open(server, other, edition='l_london_ch2.txt', witnesses=['g_gondal_34_ch2.txt'])
    assert server.get('/api/recovery')[1] == {'recovery': None}
    server.post('/api/open', {'folder': str(folder)})
    assert server.get('/api/recovery')[1]['recovery']['log'] == rec['log']
    # only the edition has a recovery copy; and it goes when the page says so
    st, r = server.post('/api/recovery', {**rec, 'file': 'other.xml'}, headers=hdr)
    assert st == 400
    st, r = server.post('/api/recovery', {'clear': True}, headers=hdr)
    assert st == 200 and server.get('/api/recovery')[1] == {'recovery': None}
    assert server.post('/api/recovery', {'clear': True}, headers=hdr)[0] == 200      # nothing to clear: no error


def test_a_version_that_cannot_be_saved_can_be_kept_as_a_copy(server, rasendra):
    folder, info, ed, text, hdr = _open_edition(server, rasendra)
    (folder / ed).write_text(text.replace('natvā', 'OTHER-EDITOR', 1), encoding='utf-8')
    mine = text.replace('natvā', 'natvāMINE', 1)
    st, r = server.post('/api/save', {'file': ed, 'baseMtime': info['mtimes'][ed], 'content': mine}, headers=hdr)
    assert st == 409 and r['conflict']
    st, r = server.post('/api/save-copy', {'file': ed, 'content': mine}, headers=hdr)
    assert st == 200 and r['ok'], r
    copy = folder / r['copy']
    assert copy.parent == folder and copy.name.startswith(Path(ed).stem + '.unsaved-') and copy.suffix == Path(ed).suffix
    assert copy.read_text(encoding='utf-8') == mine
    assert 'OTHER-EDITOR' in (folder / ed).read_text(encoding='utf-8')     # the file itself is untouched
    # a second copy in the same second gets its own name; bad XML and other files are refused
    st, r2 = server.post('/api/save-copy', {'file': ed, 'content': mine}, headers=hdr)
    assert st == 200 and r2['copy'] != r['copy']
    assert server.post('/api/save-copy', {'file': ed, 'content': '<TEI><open></TEI>'}, headers=hdr)[0] == 422
    assert server.post('/api/save-copy', {'file': '../x.xml', 'content': mine}, headers=hdr)[0] == 400


# ------------------------------------------------------------------ Publish needs a GitHub repository

def test_github_remotes_are_recognized_in_every_form():
    from saktumiva_editor.server import github_repo
    for url in ['https://github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2.git',
                'https://github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2',
                'https://github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2/',
                'git@github.com:sushrutaproject1/Sushrutasamhita_Saktumiva2.git',
                'ssh://git@github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2.git',
                'https://someone:ghp_secret@github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2.git',
                'HTTPS://GitHub.com/sushrutaproject1/Sushrutasamhita_Saktumiva2']:
        assert github_repo(url).lower() == 'sushrutaproject1/sushrutasamhita_saktumiva2', url
    for url in ['https://gitlab.com/a/b.git', 'git@gitlab.com:a/b.git', '/home/me/repos/b.git', '../b',
                'https://github.com.example.org/a/b', 'https://notgithub.com/a/b', 'https://github.com/a', '']:
        assert github_repo(url) is None, url


def test_publish_asks_whether_the_files_are_in_a_github_repository(server, tmp_path, sushruta):
    from saktumiva_editor.server import github_status
    st, r = server.get('/api/github')
    assert st == 200 and r['github'] is False             # nothing open yet
    section = sushruta / '03-su.sa'
    server.post('/api/open', {'folder': str(section)})
    st, r = server.get('/api/github')
    assert st == 200 and r['github'] is False and 'no remote' in r['reason']
    remote = lambda *a: subprocess.run(['git', 'remote', *a], cwd=sushruta, check=True)
    remote('add', 'backup', '/somewhere/else.git')
    st, r = server.get('/api/github')
    assert r['github'] is False and 'no remote on GitHub' in r['reason']
    remote('add', 'origin', 'https://user:ghp_token@github.com/sushrutaproject1/Sushrutasamhita_Saktumiva2.git')
    st, r = server.get('/api/github')                     # found when the dialog asks again
    assert r == {'github': True, 'repo': 'sushrutaproject1/Sushrutasamhita_Saktumiva2', 'remote': 'origin'}
    assert 'ghp_token' not in json.dumps(r)
    # a folder that is not in a git repository at all
    loose = tmp_path / 'loose'
    loose.mkdir()
    assert 'not in a git repository' in github_status(loose)['reason']
    # asked from another website, it is refused like the rest of the API
    st, _ = server.get('/api/github', headers={'Sec-Fetch-Site': 'cross-site'})
    assert st == 403


def test_without_git_publish_says_so(tmp_path, monkeypatch):
    from saktumiva_editor import server as srv
    monkeypatch.setattr(srv, 'git', lambda folder, *args, **kw: None)
    assert srv.github_status(tmp_path) == {'github': False, 'reason': 'git was not found on this computer.'}
