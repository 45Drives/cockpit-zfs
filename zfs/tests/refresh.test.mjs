import assert from 'node:assert/strict';
import test from 'node:test';
import { stripTypeScriptTypes } from 'node:module';
import { loadFunction, sourceFor } from './source-loader.mjs';

const formatSnapshotCreation = loadFunction('composables/helpers.ts', 'formatSnapshotCreation');

test('snapshot epochs use local time with an explicit offset, including DST and midnight', () => {
    const previousTimezone = process.env.TZ;
    try {
        process.env.TZ = 'UTC';
        assert.equal(formatSnapshotCreation('0'), '1970-01-01 00:00:00 GMT');
        process.env.TZ = 'America/New_York';
        assert.equal(formatSnapshotCreation(Date.parse('2026-10-06T20:00:25Z') / 1000), '2026-10-06 16:00:25 GMT-4');
        assert.equal(formatSnapshotCreation(Date.parse('2026-01-06T20:00:25Z') / 1000), '2026-01-06 15:00:25 GMT-5');
        assert.equal(formatSnapshotCreation(Date.parse('2026-10-06T04:00:00Z') / 1000), '2026-10-06 00:00:00 GMT-4');
        for (const invalid of [null, undefined, '', ' ', 'None', '2026-10-06 20:00:25', NaN, Infinity, 1e20, true, false, [], {}, Symbol('invalid')]) {
            assert.equal(formatSnapshotCreation(invalid), '-');
        }
    } finally {
        if (previousTimezone === undefined) delete process.env.TZ;
        else process.env.TZ = previousTimezone;
    }
});

test('snapshot epochs preserve fractional-hour local offsets without locale formatting', () => {
    const previousTimezone = process.env.TZ;
    const format = loadFunction('composables/helpers.ts', 'formatSnapshotCreation', {
        Intl: { DateTimeFormat() { throw new Error('Locale formatting must not determine snapshot output'); } },
    });
    try {
        const epoch = Date.parse('2026-01-06T20:00:25Z') / 1000;
        for (const [timezone, expected] of [
            ['Asia/Kolkata', '2026-01-07 01:30:25 GMT+5:30'],
            ['Asia/Kathmandu', '2026-01-07 01:45:25 GMT+5:45'],
            ['America/St_Johns', '2026-01-06 16:30:25 GMT-3:30'],
        ]) {
            process.env.TZ = timezone;
            assert.equal(format(epoch), expected);
        }
    } finally {
        if (previousTimezone === undefined) delete process.env.TZ;
        else process.env.TZ = previousTimezone;
    }
});

test('all snapshot loaders format the numeric creation epoch, never backend date strings', async () => {
    const epoch = String(Date.parse('2026-10-06T20:00:25Z') / 1000);
    const snapshot = {
        name: 'tank/data@scheduler-2026.10.06-20.00.24', snapshot_name: 'scheduler-2026.10.06-20.00.24',
        properties: {
            guid: { value: '123' }, creation: { rawvalue: epoch, parsed: 'ambiguous backend date', value: 'another date' },
            clones: { parsed: [] }, referenced: {}, used: {},
        },
    };
    const fetch = async () => ({ 'tank/data': [snapshot] });
    for (const name of ['loadSnapshots', 'loadSnapshotsInPool', 'loadSnapshotsInDataset']) {
        const load = loadFunction('composables/loadData.ts', name, {
            getSnapshots: fetch, getSnapshotsOfPool: fetch, getSnapshotsOfDataset: fetch, formatSnapshotCreation,
            console: { log() {}, error(error) { throw error; } },
        });
        const snapshots = { value: [] };
        await load(snapshots, 'tank/data', null, null);
        assert.equal(snapshots.value[0].properties.creation.parsed, formatSnapshotCreation(epoch));
        assert.equal(snapshots.value[0].creationTimestamp, epoch);
        assert.equal(snapshots.value[0].name, snapshot.name);
    }
    assert.equal(snapshot.properties.creation.parsed, 'ambiguous backend date');
});

