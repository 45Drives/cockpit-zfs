import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning, message=".*ABCs.*collections.*")
import json
import subprocess
import sys
from datetime import datetime, timezone

try:
    import libzfs
except Exception:
    libzfs = None

# Mirrors libzfs's parse_zfs_prop() for the properties the UI reads as "parsed".
_INT_PROPS = {
    'used', 'available', 'referenced', 'recordsize', 'copies', 'usedbysnapshots',
    'usedbydataset', 'usedbychildren', 'usedbyrefreservation', 'written',
    'logicalused', 'logicalreferenced', 'volsize', 'volblocksize',
}
_NULLABLE_ZERO_PROPS = {'quota', 'reservation', 'refquota', 'refreservation'}
_UINT64_MAX = '18446744073709551615'
_NULLABLE_MAX_PROPS = {'filesystem_limit', 'snapshot_limit', 'filesystem_count', 'snapshot_count'}


def _parse(prop, raw):
    if prop == 'creation':
        try:
            return str(datetime.fromtimestamp(int(raw), tz=timezone.utc))
        except ValueError:
            return raw
    if prop in _NULLABLE_ZERO_PROPS:
        if raw in ('0', 'none'):
            return None
    elif prop in _NULLABLE_MAX_PROPS:
        if raw in (_UINT64_MAX, 'none', '-'):
            return None
    elif prop not in _INT_PROPS:
        return raw
    try:
        return int(raw)
    except ValueError:
        return None


def _source(src):
    if src == '-':
        return 'NONE'
    if src.startswith('inherited'):
        return 'INHERITED'
    return src.upper()


def _zfs_get(parsable):
    cmd = ['zfs', 'get', '-H', '-o', 'name,property,value,source', '-t', 'filesystem,volume', 'all']
    if parsable:
        cmd.insert(3, '-p')
    out = subprocess.run(cmd, capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        parts = line.split('\t')
        if len(parts) == 4:
            yield parts


def datasets_from_cli():
    """Build libzfs asdict()-shaped datasets from `zfs get` when python3-libzfs is unavailable."""
    human = {(n, p): (v, s) for n, p, v, s in _zfs_get(False)}
    by_name = {}
    for name, prop, raw, _ in _zfs_get(True):
        value, src = human.get((name, prop), (raw, '-'))
        ds = by_name.setdefault(name, {'id': name, 'name': name, 'pool': name.split('/', 1)[0], 'properties': {}})
        ds['properties'][prop] = {'value': value, 'rawvalue': raw, 'parsed': _parse(prop, raw), 'source': _source(src)}

    for ds in by_name.values():
        props = ds['properties']
        ds['type'] = props.get('type', {}).get('value', '').upper()
        ds['mountpoint'] = props.get('mountpoint', {}).get('value') if props.get('mounted', {}).get('value') == 'yes' else None
        encryption = props.get('encryption', {}).get('value', 'off')
        if 'encryption' in props:
            root = props.get('encryptionroot', {}).get('value', '-')
            ds['encrypted'] = encryption not in ('off', '-')
            ds['encryption_root'] = None if root in ('', '-') else root
            ds['key_loaded'] = props.get('keystatus', {}).get('value') == 'available'

    def build(name):
        ds = dict(by_name[name])
        prefix = name + '/'
        ds['children'] = [build(c) for c in by_name if c.startswith(prefix) and '/' not in c[len(prefix):]]
        return ds

    return [build(name) for name in by_name]


def basic_typed_children(children):
    for i in range(0, len(children)):
        children[i]['properties']['creation']['parsed'] = str(children[i]['properties']['creation']['parsed'])

        if len(children[i]['children']) >= 1:
            children[i]['children'] = basic_typed_children(children[i]['children'])

    return children

def main():
    if libzfs is None:
        try:
            z_datasets = [d for d in datasets_from_cli() if d.get('type') in ('FILESYSTEM', 'VOLUME')]
        except Exception as e:
            print(f"Warning: zfs CLI fallback failed: {e}", file=sys.stderr)
            print(json.dumps({"error": str(e)}))
            return
        print(json.dumps(z_datasets, indent=4))
        return

    with libzfs.ZFS() as zfs:
        z_datasets = []

        for p in zfs.datasets:
            try:
                dataset = p.asdict()

                # Only include filesystems and volumes (zvols)
                if dataset.get('type') not in ('FILESYSTEM', 'VOLUME'):
                    continue

                dataset['properties']['creation']['parsed'] = str(dataset['properties']['creation']['parsed'])

                dataset['children'] = basic_typed_children(dataset['children'])

                z_datasets.append(dataset)
            except Exception as e:
                print(f"Warning: skipping dataset: {e}", file=sys.stderr)
                continue

    print(json.dumps(z_datasets, indent=4))
if __name__ == '__main__':
    main()
