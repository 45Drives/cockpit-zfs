import { legacy } from '@45drives/houston-common-lib';
import { convertTimestampToLocal, convertTimestampFormat } from '../composables/helpers';
// @ts-ignore
import get_snapshots_script from "../scripts/get-snapshots.py?raw";
// @ts-ignore
import send_dataset_script from "../scripts/send-snapshot.py?raw";
// @ts-ignore
import check_dataset_script from"../scripts/check-dataset.py?raw";
// @ts-ignore
import get_recent_snaps_script from"../scripts/find-last-common-snap.py?raw";
// @ts-ignore
import check_remote_snaps_script from"../scripts/check-remote-snapshots.py?raw";
import { NewSnapshot, SendingDataset, SendProgress, SnapSnippet } from '../types';
import {
	isValidMBufferConfig,
	isValidSshHost,
	isValidSshPort,
	isValidSshUser,
	isValidZfsDatasetName,
	isValidZfsSnapshotName,
	isValidZfsSnapshotSuffix,
} from '../utils/validation';

//['/usr/bin/env', 'python3', '-c', script, ...args ]
const {errorString, useSpawn } = legacy;
export async function getSnapshots() {
    try {
        // Use the script without any dataset name to get all snapshots
        const argument = `all`;

        const state = useSpawn(['/usr/bin/env', 'python3', '-c', get_snapshots_script, argument], { superuser: 'try' });
        const snapshots = (await state.promise()).stdout;
        return JSON.parse(snapshots!); 
    } catch (error) {
        console.error("Error fetching all snapshots:", error);
        return null;
    }
}


export async function getSnapshotsOfDataset(datasetName) {
    try {
        // Use the script with datasetName to get snapshots for that specific dataset
        const argument = `dataset:${datasetName}`;
        const command = ['/usr/bin/env', 'python3','-c', get_snapshots_script, argument]; // Pass the script and argument separately
        const state = useSpawn(command, { superuser: 'try' });
        const snapshots = (await state.promise()).stdout;
        return JSON.parse(snapshots!); // Assuming the snapshots are in JSON format
    } catch (error) {
        console.error(`Error fetching snapshots for dataset "${datasetName}":`, error);
        return null;
    }
}



export async function getSnapshotsOfPool(poolName) {
    try {
        const argument = `pool:${poolName}`;
        // Use the script with datasetName to get snapshots for that specific dataset
        const command = ['/usr/bin/env', 'python3','-c', get_snapshots_script, argument];
        const state = useSpawn(command, { superuser: 'try' });
        const snapshots = (await state.promise()).stdout;
        return JSON.parse(snapshots!); // Assuming the snapshots are in JSON format
    } catch (error) {
        console.error(`Error fetching snapshots for dataset "${poolName}":`, error);
        return null;
    }
}

export async function createSnapshot(newSnap : NewSnapshot) {
    try {
        const fullName = `${newSnap.filesystem}@${newSnap.name}`;
        if (!isValidZfsSnapshotName(fullName)) {
            return { error: `Invalid snapshot name: ${fullName}` };
        }

        let cmdString = ['zfs', 'snapshot'];

        if (newSnap.snapChildren) {
            cmdString.push('-r');
        }

        cmdString.push('--', fullName);
			
        const state = useSpawn(cmdString);
        const output = await state.promise();
        return output.stdout;
    } catch (state) {
        const errorMessage = errorString(state);
        console.error(errorMessage);
        return { error: errorMessage };
    }
}

export async function destroySnapshot(snapshotName, destroyChildrenSameName, destroyAllChildren) {
    try {
        if (!isValidZfsSnapshotName(snapshotName)) {
            return { error: `Invalid snapshot name: ${snapshotName}` };
        }

        let cmdString = ['zfs', 'destroy'];

        if (destroyChildrenSameName) {
            cmdString.push('-r');
        }

        if (destroyAllChildren) {
            cmdString.push('-R');
        }

        cmdString.push('--', snapshotName);
			
        const state = useSpawn(cmdString);
        const output = await state.promise();
        return output.stdout;
    } catch (state) {
        const errorMessage = errorString(state);
        console.error(errorMessage);
        return { error: errorMessage };
    }
}