test('creation-date snapshot renaming uses the epoch from every loader on mount and retry', async () => {
    const epoch = '1791316825';
    const stamp = '2026.10.06-16.00.25';
    const rawSnapshot = {
        name: 'tank/data@original', snapshot_name: 'original', dataset: 'tank/data', pool: 'tank',
        properties: {
            guid: { value: '123' }, creation: { rawvalue: epoch, value: 'host date' },
            clones: { parsed: [] }, referenced: {}, used: {},
        },
    };
    const source = sourceFor('components/snapshots/RenameSnapshot.vue');
    const setup = stripTypeScriptTypes(source.slice(source.indexOf('const parentFS ='), source.indexOf('const getIdKey =')));
    const logger = { log() {}, error() {} };
    for (const loader of ['loadSnapshots', 'loadSnapshotsInPool', 'loadSnapshotsInDataset']) {
        const fetch = async () => ({ 'tank/data': [rawSnapshot] });
        const load = loadFunction('composables/loadData.ts', loader, {
            getSnapshots: fetch, getSnapshotsOfPool: fetch, getSnapshotsOfDataset: fetch,
            formatSnapshotCreation, console: logger,
        });
        const snapshots = { value: [] };
        assert.equal(await load(snapshots, 'tank', null, null), true);
        for (const retry of [false, true]) {
            const dateCommands = [];
            const renameCalls = [];
            let mounted;
            const deps = {
                ref: value => ({ value }), props: { snapshot: snapshots.value[0] }, snapshots,
                renaming: { value: false }, confirmRename: { value: false },
                showRenameSnapModal: { value: true }, nameFeedback: { value: '' },
                onMounted: callback => { mounted = callback; },
                getHostSnapshotTimestamp: loadFunction('composables/snapshots.ts', 'getHostSnapshotTimestamp', {
                    useSpawn: argv => {
                        dateCommands.push(argv);
                        return { promise: async () => ({ stdout: retry && dateCommands.length === 1 ? '' : stamp }) };
                    },
                    console: logger,
                }),
                renameSnapshot: async (...args) => { renameCalls.push(args); return ''; },
                pushNotification() {}, Notification: class {}, console: logger,
            };
            const modal = new Function(...Object.keys(deps), `${setup}\nreturn { renameBtn, creationDate, creationDateName };`)(...Object.values(deps));
            await mounted();
            assert.equal(modal.creationDateName.value, retry ? '' : stamp, loader);
            modal.creationDate.value = true;
            await modal.renameBtn();
            assert.equal(dateCommands.length, retry ? 2 : 1, loader);
            for (const command of dateCommands) {
                assert.deepEqual(command, ['date', '-d', `@${epoch}`, '+%Y.%m.%d-%H.%M.%S']);
            }
            assert.deepEqual(renameCalls, [['tank/data@original', stamp, false]], loader);
            assert.equal(deps.nameFeedback.value, '');
            assert.equal(deps.confirmRename.value, true);
        }
    }
});

function refreshFixture(loader) {
    const ref = value => ({ value });
    const ctx = {
        poolData: ref([{ name: 'old' }]), diskData: ref([]), filesystemData: ref([]),
        disksLoaded: ref(true), poolsLoaded: ref(true), fileSystemsLoaded: ref(true),
        scanObjectGroup: ref({}), poolDiskStats: ref({}), scanActivities: ref(new Map()), trimActivities: ref(new Map()),
    };
    const useRefresh = loadFunction('composables/useRefreshAllData.ts', 'useRefreshAllData', {
        ref, loadDisksThenPools: loader, loadDatasets: async () => {},
        loadScanObjectGroup: async () => {}, loadDiskStats: async () => {},
        loadScanActivities: async () => {}, loadTrimActivities: async () => {},
    });
    return { ctx, useRefresh };
}

test('concurrent refresh calls share one load and swap a coherent inventory', async () => {
    let resolve;
    let calls = 0;
    const pending = new Promise(done => { resolve = done; });
    const { ctx, useRefresh } = refreshFixture(async (disks, pools) => {
        calls++;
        await pending;
        disks.value = [{ name: 'nvme0n1' }];
        pools.value = [{ name: 'new' }];
    });
    const state = useRefresh(ctx);
    const first = state.refreshAllData();
    const second = state.refreshAllData();
    assert.equal(first, second);
    assert.equal(state.isRefreshing.value, true);
    resolve();
    await first;
    assert.equal(calls, 1);
    assert.equal(ctx.poolData.value[0].name, 'new');
    assert.equal(ctx.diskData.value[0].name, 'nvme0n1');
    assert.equal(state.isRefreshing.value, false);
});

