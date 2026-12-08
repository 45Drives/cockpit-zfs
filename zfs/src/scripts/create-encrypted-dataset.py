# Python script for creating an encrypted ZFS dataset
import subprocess
import argparse
import re
import sys

CERTIFIED_PROFILE = "PROFILE_ID=45D-FIPS-RL9.6-v1"
DATASET_RE = re.compile(r'^[A-Za-z][A-Za-z0-9_.:-]*(?:/[A-Za-z0-9_.:-]+)*$')


def certified_profile_installed():
    try:
        with open('/etc/45drives/fips-profile', 'r') as profile_file:
            return any(line.strip() == CERTIFIED_PROFILE for line in profile_file)
    except OSError:
        return False


_SIZE = r'[0-9]+(?:\.[0-9]+)?(?:[KMGTP](?:i?B)?|B)?'

# Each positional -o argument must be exactly "<expected property>=<allowed value>".
PROPERTY_RULES = {
    'atime': re.compile(r'on|off'),
    'casesensitivity': re.compile(r'sensitive|insensitive|mixed'),
    'compression': re.compile(r'on|off|lzjb|zle|lz4|gzip(?:-[1-9])?|zstd(?:-[0-9]{1,2}|-fast(?:-[0-9]{1,4})?)?'),
    'dedup': re.compile(r'on|off|verify|(?:sha256|sha512|skein|edonr|blake3)(?:,verify)?'),
    'dnodesize': re.compile(r'legacy|auto|1k|2k|4k|8k|16k'),
    'xattr': re.compile(r'on|off|sa|dir'),
    'recordsize': re.compile(_SIZE, re.IGNORECASE),
    'quota': re.compile(r'none|' + _SIZE, re.IGNORECASE),
    'readonly': re.compile(r'on|off'),
    'encryption': re.compile(r'on|aes-(?:128|192|256)-(?:ccm|gcm)'),
}

VALUE_ALIASES = {('xattr', 'system attribute'): 'sa'}


def validate_dataset_name(name):
    if not DATASET_RE.fullmatch(name) or any(part in ('.', '..') for part in name.split('/')):
        raise ValueError(f"Invalid dataset path: {name!r}")


def validate_property(expected, arg):
    prop, sep, value = arg.partition('=')
    if prop != expected or not sep:
        raise ValueError(f"Expected {expected}=<value>, got {arg!r}")
    value = VALUE_ALIASES.get((prop, value.lower()), value)
    if not PROPERTY_RULES[prop].fullmatch(value):
        raise ValueError(f"Invalid value for {prop}: {value!r}")
    return f"{prop}={value}"


def create_encrypted_dataset(atime, case, compress, dedup, dnode, xattr, record, quota, readonly, encryption, path, passphrase_bytes):
    if certified_profile_installed():
        raise RuntimeError(
            'Native ZFS encryption is disabled in 45D-FIPS-RL9.6-v1; '
            'use LUKS/dm-crypt beneath the ZFS pool.'
        )

    validate_dataset_name(path)
    props = [
        validate_property('atime', atime),
        validate_property('casesensitivity', case),
        validate_property('compression', compress),
        validate_property('dedup', dedup),
        validate_property('dnodesize', dnode),
        validate_property('xattr', xattr),
        validate_property('recordsize', record),
        validate_property('quota', quota),
        validate_property('readonly', readonly),
        validate_property('encryption', encryption),
        # Passphrase is only ever accepted on stdin.
        'keyformat=passphrase',
        'keylocation=prompt',
    ]

    cmd = ['zfs', 'create']
    for prop in props:
        cmd.extend(['-o', prop])
    cmd.extend(['--', path])

    process = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    stdout, stderr = process.communicate(input=passphrase_bytes)

    if process.returncode != 0:
        err_msg = stderr.decode('utf-8', errors='replace').strip() or f"zfs create failed with exit code {process.returncode}"
        print(err_msg, file=sys.stderr)
        sys.exit(process.returncode)

    if stdout:
        print(stdout.decode('utf-8', errors='replace'))


def main():
    parser = argparse.ArgumentParser(description='Create and encrypt a ZFS Dataset')
    parser.add_argument('cmdString', type=str, help='zfs create')
    parser.add_argument('atime', type=str, help='access time')
    parser.add_argument('case', type=str, help='case sensitivity')
    parser.add_argument('compress', type=str, help='compression')
    parser.add_argument('dedup', type=str, help='deduplication')
    parser.add_argument('dnode', type=str, help='dnode size')
    parser.add_argument('xattr', type=str, help='extended attributes')
    parser.add_argument('record', type=str, help='record size')
    parser.add_argument('quota', type=str, help='quota')
    parser.add_argument('readonly', type=str, help='read only')
    parser.add_argument('encryption', type=str, help='encryption')
    parser.add_argument('keyformat', type=str, help='ignored; always keyformat=passphrase')
    parser.add_argument('keylocation', type=str, help='ignored; always keylocation=prompt')
    parser.add_argument('path', type=str, help='path')

    args = parser.parse_args()
    passphrase_bytes = sys.stdin.buffer.read()

    try:
        create_encrypted_dataset(
            args.atime, args.case, args.compress, args.dedup, args.dnode,
            args.xattr, args.record, args.quota, args.readonly,
            args.encryption, args.path,
            passphrase_bytes,
        )
    except Exception as e:
        print(str(e), file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()

