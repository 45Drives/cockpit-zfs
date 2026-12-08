# Python script for sending snapshots
import subprocess
import argparse
import re
import json
import shlex
import sys
import threading

DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')
SNAPSHOT_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*@(?!\.{1,2}$)[A-Za-z0-9_.:-]+$')
HOST_RE = re.compile(r'^(?:[A-Za-z0-9][A-Za-z0-9.:-]*|\[[0-9A-Fa-f:.]+\]|[0-9A-Fa-f:.]+)$')
USER_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]*\$?$')
MBUFFER_UNITS = {'b', 'k', 'M', 'G'}
ASCII_DIGITS_RE = re.compile(r'[0-9]+')


def _has_dot_segment(dataset_name):
    return any(part in ('.', '..') for part in dataset_name.split('/'))


def normalize_ssh_host(host):
    return host[1:-1] if host.startswith('[') and host.endswith(']') else host


def validate_send_args(sendName, recvName, sendName2, recvHost, recvPort, recvHostUser, mBufferSize, mBufferUnit):
    if not SNAPSHOT_RE.fullmatch(sendName) or _has_dot_segment(sendName.split('@', 1)[0]):
        raise ValueError(f"Invalid source snapshot name: {sendName!r}")
    if not DATASET_RE.fullmatch(recvName) or _has_dot_segment(recvName):
        raise ValueError(f"Invalid receiving dataset name: {recvName!r}")
    if sendName2 != "":
        if not SNAPSHOT_RE.fullmatch(sendName2) or _has_dot_segment(sendName2.split('@', 1)[0]):
            raise ValueError(f"Invalid incremental snapshot name: {sendName2!r}")
    if recvHost != "":
        if not HOST_RE.fullmatch(recvHost):
            raise ValueError(f"Invalid SSH host: {recvHost!r}")
        if not USER_RE.fullmatch(recvHostUser):
            raise ValueError(f"Invalid SSH user: {recvHostUser!r}")
        if not ASCII_DIGITS_RE.fullmatch(str(recvPort)) or not (1 <= int(recvPort) <= 65535):
            raise ValueError(f"Invalid SSH port: {recvPort!r}")
        if not ASCII_DIGITS_RE.fullmatch(str(mBufferSize)) or int(mBufferSize) <= 0:
            raise ValueError(f"Invalid mbuffer size: {mBufferSize!r}")
        if mBufferUnit not in MBUFFER_UNITS:
            raise ValueError(f"Invalid mbuffer unit: {mBufferUnit!r}")


_emit_lock = threading.Lock()


def emit_progress(data):
    with _emit_lock:
        print("PROGRESS:" + json.dumps(data), flush=True)


def _decode(line):
    return line.decode('utf-8', errors='replace') if isinstance(line, bytes) else line


def _drain(stream, sink, on_line=None):
    """Read a pipe to EOF on a daemon thread so it can never fill up and block the pipeline."""
    def run():
        try:
            for raw_line in iter(stream.readline, b'' if 'b' in getattr(stream, 'mode', 'b') else ''):
                line = _decode(raw_line)
                sink.append(line)
                if on_line:
                    on_line(line)
        except (ValueError, OSError):
            pass
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


PATTERN_TOTAL = re.compile(r'estimated size is (\d+(?:\.\d+)?[KMGTP]?)')
PATTERN_PROGRESS = re.compile(r'(\d+:\d+:\d+)\s+(\d+(?:\.\d+)?[KMGTP]?)\s+([\w/.:@-]+)')
PATTERN_FINAL = re.compile(
    r'received\s+([\d.]+[KMGTP]?B?)\s+stream\s+in\s+(\d+(?:\.\d+)?)\s+seconds\s+\(([\d.]+[KMGTP]?B?)/sec\)'
)


def stream_send_progress(process_send, state):
    """Parse `zfs send -v` stderr on the calling thread; keep non-progress lines for error reporting."""
    for raw_line in iter(process_send.stderr.readline, b''):
        line = _decode(raw_line)
        match_total = PATTERN_TOTAL.search(line)
        if match_total:
            state['total_size'] = match_total.group(1)
        match_progress = PATTERN_PROGRESS.search(line)
        if match_progress:
            state['snapshot'] = match_progress.group(3)
            emit_progress({
                "snapshot": state['snapshot'],
                "status": "ongoing",
                "sent": match_progress.group(2),
                "totalSize": state['total_size'],
            })
        elif not match_total and line.strip() and not line.startswith(('full send', 'incremental send', 'send from', 'TIME')):
            state['send_errors'].append(line.rstrip())


def _recv_line_handler(state):
    def on_line(line):
        match_final = PATTERN_FINAL.search(line)
        if match_final:
            emit_progress({
                "snapshot": state['snapshot'],
                "status": "finished",
                "sent": match_final.group(1),
                "totalSize": state['total_size'],
            })
    return on_line