test('failed refresh preserves inventory, resets flags, and allows a retry without unhandled rejection', async () => {
    let calls = 0;
    const { ctx, useRefresh } = refreshFixture(async (disks, pools) => {
        calls++;
        if (calls === 1) throw new Error('inventory unavailable');
        pools.value = [{ name: 'recovered' }];
    });
    const state = useRefresh(ctx);
    await assert.rejects(state.refreshAllData(), /inventory unavailable/);
    await new Promise(resolve => setImmediate(resolve));
    assert.equal(ctx.poolData.value[0].name, 'old');
    assert.equal(state.isRefreshing.value, false);
    assert.ok(ctx.disksLoaded.value && ctx.poolsLoaded.value && ctx.fileSystemsLoaded.value);
    await state.refreshAllData();
    assert.equal(ctx.poolData.value[0].name, 'recovered');
});

test('successful empty discovery clears the last pool and stale statistics by default', async () => {
    const { ctx, useRefresh } = refreshFixture(async () => {});
    ctx.scanObjectGroup.value = { old: {} };
    ctx.poolDiskStats.value = { old: [] };
    await useRefresh(ctx).refreshAllData();
    assert.deepEqual(ctx.poolData.value, []);
    assert.deepEqual(ctx.scanObjectGroup.value, {});
    assert.deepEqual(ctx.poolDiskStats.value, {});
});

test('explicit discovery failure preserves the entire previous inventory', async () => {
    const { ctx, useRefresh } = refreshFixture(async () => false);
    const previous = ctx.poolData.value;
    await assert.rejects(useRefresh(ctx).refreshAllData(), /previous inventory was retained/);
    assert.equal(ctx.poolData.value, previous);
});

test('dataset CLI error envelopes reject refresh-all without replacing any inventory', async () => {
    const sanitizeRawJson = loadFunction('utils/json.ts', 'sanitizeRawJson');
    const safeParse = loadFunction('utils/json.ts', 'safeParse', { sanitizeRawJson });
    const unpackArray = loadFunction('utils/json.ts', 'unpackArray', { safeParse });
    const loadDatasets = loadFunction('composables/loadData.ts', 'loadDatasets', {
        getDatasets: async () => '{"error":"permission denied"}', unpackArray,
        console: { error() {} },
    });
    const { ctx } = refreshFixture(async () => true);
    ctx.filesystemData.value = [{ name: 'tank/data' }];
    const previous = [ctx.diskData.value, ctx.poolData.value, ctx.filesystemData.value];
    const useRefresh = loadFunction('composables/useRefreshAllData.ts', 'useRefreshAllData', {
        ref: value => ({ value }), loadDisksThenPools: async () => true, loadDatasets,
    });
    const state = useRefresh(ctx);
    await assert.rejects(state.refreshAllData(), /Dataset discovery failed; previous inventory was retained/);
    assert.deepEqual([ctx.diskData.value, ctx.poolData.value, ctx.filesystemData.value], previous);
    assert.equal(ctx.filesystemData.value, previous[2]);
    assert.equal(state.isRefreshing.value, false);
});

test('filesystem page keeps its inventory when a dataset refresh fails', async () => {
    const previousFileSystems = [{ name: 'tank/data' }];
    const previousView = [{ name: 'tank/data' }];
    const fileSystems = { value: previousFileSystems };
    const allDatasets = { value: previousView };
    const allDatasetsLoaded = { value: true };
    const notifications = [];
    const refresh = loadFunction('components/file-systems/FileSystemList.vue', 'refreshData', {
        ref: value => ({ value }), fileSystems, allDatasets, allDatasetsLoaded,
        loadDatasets: async () => false, pools: { value: [] }, snapshots: { value: [] },
        loadSnapshots: async () => true, populateDatasetList: async () => {
            throw new Error('must not rebuild from failed discovery');
        },
        pushNotification: notification => notifications.push(notification),
        Notification: class { constructor(...args) { this.args = args; } },
    });
    await refresh();
    assert.equal(fileSystems.value, previousFileSystems);
    assert.equal(allDatasets.value, previousView);
    assert.equal(allDatasetsLoaded.value, true);
    assert.equal(notifications[0].args[2], 'error');
});

