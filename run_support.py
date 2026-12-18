"""
run_support.py - what every project of the package does around its own work (standard library only):

  prepare_output_dir()  a rerun never mixes with an earlier run: the folder is cleaned of what THIS tool wrote before, and only that
  RunLog                everything printed on the screen is also written to run_log.txt inside the output folder, with times
  write_manifest()      run_manifest.json: tool, version, command line, input file (size, date, SHA-256), Python, start/end, status

Rules of prepare_output_dir
  * folder missing or empty                      -> created / used
  * folder holds the marker of this tool          -> the items listed in `owned` are removed, everything else is left alone
  * folder not empty and without the marker       -> stops with a message, unless overwrite=True; then only the items listed in
                                                     `owned` are removed (never anything else), and the marker is written
"""
import fnmatch, hashlib, json, os, shutil, sys, time, traceback
from datetime import datetime
from pathlib import Path

MARKER = '.output_of_{tool}.json'


def now():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def prepare_output_dir(out, tool, version, owned, overwrite=False):
    """owned: names of files and folders this tool creates directly inside the output folder (exact names or patterns such as 'family_matrix_*.csv')."""
    out = Path(out)
    marker = out / MARKER.format(tool=tool)
    if out.exists() and not out.is_dir():
        sys.exit(f'[ERROR] {out} exists and is not a folder.')
    present = []
    if out.exists():
        entries = list(out.iterdir())
        for e in entries:
            if e.name == marker.name:
                continue
            for pat in owned:
                if fnmatch.fnmatchcase(e.name, pat):
                    present.append(e)
                    break
        others = [e for e in entries if e.name != marker.name and e not in present]
        if entries and not marker.exists() and not overwrite:
            sys.exit(f'[ERROR] {out} is not empty and was not written by {tool}.\n'
                     f'        Choose another output folder, or add --overwrite to remove only what {tool} itself writes\n'
                     f'        ({", ".join(owned)}) and keep every other file.')
        for e in present:
            shutil.rmtree(e) if e.is_dir() else e.unlink()
        if present:
            print(f'  Removed {len(present)} item(s) of the previous run from {out}')
        if others:
            print(f'  Kept {len(others)} other item(s) in {out} that {tool} does not write')
    out.mkdir(parents=True, exist_ok=True)
    marker.write_text(json.dumps({'tool': tool, 'version': version, 'started': now()}, indent=1), encoding='utf-8')
    return out


class _Tee:
    def __init__(self, stream, fh):
        self.stream, self.fh, self.bol = stream, fh, True

    def write(self, s):
        try:
            self.stream.write(s)
        except UnicodeEncodeError:
            self.stream.write(s.encode('ascii', 'replace').decode('ascii'))
        for part in s.splitlines(True):
            if self.bol and part.strip():
                self.fh.write(datetime.now().strftime('%H:%M:%S  '))
            self.fh.write(part)
            self.bol = part.endswith('\n')
        self.fh.flush()
        return len(s)

    def flush(self):
        self.stream.flush()
        self.fh.flush()

    def isatty(self):
        return False

    def __getattr__(self, k):
        return getattr(self.stream, k)


class RunLog:
    """with RunLog(out_dir, tool): ... -- screen output and errors go to out_dir/run_log.txt as well."""
    def __init__(self, out_dir, tool, version, argv=None):
        self.path = Path(out_dir) / 'run_log.txt'
        self.tool, self.version = tool, version
        self.argv = argv if argv is not None else sys.argv
        self.t0 = time.time()
        self.status = 'running'

    def __enter__(self):
        self.fh = open(self.path, 'w', encoding='utf-8', buffering=1)
        self.fh.write(f'{self.tool} {self.version}\nstarted : {now()}\npython  : {sys.version.split()[0]}\ncommand : {" ".join(self.argv)}\n{"-" * 70}\n')
        self.old = (sys.stdout, sys.stderr)
        sys.stdout, sys.stderr = _Tee(self.old[0], self.fh), _Tee(self.old[1], self.fh)
        return self

    def __exit__(self, et, ev, tb):
        if et is SystemExit:
            self.status = 'exit code ' + str(ev.code if ev.code is not None else 0)
        elif et is not None:
            self.status = 'ERROR ' + et.__name__
            traceback.print_exception(et, ev, tb)
        else:
            self.status = 'finished'
        sys.stdout, sys.stderr = self.old
        self.fh.write(f'{"-" * 70}\nended   : {now()}\nseconds : {time.time() - self.t0:.1f}\nstatus  : {self.status}\n')
        self.fh.close()
        return False


def file_sha256(path, block=1 << 22):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(block), b''):
            h.update(b)
    return h.hexdigest()


def write_manifest(out_dir, tool, version, args, inputs, extra=None, status='finished', started=None, hash_inputs=True):
    """inputs: {label: path}. Written at the end of a run (and rewritten with status 'failed' by the caller if needed)."""
    ins = {}
    for label, p in inputs.items():
        if p is None:
            continue
        p = Path(p)
        if p.is_file():
            st = p.stat()
            ins[label] = {'path': str(p), 'bytes': st.st_size, 'modified': datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(timespec='seconds'),
                          'sha256': file_sha256(p) if hash_inputs else None}
        else:
            ins[label] = {'path': str(p), 'folder': p.is_dir()}
    doc = {'tool': tool, 'version': version, 'status': status, 'started': started, 'ended': now(), 'python': sys.version.split()[0],
           'command': ' '.join(sys.argv), 'arguments': {k: (str(v) if isinstance(v, Path) else v) for k, v in vars(args).items()},
           'inputs': ins, **(extra or {})}
    (Path(out_dir) / 'run_manifest.json').write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