export async function destroySnapshotsBulk(
    snapshotNames: string[],
    onProgress?: (current: number, total: number, currentSnapshot: string | null) => void,
    cancelSignal?: { value: boolean }
): Promise<{ succeeded: string[], failed: Array<{ snapshot: string, error: string }>, cancelled: boolean }> {
    const batchSize = 100;
    const succeeded: string[] = [];
    const failed: Array<{ snapshot: string, error: string }> = [];
    const total = snapshotNames.length;
    const datasets = new Map<string, string[]>();
    let processed = 0;

    for (const snapshot of snapshotNames) {
        if (!isValidZfsSnapshotName(snapshot)) {
            failed.push({ snapshot, error: `Invalid snapshot name: ${snapshot}` });
            processed++;
        } else {
            const dataset = snapshot.slice(0, snapshot.indexOf('@'));
            const names = datasets.get(dataset) ?? [];
            names.push(snapshot);
            datasets.set(dataset, names);
        }
    }

    if (processed > 0) onProgress?.(processed, total, null);

    for (const [dataset, names] of datasets) {
        for (let i = 0; i < names.length; i += batchSize) {
            if (cancelSignal?.value) return { succeeded, failed, cancelled: true };

            const batch = names.slice(i, i + batchSize);
            const target = `${dataset}@${batch.map(name => name.slice(dataset.length + 1)).join(',')}`;
            onProgress?.(processed, total, target);

            try {
                await useSpawn(['zfs', 'destroy', '--', target]).promise();
                succeeded.push(...batch);
                processed += batch.length;
            } catch (state) {
                if (batch.length === 1) {
                    failed.push({ snapshot: batch[0], error: errorString(state) });
                    processed++;
                } else {
                    for (const snapshot of batch) {
                        if (cancelSignal?.value) return { succeeded, failed, cancelled: true };
                        onProgress?.(processed, total, snapshot);

                        try {
                            await useSpawn(['zfs', 'destroy', '--', snapshot]).promise();
                            succeeded.push(snapshot);
                        } catch (snapshotState) {
                            failed.push({ snapshot, error: errorString(snapshotState) });
                        }
                        processed++;
                        onProgress?.(processed, total, null);
                    }
                }
            }
            onProgress?.(processed, total, null);
        }
    }

    return { succeeded, failed, cancelled: false };
}

export async function rollbackSnapshot(snapshot, destroyNewerSnaps, destroyAllNewer) {
    try {
        if (!isValidZfsSnapshotName(snapshot.name)) {
            return { error: `Invalid snapshot name: ${snapshot.name}` };
        }

        let cmdString = ['zfs', 'rollback'];

        if (destroyNewerSnaps) {
            cmdString.push('-r');
        }

        if (destroyAllNewer) {
            cmdString.push('-R');
        }

        cmdString.push('--', snapshot.name);
			
        const state = useSpawn(cmdString);
        const output = await state.promise();
        return output.stdout;
    } catch (state) {
        const errorMessage = errorString(state);
        console.error(errorMessage);
        return { error: errorMessage };
    }
}

// Formats on the host so the name uses the host's local timezone, matching the
// scheduler's snapshot names (Python strftime "%Y.%m.%d-%H.%M.%S").
export async function getHostSnapshotTimestamp(rawTimestamp: number | string): Promise<string | null> {
    const epoch = String(rawTimestamp).trim();
    if (!/^\d+$/.test(epoch)) {
        return null;
    }
    try {
        const state = useSpawn(['date', '-d', `@${epoch}`, '+%Y.%m.%d-%H.%M.%S']);
        const output = await state.promise();
        const stamp = String(output.stdout).trim();
        return /^\d{4}\.\d{2}\.\d{2}-\d{2}\.\d{2}\.\d{2}$/.test(stamp) ? stamp : null;
    } catch (state) {
        console.error(errorString(state));
        return null;
    }
}

