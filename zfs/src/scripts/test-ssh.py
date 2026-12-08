import subprocess
import argparse
import re
import sys

HOST_RE = re.compile(r'^(?:[A-Za-z0-9][A-Za-z0-9.:-]*|\[[0-9A-Fa-f:.]+\]|[0-9A-Fa-f:.]+)$')
USER_RE = re.compile(r'^[A-Za-z_][A-Za-z0-9_.-]*\$?$')


def validate_ssh_target(target):
    parts = target.split('@')
    if len(parts) == 1:
        if not HOST_RE.fullmatch(parts[0]):
            raise ValueError(f"Invalid SSH host: {target!r}")
    elif len(parts) == 2:
        user, host = parts
        if not USER_RE.fullmatch(user) or not HOST_RE.fullmatch(host):
            raise ValueError(f"Invalid SSH target: {target!r}")
    else:
        raise ValueError(f"Invalid SSH target: {target!r}")


def normalize_ssh_target(target):
    parts = target.split('@')
    parts[-1] = parts[-1][1:-1] if parts[-1].startswith('[') and parts[-1].endswith(']') else parts[-1]
    return '@'.join(parts)


def test_passwordless_ssh(target):
    validate_ssh_target(target)
    try:
        test_cmd = ['ssh', '-o', 'BatchMode=yes', '--', normalize_ssh_target(target), 'echo Success']

        process_test = subprocess.Popen(
            test_cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )

        stdout, stderr = process_test.communicate()

        if process_test.returncode != 0:
            return False
        else:
            print(stdout.decode('utf-8', errors='replace'))
            return True

    except subprocess.CalledProcessError as e:
        print(f"Error: {e.stderr}", file=sys.stderr)
        return False


def main():
    parser = argparse.ArgumentParser(description='Test passwordless SSH connection')

    parser.add_argument('sshTarget', type=str, help='ssh target')

    args = parser.parse_args()

    try:
        if test_passwordless_ssh(args.sshTarget):
            print("True")
        else:
            print("False")
    except ValueError as e:
        print(str(e), file=sys.stderr)
        sys.exit(2)

if __name__ == "__main__":
    main()