const ZFS_DATASET_RE = /^[A-Za-z][A-Za-z0-9_.:-]*(?:\/[A-Za-z0-9_.:-]+)*$/;
const ZFS_SNAPSHOT_SUFFIX_RE = /^(?!\.{1,2}(?![\s\S]))[A-Za-z0-9_.:-]+(?![\s\S])/;
const ZFS_POOL_NAME_RE = /^[A-Za-z][A-Za-z0-9_.:-]*$/;
const ZFS_POOL_GUID_RE = /^\d+$/;
const SSH_HOST_RE = /^(?:[A-Za-z0-9][A-Za-z0-9.:-]*|\[[0-9A-Fa-f:.]+\]|[0-9A-Fa-f:.]+)$/;
const SSH_USER_RE = /^[A-Za-z_][A-Za-z0-9_.-]*\$?$/;
const MBUFFER_UNITS = new Set(['b', 'k', 'M', 'G']);

const FORBIDDEN_EXACT_PATHS = new Set([
	'/',
	'/bin',
	'/boot',
	'/dev',
	'/etc',
	'/lib',
	'/lib64',
	'/proc',
	'/run',
	'/sbin',
	'/sys',
	'/usr',
]);

const FORBIDDEN_PREFIX_PATHS = [
	'/bin/',
	'/boot/',
	'/dev/',
	'/etc/',
	'/lib/',
	'/lib64/',
	'/proc/',
	'/run/',
	'/sbin/',
	'/sys/',
	'/usr/',
];

const CONTROL_CHARS_RE = /[\x00-\x1f\x7f]/;
const DEVICE_NAME_RE = /^[A-Za-z0-9_][A-Za-z0-9_.:+@\/-]*$|^\/[A-Za-z0-9_.:+@\/-]+$/;

function hasUnsafePathSegments(path: string): boolean {
	if (!path || CONTROL_CHARS_RE.test(path)) return true;
	const parts = path.split('/');
	return parts.some((part) => part === '.' || part === '..');
}

function normalizePosixPath(path: string): string {
	const collapsed = path.replace(/\/+/g, '/');
	if (collapsed.length > 1 && collapsed.endsWith('/')) {
		return collapsed.slice(0, -1);
	}
	return collapsed;
}

export function isValidZfsDatasetName(name: string): boolean {
	if (typeof name !== 'string' || !ZFS_DATASET_RE.test(name)) return false;
	return !name.split('/').some((segment) => segment === '.' || segment === '..');
}

export function isValidZfsSnapshotSuffix(name: string): boolean {
	return typeof name === 'string' && ZFS_SNAPSHOT_SUFFIX_RE.test(name);
}

export function isValidZfsSnapshotName(name: string): boolean {
	if (typeof name !== 'string') return false;
	const atIdx = name.indexOf('@');
	if (atIdx <= 0 || name.indexOf('@', atIdx + 1) !== -1) return false;
	const dataset = name.slice(0, atIdx);
	const snap = name.slice(atIdx + 1);
	return isValidZfsDatasetName(dataset) && isValidZfsSnapshotSuffix(snap);
}

export function isValidZfsPoolName(name: string): boolean {
	return typeof name === 'string' && ZFS_POOL_NAME_RE.test(name);
}

export function isValidPoolGuidOrName(value: string): boolean {
	if (typeof value !== 'string') return false;
	return ZFS_POOL_GUID_RE.test(value) || isValidZfsPoolName(value);
}

export function isValidMountpoint(mountpoint: string): boolean {
	if (typeof mountpoint !== 'string') return false;
	if (mountpoint === 'none' || mountpoint === 'legacy') return true;
	if (!mountpoint.startsWith('/') || hasUnsafePathSegments(mountpoint)) return false;
	const normalized = normalizePosixPath(mountpoint);
	if (FORBIDDEN_EXACT_PATHS.has(normalized)) return false;
	if (FORBIDDEN_PREFIX_PATHS.some((prefix) => normalized.startsWith(prefix))) return false;
	return true;
}

export function isValidAltRoot(altRoot: string): boolean {
	if (typeof altRoot !== 'string') return false;
	if (!altRoot.startsWith('/') || hasUnsafePathSegments(altRoot)) return false;
	const normalized = normalizePosixPath(altRoot);
	if (FORBIDDEN_EXACT_PATHS.has(normalized)) return false;
	if (FORBIDDEN_PREFIX_PATHS.some((prefix) => normalized.startsWith(prefix))) return false;
	return true;
}

export function isValidSshHost(host: string): boolean {
	return typeof host === 'string' && SSH_HOST_RE.test(host);
}

export function isValidSshUser(user: string): boolean {
	return typeof user === 'string' && SSH_USER_RE.test(user);
}

/** Disk/vdev identifier: bare name (sda, wwn-0x..., 1-1), numeric GUID, or absolute /dev path. */
export function isValidDeviceName(name: string): boolean {
	if (typeof name !== 'string' || name.length === 0 || name.length > 4096) return false;
	if (name.startsWith('-') || !DEVICE_NAME_RE.test(name)) return false;
	if (name.startsWith('/') && (!name.startsWith('/dev/') || !/[^/]/.test(name.slice(5)))) return false;
	return !name.split('/').some((part) => part === '.' || part === '..');
}

export function isValidSshPort(port: string | number): boolean {
	const str = String(port ?? '');
	if (!/^\d+$/.test(str)) return false;
	const num = Number(str);
	return Number.isInteger(num) && num >= 1 && num <= 65535;
}

export function isValidSshTarget(target: string): boolean {
	if (typeof target !== 'string' || target.length === 0) return false;
	const parts = target.split('@');
	if (parts.length === 1) {
		return isValidSshHost(parts[0]);
	}
	if (parts.length === 2) {
		return isValidSshUser(parts[0]) && isValidSshHost(parts[1]);
	}
	return false;
}

export function isValidMBufferConfig(size: string | number, unit: string): boolean {
	const str = String(size ?? '');
	if (!/^\d+$/.test(str) || Number(str) <= 0) return false;
	return MBUFFER_UNITS.has(unit);
}