export async function renameSnapshot(snapshotName, newName, renameChildren?) {
    try {
        if (!isValidZfsSnapshotName(snapshotName)) {
            return { error: `Invalid snapshot name: ${snapshotName}` };
        }
        const validNewName = isValidZfsSnapshotName(newName) || isValidZfsSnapshotSuffix(newName);
        if (!validNewName) {
            return { error: `Invalid new snapshot name: ${newName}` };
        }

        let cmdString = ['zfs', 'rename'];

        if (renameChildren) {
            cmdString.push('-r');
        }

        cmdString.push('--', snapshotName, newName);
			
        const state = useSpawn(cmdString);
        const output = await state.promise();
        return output.stdout;
    } catch (state) {
        const errorMessage = errorString(state);
        console.error(errorMessage);
        return { error: errorMessage };
    }
}

export async function cloneSnapshot(snapName, newParentFS, cloneName, createParent?) {
    try {
        const targetPath = `${newParentFS}/${cloneName}`;
        if (!isValidZfsSnapshotName(snapName)) {
            return { error: `Invalid snapshot name: ${snapName}` };
        }
        if (!isValidZfsDatasetName(targetPath)) {
            return { error: `Invalid clone target dataset: ${targetPath}` };
        }

        let cmdString = ['zfs', 'clone'];

        if (createParent) {
            cmdString.push('-p');
        }

        cmdString.push('--', `${snapName}`, targetPath);
			
        const state = useSpawn(cmdString);
        const output = await state.promise();
        return output.stdout;
    } catch (state) {
        const errorMessage = errorString(state);
        console.error(errorMessage);
        return { error: errorMessage };
    }
}

function validateRemoteSshFields(sendingData: SendingDataset): string | null {
    if (!isValidZfsDatasetName(sendingData.recvName)) {
        return `Invalid receiving dataset name: ${sendingData.recvName}`;
    }
    if (!isValidSshHost(sendingData.recvHost)) {
        return `Invalid SSH host: ${sendingData.recvHost}`;
    }
    if (!isValidSshUser(sendingData.recvHostUser ?? '')) {
        return `Invalid SSH user: ${sendingData.recvHostUser}`;
    }
    if (!isValidSshPort(sendingData.recvPort || '22')) {
        return `Invalid SSH port: ${sendingData.recvPort}`;
    }
    return null;
}

