import { beforeEach, describe, expect, it, vi } from 'vitest';

const { useSpawn } = vi.hoisted(() => ({ useSpawn: vi.fn() }));

vi.mock('@45drives/houston-common-lib', () => ({
    legacy: {
        useSpawn,
        errorString: (error: { stderr?: string; message?: string }) => error.stderr ?? error.message,
    },
}));

vi.mock('./helpers', () => ({
    convertTimestampToLocal: vi.fn(),
    convertTimestampFormat: vi.fn(),
}));

import { destroySnapshotsBulk } from './snapshots';

describe('destroySnapshotsBulk', () => {
    beforeEach(() => {
        useSpawn.mockReset();
        useSpawn.mockImplementation(() => ({ promise: async () => ({}) }));
    });

    it('destroys only the selected snapshots, grouped by dataset', async () => {
        const selected = ['tank/data@z', 'tank/data@a', 'tank/other@one'];

        const result = await destroySnapshotsBulk(selected);

        expect(useSpawn.mock.calls.map(([argv]) => argv)).toEqual([
            ['zfs', 'destroy', '--', 'tank/data@z,a'],
            ['zfs', 'destroy', '--', 'tank/other@one'],
        ]);
        expect(result).toEqual({ succeeded: selected, failed: [], cancelled: false });
    });

    it('rejects invalid names instead of passing them to a shell or ZFS', async () => {
        const invalid = "tank/data@bad' ; touch /tmp/not-allowed";
        const result = await destroySnapshotsBulk([invalid, '-pool@snap', 'tank/data@ok']);

        expect(useSpawn).toHaveBeenCalledOnce();
        expect(useSpawn).toHaveBeenCalledWith(['zfs', 'destroy', '--', 'tank/data@ok']);
        expect(result.succeeded).toEqual(['tank/data@ok']);
        expect(result.failed).toEqual([
            { snapshot: invalid, error: `Invalid snapshot name: ${invalid}` },
            { snapshot: '-pool@snap', error: 'Invalid snapshot name: -pool@snap' },
        ]);
    });

    it('reports individual failures when a batch cannot be destroyed', async () => {
        useSpawn.mockImplementation((argv: string[]) => ({
            promise: async () => {
                if (argv[3].includes(',') || argv[3].endsWith('@held')) {
                    throw { stderr: 'snapshot is held' };
                }
                return {};
            },
        }));

        const progress = vi.fn();
        const result = await destroySnapshotsBulk(['tank/data@ok', 'tank/data@held'], progress);

        expect(useSpawn.mock.calls.map(([argv]) => argv)).toEqual([
            ['zfs', 'destroy', '--', 'tank/data@ok,held'],
            ['zfs', 'destroy', '--', 'tank/data@ok'],
            ['zfs', 'destroy', '--', 'tank/data@held'],
        ]);
        expect(result).toEqual({
            succeeded: ['tank/data@ok'],
            failed: [{ snapshot: 'tank/data@held', error: 'snapshot is held' }],
            cancelled: false,
        });
        expect(progress).toHaveBeenLastCalledWith(2, 2, null);
    });

    it('stops before starting the next batch when cancellation is requested', async () => {
        const selected = Array.from({ length: 101 }, (_, index) => `tank/data@snap${index}`);
        const cancel = { value: false };
        useSpawn.mockImplementation(() => ({
            promise: async () => {
                cancel.value = true;
                return {};
            },
        }));

        const result = await destroySnapshotsBulk(selected, undefined, cancel);

        expect(useSpawn).toHaveBeenCalledOnce();
        expect(result.succeeded).toEqual(selected.slice(0, 100));
        expect(result.failed).toEqual([]);
        expect(result.cancelled).toBe(true);
    });

    it('does not start a batch when already cancelled', async () => {
        const result = await destroySnapshotsBulk(['tank/data@one'], undefined, { value: true });

        expect(useSpawn).not.toHaveBeenCalled();
        expect(result).toEqual({ succeeded: [], failed: [], cancelled: true });
    });
});
