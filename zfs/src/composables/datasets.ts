import { legacy } from '@45drives/houston-common-lib';// @ts-ignore
import get_datasets_script from "../scripts/get-datasets.py?raw";
// @ts-ignore
import create_encrypted_dataset_script from "../scripts/create-encrypted-dataset.py?raw";
// @ts-ignore
import change_passphrase_script from "../scripts/change-encrypted-key.py?raw";
// @ts-ignore
import unlock_dataset_script from "../scripts/unlock-encrypted-dataset.py?raw";
// @ts-ignore
import validate_passphrase_script from "../scripts/encryption-key-validation.py?raw";
import {ZFSFileSystemInfo, Dataset, DatasetCreateOptions} from "@45drives/houston-common-lib"
import { FileSystemEditConfig } from '../types';
import { isValidMountpoint, isValidZfsDatasetName } from '../utils/validation';

//['/usr/bin/env', 'python3', '-c', script, ...args ]
const { errorString, useSpawn } = legacy;

async function spawnWithStdin(cmd: string[], stdinData: string): Promise<string> {
	const proc = cockpit.spawn(cmd, { superuser: 'try', err: 'message' });
	proc.input(stdinData);
	return await proc;
}

export async function getDatasets() {
    try {
        const state = useSpawn(['/usr/bin/env', 'python3', '-c', get_datasets_script], { superuser: 'try' });
        const datasets = (await state.promise()).stdout;
        return datasets;
    } catch (state) {
        console.error(errorString(state));
        return JSON.stringify({ error: errorString(state) });
    }
}