export async function sendSnapshot(
    sendingData: SendingDataset,
    onProgress?: (progress: SendProgress) => void
) {
	try {
        if (!isValidZfsSnapshotName(sendingData.sendName)) {
            return { error: `Invalid source snapshot name: ${sendingData.sendName}` };
        }
        if (!isValidZfsDatasetName(sendingData.recvName)) {
            return { error: `Invalid receiving dataset name: ${sendingData.recvName}` };
        }
        if (sendingData.sendIncName && !isValidZfsSnapshotName(sendingData.sendIncName)) {
            return { error: `Invalid incremental snapshot name: ${sendingData.sendIncName}` };
        }
        if (sendingData.recvHost) {
            const sshErr = validateRemoteSshFields(sendingData);
            if (sshErr) return { error: sshErr };
            const size = sendingData.mBufferConfig?.size ?? 1;
            const unit = sendingData.mBufferConfig?.unit ?? 'G';
            if (!isValidMBufferConfig(size, unit)) {
                return { error: `Invalid mbuffer configuration: ${size}${unit}` };
            }
        }

		const proc = cockpit.spawn(
			[
				'/usr/bin/env',
				'python3',
				'-u',
				'-c',
				send_dataset_script,
				String(sendingData.sendName),
				String(sendingData.recvName),
				String(sendingData.sendIncName ?? ''),
				String(Boolean(sendingData.sendOpts.forceOverwrite)),
				String(Boolean(sendingData.sendOpts.compressed)),
				String(Boolean(sendingData.sendOpts.raw)),
				String(sendingData.recvHost ?? ''),
				String(sendingData.recvPort || '22'),
				String(sendingData.recvHostUser ?? ''),
				String(sendingData.mBufferConfig?.size ?? 1),
				String(sendingData.mBufferConfig?.unit ?? 'G'),
			],
			{ superuser: 'try', err: 'message' }
		);

		let buffer = '';
		const outputChunks: string[] = [];

		proc.stream((chunk: string) => {
			outputChunks.push(chunk);
			if (!onProgress) return;
			buffer += chunk;
			const lines = buffer.split('\n');
			buffer = lines.pop() ?? '';
			for (const line of lines) {
				if (line.startsWith('PROGRESS:')) {
					try {
						const parsed = JSON.parse(line.slice('PROGRESS:'.length)) as SendProgress;
						onProgress(parsed);
					} catch (error) {
						console.warn('Ignoring malformed snapshot progress line:', error);
					}
				}
			}
		});

		await proc;
		if (onProgress && buffer.startsWith('PROGRESS:')) {
			try {
				onProgress(JSON.parse(buffer.slice('PROGRESS:'.length)) as SendProgress);
			} catch (error) {
				console.warn('Ignoring malformed final snapshot progress line:', error);
			}
		}
		return outputChunks.join('');
	} catch (state: any) {
		const errorMessage = state?.message || errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function doesDatasetExist(sendingData : SendingDataset) {
    try {
        const sshErr = validateRemoteSshFields(sendingData);
        if (sshErr) {
            return { error: sshErr };
        }

		const state = useSpawn(['/usr/bin/env', 'python3', '-c', check_dataset_script, sendingData.recvName, sendingData.recvHost, sendingData.recvPort || '22', sendingData.recvHostUser], { superuser: 'try'});

		const output = await state.promise();
		
		if (output.stdout!.includes('True')) {
			return true;
		} else {
			return false;
		}
    } catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function doesDatasetHaveSnaps(sendingData : SendingDataset) {
    try {
        const sshErr = validateRemoteSshFields(sendingData);
        if (sshErr) {
            return { error: sshErr };
        }

		const state = useSpawn(['/usr/bin/env', 'python3', '-c', check_remote_snaps_script, sendingData.recvName, sendingData.recvHost, sendingData.recvPort || '22', sendingData.recvHostUser], { superuser: 'try' });

		const output = await state.promise();
		
		if (output.stdout!.includes('True')) {
			return true;
		} else {
			return false;
		}
    } catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
		return { error: errorMessage };
	}
}

export async function getRecentSnaps(sendingData : SendingDataset) {
    try {
        const sshErr = validateRemoteSshFields(sendingData);
        if (sshErr) {
            return JSON.stringify({ error: sshErr });
        }

		const state = useSpawn(['/usr/bin/env', 'python3', '-c', get_recent_snaps_script, sendingData.recvName, sendingData.recvHost, sendingData.recvPort || '22', sendingData.recvHostUser], { superuser: 'try' });

		const output = await state.promise();
		return output.stdout;

    } catch (state) {
		const errorMessage = errorString(state);
		console.error(errorMessage);
        return JSON.stringify({ error: errorMessage }); 
	}
}

export async function formatRecentSnaps(sendingData : SendingDataset, snapSnips : SnapSnippet[]) {
    try {
        const rawJSON = await getRecentSnaps(sendingData);

        if (rawJSON) {
            const parsedJSON = (JSON.parse(rawJSON));
            parsedJSON.forEach(snap => {
                if (snap) {
                    const creation = convertTimestampToLocal(convertTimestampFormat(snap.creation));
                    if (!creation) {
                        console.warn(`Skipping snapshot with an invalid creation timestamp: ${snap.name}`);
                        return;
                    }
                    const snapSnip : SnapSnippet = {
                        name: snap.name,
                        guid: snap.guid,
                        creation,
                    }
                    // console.log('snapSnip after:', snapSnip);
                    snapSnips.push(snapSnip);
                } else {
                    console.log('no recent snaps');
                }
               
            });
        } else {
            console.error("No data received from getRecentSnaps");
        }
        // console.log('formatted snapSnips:', snapSnips);
	} catch(error) {
		console.error("An error occurred getting snapSnips:", error);
        // const errorMessage = errorString(error);
        // console.error(errorMessage);
        // return { error: errorMessage };
	}
}
