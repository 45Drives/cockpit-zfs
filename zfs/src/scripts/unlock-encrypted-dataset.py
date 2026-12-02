# Python script for unlocking encrypted datasets
import subprocess
import argparse
import re
import sys

DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')


def validate_dataset_name(name):
    if not DATASET_RE.fullmatch(name) or any(part in ('.', '..') for part in name.split('/')):
        raise ValueError(f"Invalid dataset name: {name!r}")


def unlock_locked_dataset(name, passphrase_bytes):
    validate_dataset_name(name)
    process = subprocess.Popen(
        ['zfs', 'load-key', '--', name],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    stdout, stderr = process.communicate(input=passphrase_bytes)

    if process.returncode != 0:
        err_msg = stderr.decode('utf-8', errors='replace').strip() or f"zfs load-key failed with exit code {process.returncode}"
        print(err_msg, file=sys.stderr)
        sys.exit(process.returncode)

    if stdout:
        print(stdout.decode('utf-8', errors='replace'))


def main():
    parser = argparse.ArgumentParser(description='Unlock encrypted ZFS Dataset')
    parser.add_argument('name', type=str, help='dataset name')

    args = parser.parse_args()
    passphrase_bytes = sys.stdin.buffer.read()

    try:
        unlock_locked_dataset(args.name, passphrase_bytes)
    except Exception as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()