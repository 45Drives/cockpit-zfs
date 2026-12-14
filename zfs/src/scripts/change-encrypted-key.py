# Python script for changing encrypted dataset keys
import subprocess
import argparse
import re
import sys

DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')


def validate_dataset_name(name):
    if not DATASET_RE.fullmatch(name) or any(part in ('.', '..') for part in name.split('/')):
        raise ValueError(f"Invalid dataset name: {name!r}")


def change_key(fileSystemName, passphrase_bytes):
    validate_dataset_name(fileSystemName)
    process = subprocess.Popen(
        ['zfs', 'change-key', '--', fileSystemName],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    stdout, stderr = process.communicate(input=passphrase_bytes)

    if process.returncode != 0:
        err_msg = stderr.decode('utf-8', errors='replace').strip() or f"zfs change-key failed with exit code {process.returncode}"
        print(err_msg, file=sys.stderr)
        sys.exit(process.returncode)

    if stdout:
        print(stdout.decode('utf-8', errors='replace'))


def main():
    parser = argparse.ArgumentParser(description='Change encryption key for ZFS Dataset')
    parser.add_argument('fileSystemName', type=str, help='fileSystemName')

    args = parser.parse_args()
    passphrase_bytes = sys.stdin.buffer.read()

    try:
        change_key(args.fileSystemName, passphrase_bytes)
    except Exception as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()