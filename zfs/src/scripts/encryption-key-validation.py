# Python script for checking encryption passphrase is valid
import subprocess
import argparse
import re
import sys

DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')


def validate_dataset_name(name):
    if not DATASET_RE.fullmatch(name) or any(part in ('.', '..') for part in name.split('/')):
        raise ValueError(f"Invalid dataset name: {name!r}")


def check_key(fileSystemName, passphrase_bytes):
    validate_dataset_name(fileSystemName)
    process = subprocess.Popen(
        ['zfs', 'load-key', '-n', '--', fileSystemName],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    process.communicate(input=passphrase_bytes)
    return process.returncode == 0


def main():
    parser = argparse.ArgumentParser(description='Check encryption key validity for ZFS Dataset')
    parser.add_argument('fileSystemName', type=str, help='fileSystemName')

    args = parser.parse_args()
    passphrase_bytes = sys.stdin.buffer.read()

    try:
        is_valid = check_key(args.fileSystemName, passphrase_bytes)
    except Exception:
        is_valid = False

    print(str(is_valid).lower())


if __name__ == '__main__':
    main()