export async function createEncryptedDataset(fileSystemData : Dataset&DatasetCreateOptions, passphrase? : string) {
	try {
		const path = fileSystemData.parent + '/' + fileSystemData.name;
		if (!isValidZfsDatasetName(path)) {
			return { error: `Invalid dataset path: ${path}` };
		}

		let quota = '';
		if (Number(fileSystemData.quota) == 0) {
			quota = 'quota=none';
		} else {
			quota = ('quota=' + fileSystemData.quota);
		}
		let args = {
			cmd: 'zfs',
			atime : 'atime=' + fileSystemData.atime,
			case : 'casesensitivity=' + fileSystemData.casesensitivity,
			compress : 'compression=' + fileSystemData.compression,
			dedup : 'dedup=' + fileSystemData.dedup,
			dnode : 'dnodesize=' + fileSystemData.dnodesize,
			xattr : 'xattr=' + fileSystemData.xattr,
			record : 'recordsize=' + fileSystemData.recordsize,
			quota : quota,
			readonly : 'readonly=' + fileSystemData.readonly,
			encryption : 'encryption=' + fileSystemData.encryption!,
			keyformat: 'keyformat=passphrase',
			keylocation: 'keylocation=prompt',
			path,
		}
		const stdout = await spawnWithStdin(
			['/usr/bin/env', 'python3', '-c', create_encrypted_dataset_script, args.cmd, args.atime, args.case, args.compress, args.dedup, args.dnode, args.xattr, args.record, args.quota, args.readonly, args.encryption, args.keyformat, args.keylocation, args.path],
			passphrase ?? ''
		);
		return stdout;
		
	} catch (state: any) {
		const errorMessage = state?.message || errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function changePassphrase(fileSystemName : string, newPassphrase : string) {
	try {
		if (!isValidZfsDatasetName(fileSystemName)) {
			return { error: `Invalid dataset name: ${fileSystemName}` };
		}
		const stdout = await spawnWithStdin(
			['/usr/bin/env', 'python3', '-c', change_passphrase_script, fileSystemName],
			newPassphrase
		);

		return stdout;
	} catch (state: any) {
		const errorMessage = state?.message || errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function isPassphraseValid(fileSystemName : string, passphrase : string) {
	try {
		if (!isValidZfsDatasetName(fileSystemName)) {
			return false;
		}
		const stdout = await spawnWithStdin(
			['/usr/bin/env', 'python3', '-c', validate_passphrase_script, fileSystemName],
			passphrase
		);

		return stdout.trim().toLowerCase() === 'true';

	} catch (state) {
		console.error(errorString(state));
		return false;
	}
}

export async function configureDataset(fileSystemData : FileSystemEditConfig) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}

		let cmdString = ['zfs', 'set'];

		const hasProperties = hasChanges(fileSystemData);

		if (hasProperties) {
			if (fileSystemData.readonly) {
				cmdString.push('readonly=' + fileSystemData.readonly);
			}
			if (fileSystemData.record) {
				cmdString.push('recordsize=' + fileSystemData.record);
			}
			if (fileSystemData.aclinherit) {
				cmdString.push('aclinherit=' + fileSystemData.aclinherit);
			}
			if (fileSystemData.acltype) {
				cmdString.push('acltype=' + fileSystemData.acltype);
			}
			if (fileSystemData.atime) {
				cmdString.push('atime=' + fileSystemData.atime);
			}
			if (fileSystemData.dedup) {
				cmdString.push('dedup=' + fileSystemData.dedup);
			}
			if (fileSystemData.compression) {
				cmdString.push('compression=' + fileSystemData.compression);
			}
			if (fileSystemData.checksum) {
				cmdString.push('checksum=' + fileSystemData.checksum);
			}
			if (fileSystemData.dnodesize) {
				cmdString.push('dnodesize=' + fileSystemData.dnodesize);
			}
			if (fileSystemData.xattr) {
				cmdString.push('xattr=' + fileSystemData.xattr);
			}
			if (fileSystemData.quota != null && String(fileSystemData.quota) !== '') {
				if (Number(fileSystemData.quota) == 0) {
					cmdString.push('quota=none');
				} else {
					cmdString.push('quota=' + fileSystemData.quota);
				}
			}
			if (fileSystemData.refreservation != null && String(fileSystemData.refreservation) !== '') {
				if (Number(fileSystemData.refreservation) == 0) {
					cmdString.push('refreservation=none');
				} else {
					cmdString.push('refreservation=' + fileSystemData.refreservation);
				}
			}
			if (fileSystemData.mountpoint) {
				if (!isValidMountpoint(fileSystemData.mountpoint)) {
					return { error: `Invalid mountpoint: ${fileSystemData.mountpoint}` };
				}
				cmdString.push('mountpoint=' + fileSystemData.mountpoint);
			}
			if (fileSystemData.canmount) {
				cmdString.push('canmount=' + fileSystemData.canmount);
			}

			if (cmdString.length === 2) return '';
			cmdString.push(fileSystemData.name);
			
			const state = useSpawn(cmdString);
			const output = await state.promise();

			return output.stdout;

		} else {
			console.log("There are no selected properties to change.");
			return '';
		}

	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function destroyDataset(fileSystemData : ZFSFileSystemInfo, forceDestroy? : boolean, destroyChildren?: boolean, destroyDependents?: boolean) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}

		let cmdString = ['zfs', 'destroy'];

		if (destroyDependents) {
			cmdString.push('-R');
		}

		if (forceDestroy) {
			cmdString.push('-f');
		}

		if (destroyChildren) {
			cmdString.push('-r');
		}

		cmdString.push('--', fileSystemData.name);
		const state = useSpawn(cmdString);
		const output = await state.promise();
		return output.stdout;
	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function unmountFileSystem(fileSystemData: ZFSFileSystemInfo, forceUnmount?: boolean) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}

		let cmdString = ['zfs', 'unmount'];
		
		if (forceUnmount) {
			cmdString.push('-f');
		}

		cmdString.push('--', fileSystemData.name);

		const state = useSpawn(cmdString);
		const output = await state.promise();
		return output.stdout;
	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function mountFileSystem(fileSystemData: ZFSFileSystemInfo, forceMount?: boolean) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}

		let cmdString = ['zfs', 'mount'];
		
		if (forceMount) {
			cmdString.push('-f');
		}

		cmdString.push('--', fileSystemData.name);

		const state = useSpawn(cmdString);
		const output = await state.promise();
		return output.stdout;
	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function lockFileSystem(fileSystemData: ZFSFileSystemInfo) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}

		let cmdString = ['zfs', 'unload-key', '--', fileSystemData.name];
		const state = useSpawn(cmdString);
		const output = await state.promise();
		return output.stdout;
	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function unlockFileSystem(fileSystemData: ZFSFileSystemInfo, passphrase : string) {
	try {
		if (!isValidZfsDatasetName(fileSystemData.name)) {
			return { error: `Invalid dataset name: ${fileSystemData.name}` };
		}
		const stdout = await spawnWithStdin(
			['/usr/bin/env', 'python3', '-c', unlock_dataset_script, fileSystemData.name],
			passphrase
		);
		return stdout;
	} catch (state: any) {
		const errorMessage = state?.message || errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function renameFileSystem(oldPath, newPath, forceUnmount?, createParent?) {
	try {
		if (!isValidZfsDatasetName(oldPath)) {
			return { error: `Invalid dataset name: ${oldPath}` };
		}
		if (!isValidZfsDatasetName(newPath)) {
			return { error: `Invalid new dataset name: ${newPath}` };
		}

		let cmdString = ['zfs', 'rename'];

		if (createParent) {
			cmdString.push('-p');
		}

		if (forceUnmount) {
			cmdString.push('-f');
		}

		cmdString.push('--', oldPath, newPath);

		const state = useSpawn(cmdString);
		const output = await state.promise();
		return output.stdout;
	} catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

const properties = [
	'readonly',
	'mountpoint',
	'canmount',
	'atime',
	'quota',
	'record',
	'refreservation',
	'aclinherit',
	'acltype',
	'dedup',
	'compression',
	'checksum',
	'dnodesize',
	'xattr',
]

function hasChanges(fileSystemData) {

	for (const property of properties) {
		if (property in fileSystemData) {
			return true;
		}
	}

	return false;
}

