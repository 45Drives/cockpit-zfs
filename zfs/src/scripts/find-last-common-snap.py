import subprocess
import json
import argparse
import re
import shlex
import sys

DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')
HOST_RE = re.compile(r'^(?:[A-Za-z0-9][A-Za-z0-9.:-]*|\[[0-9A-Fa-f:.]+\]|[0-9A-Fa-f:.]+)$')
USER_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]*\$?$')


def normalize_ssh_host(host):
    return host[1:-1] if host.startswith('[') and host.endswith(']') else host


def validate_inputs(recvName, recvHost, recvPort, recvHostUser):
    if not DATASET_RE.fullmatch(recvName) or any(part in ('.', '..') for part in recvName.split('/')):
        raise ValueError(f"Invalid receiving dataset name: {recvName!r}")
    if not HOST_RE.fullmatch(recvHost):
        raise ValueError(f"Invalid SSH host: {recvHost!r}")
    if not USER_RE.fullmatch(recvHostUser):
        raise ValueError(f"Invalid SSH user: {recvHostUser!r}")
    if not re.fullmatch(r"[0-9]+", str(recvPort)) or not (1 <= int(recvPort) <= 65535):
        raise ValueError(f"Invalid SSH port: {recvPort!r}")


def get_snapshots_info(recvName, recvHost, recvPort, recvHostUser):
    validate_inputs(recvName, recvHost, recvPort, recvHostUser)
    recvHost = normalize_ssh_host(recvHost)
    remote_cmd = f"zfs list -H -o name,guid,creation -t snapshot -- {shlex.quote(recvName)}"
    ssh_cmd = ['ssh', '-o', 'BatchMode=yes']
    if str(recvPort) != '22':
        ssh_cmd.extend(['-p', str(recvPort)])
    ssh_cmd.extend(['--', f'{recvHostUser}@{recvHost}', remote_cmd])

    process = subprocess.Popen(
        ssh_cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        universal_newlines=True,
    )

    stdout, stderr = process.communicate()

    if process.returncode != 0:
        return []

    snapshots_info = []
    for line in stdout.splitlines():
        name, guid, creation_str = line.split('\t')
        snapshot_data = {'name': name, 'guid': guid, 'creation': creation_str}
        snapshots_info.append(snapshot_data)

    snapshots_info.sort(key=lambda x: x['creation'], reverse=True)

    return snapshots_info


def main():
    parser = argparse.ArgumentParser(description='Send ZFS Dataset')

    parser.add_argument('recvName', type=str, help='receiving dataset name')
    parser.add_argument('recvHost', type=str, help='receiving dataset host')
    parser.add_argument('recvPort', type=str, default='22', help='receiving dataset port')
    parser.add_argument('recvHostUser', type=str, help='receiving dataset host user')

    args = parser.parse_args()

    try:
        snapshots_info = get_snapshots_info(args.recvName, args.recvHost, args.recvPort, args.recvHostUser)
    except ValueError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)

    print(json.dumps(snapshots_info, indent=2))

    return snapshots_info


if __name__ == '__main__':
    main()