test('snapshot list refresh reports failures, retains results, and recovers to a real empty state', async () => {
    for (const item of ['pool', 'filesystem']) {
        let response = { error: 'permission denied' };
        const previous = [{ name: 'tank/data@existing' }];
        const snapshots = { value: previous };
        const snapshotsInFilesystem = { value: previous };
        const snapshotNotFound = { value: false };
        const snapshotsInDatasetLoaded = { value: true };
        const snapshotLoadFailed = { value: false };
        const snapshotsInPoolLoading = { value: false };
        const notifications = [];
        const logger = { log() {}, error() {} };
        const dependencies = {
            getSnapshotsOfPool: async () => response, getSnapshotsOfDataset: async () => response,
            console: logger,
        };
        const refresh = loadFunction('components/snapshots/SnapshotsList.vue', 'refreshSnaps', {
            props: { item, pool: { name: 'tank' }, filesystem: { name: 'tank/data' } },
            snapshots, snapshotsInFilesystem, snapshotNotFound, snapshotsInDatasetLoaded,
            snapshotLoadFailed, snapshotsInPoolLoading, console: logger, setTimeout: done => done(),
            loadSnapshotsInPool: loadFunction('composables/loadData.ts', 'loadSnapshotsInPool', dependencies),
            loadSnapshotsInDataset: loadFunction('composables/loadData.ts', 'loadSnapshotsInDataset', dependencies),
            pushNotification: notification => notifications.push(notification),
            Notification: class { constructor(...args) { this.args = args; } },
        });
        await refresh();
        assert.equal(snapshotLoadFailed.value, true);
        assert.equal(snapshotsInPoolLoading.value, false);
        assert.equal(snapshots.value, previous);
        assert.equal(snapshotsInFilesystem.value, previous);
        assert.equal(snapshotNotFound.value, false);
        assert.equal(notifications[0].args[2], 'error');
        response = {};
        await refresh();
        assert.equal(snapshotLoadFailed.value, false);
        assert.equal(notifications.length, 1);
        assert.deepEqual(item === 'pool' ? snapshots.value : snapshotsInFilesystem.value, []);
        if (item === 'filesystem') {
            assert.equal(snapshotNotFound.value, true);
            assert.equal(snapshotsInDatasetLoaded.value, false);
        }
    }
});

test('failed pool discovery never displays cached snapshots belonging to another pool', async () => {
    const source = sourceFor('components/snapshots/SnapshotsList.vue');
    const computedSource = stripTypeScriptTypes(source.slice(
        source.indexOf('const sortedSnapshots ='),
        source.indexOf('const sortedSnapshotsInFilesystem ='),
    ));
    const foreign = { name: 'tank/data@foreign', pool: 'tank', creationTimestamp: '1' };
    const current = { name: 'backup/data@current', pool: 'backup', creationTimestamp: '2' };
    const similar = { name: 'backup-old/data@other', pool: 'backup-old', creationTimestamp: '3' };
    const props = { item: 'pool', pool: { name: 'tank' } };
    const snapshots = { value: [foreign] };
    const sortColumn = { value: 'creation' };
    const sortDirection = { value: 'asc' };
    const getSortValue = loadFunction('components/snapshots/SnapshotsList.vue', 'getSortValue');
    const sortList = loadFunction('components/snapshots/SnapshotsList.vue', 'sortList', {
        sortColumn, sortDirection, getSortValue,
    });
    const deps = {
        snapshots, props, sortList, computed: getter => ({ get value() { return getter(); } }),
    };
    const displayed = new Function(...Object.keys(deps), `${computedSource}\nreturn sortedSnapshots;`)(...Object.values(deps));
    const snapshotLoadFailed = { value: false };
    const refresh = loadFunction('components/snapshots/SnapshotsList.vue', 'refreshSnaps', {
        props, snapshots, snapshotLoadFailed, snapshotsInPoolLoading: { value: false },
        snapshotNotFound: { value: false }, loadSnapshotsInPool: async () => false,
        console: { log() {}, error() {} }, setTimeout: done => done(),
        pushNotification() {}, Notification: class {},
    });
    assert.deepEqual(displayed.value, [foreign]);
    props.pool = { name: 'backup' };
    await refresh();
    assert.equal(snapshotLoadFailed.value, true);
    assert.deepEqual(displayed.value, []);
    assert.deepEqual(snapshots.value, [foreign]);

    snapshots.value = [similar, current, foreign];
    await refresh();
    assert.deepEqual(displayed.value, [current]);
    assert.deepEqual(snapshots.value, [similar, current, foreign]);
    props.pool = { name: 'tank' };
    assert.deepEqual(displayed.value, [foreign]);
});

test('snapshot replication discovery failure cannot become an empty destination inventory', async () => {
    const load = loadFunction('components/snapshots/SendSnapshot.vue', 'loadDatasetSnapsNewestFirst', {
        ref: value => ({ value }), loadSnapshotsInDataset: async () => false,
    });
    await assert.rejects(load('backup/data'), /Failed to discover snapshots for backup\/data/);
});