def _join(lines):
    return ''.join(lines).strip()


def send_dataset(sendName, recvName, sendName2="", forceOverwrite=False, compressed=False, raw=False, recvHost="", recvPort="22", recvHostUser="", mBufferSize="1", mBufferUnit="G"):
    validate_send_args(sendName, recvName, sendName2, recvHost, recvPort, recvHostUser, mBufferSize, mBufferUnit)

    send_cmd = ['zfs', 'send', '-v']
    if compressed:
        send_cmd.append('-Lce')
    if raw:
        send_cmd.append('-w')
    if sendName2 != "":
        send_cmd.extend(['-i', sendName2])
    send_cmd.extend(['--', sendName])

    state = {'snapshot': sendName, 'total_size': None, 'send_errors': []}

    process_send = subprocess.Popen(send_cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    process_m_buff = None
    mbuff_err = []
    if recvHost == "":
        recv_cmd = ['zfs', 'recv', '-v']
        if forceOverwrite:
            recv_cmd.append('-F')
        recv_cmd.extend(['--', recvName])
        recv_stdin = process_send.stdout
        recv_label = "zfs recv"
    else:
        recvHost = normalize_ssh_host(recvHost)
        # -q: mbuffer otherwise writes a continuous status line to stderr
        m_buff_cmd = ['mbuffer', '-q', '-s', '256k', '-m', f'{mBufferSize}{mBufferUnit}']
        process_m_buff = subprocess.Popen(
            m_buff_cmd, stdin=process_send.stdout, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )
        process_send.stdout.close()

        remote_recv_parts = ['zfs', 'recv']
        if forceOverwrite:
            remote_recv_parts.append('-F')
        remote_recv_parts.extend(['-v', '--', shlex.quote(recvName)])
        remote_recv_cmd = ' '.join(remote_recv_parts)

        recv_cmd = ['ssh', '-o', 'BatchMode=yes']
        if str(recvPort) != '22':
            recv_cmd.extend(['-p', str(recvPort)])
        recv_cmd.extend(['--', f'{recvHostUser}@{recvHost}', remote_recv_cmd])
        recv_stdin = process_m_buff.stdout
        recv_label = "remote zfs recv"

    process_recv = subprocess.Popen(recv_cmd, stdin=recv_stdin, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    recv_stdin.close()

    recv_out, recv_err = [], []
    threads = [
        _drain(process_recv.stdout, recv_out, _recv_line_handler(state)),
        _drain(process_recv.stderr, recv_err),
    ]
    if process_m_buff is not None:
        threads.append(_drain(process_m_buff.stderr, mbuff_err))

    stream_send_progress(process_send, state)

    send_rc = process_send.wait()
    mbuff_rc = process_m_buff.wait() if process_m_buff is not None else 0
    recv_rc = process_recv.wait()
    for t in threads:
        t.join(timeout=5)

    # A failure on one side usually kills the other with a broken pipe, so report every source.
    errors = []
    if recv_rc != 0:
        errors.append(_join(recv_err) or f"{recv_label} failed with exit code {recv_rc}")
    if mbuff_rc != 0:
        errors.append(_join(mbuff_err) or f"mbuffer failed with exit code {mbuff_rc}")
    if send_rc != 0:
        errors.append('\n'.join(state['send_errors']) or f"zfs send failed with exit code {send_rc}")
    if errors:
        raise RuntimeError('\n'.join(errors))
    stdout = _join(recv_out)
    if stdout:
        print(stdout, flush=True)


def main():
    parser = argparse.ArgumentParser(description='Send ZFS Dataset')
    parser.add_argument('sendName', type=str, help='sending dataset name')
    parser.add_argument('recvName', type=str, help='receiving dataset name')
    parser.add_argument('sendName2', type=str, help='first snap for incremental send')
    parser.add_argument('forceOverwrite', type=str, default='False', help='forcefully overwrite existing dataset')
    parser.add_argument('compressed', type=str, default='False', help='sending dataset compression')
    parser.add_argument('raw', type=str, default='False', help='sending dataset raw')
    parser.add_argument('recvHost', type=str, help='receiving dataset host')
    parser.add_argument('recvPort', type=str, default='22', help='receiving dataset port')
    parser.add_argument('recvHostUser', type=str, help='receiving dataset host user')
    parser.add_argument('mBufferSize', type=str, default='1', help='mbuffer size')
    parser.add_argument('mBufferUnit', type=str, default="G", help='mbuffer unit')

    args = parser.parse_args()

    try:
        send_dataset(
            args.sendName,
            args.recvName,
            args.sendName2,
            args.forceOverwrite.lower() == 'true',
            args.compressed.lower() == 'true',
            args.raw.lower() == 'true',
            args.recvHost,
            args.recvPort,
            args.recvHostUser,
            args.mBufferSize,
            args.mBufferUnit,
        )
    except Exception as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()