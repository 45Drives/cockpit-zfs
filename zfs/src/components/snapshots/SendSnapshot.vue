<template>
    <OldModal :isOpen="showSendDataset" @close="showSendDataset = false" :marginTop="'mt-28'" :width="'w-full max-w-2xl'" :minWidth="'min-w-0'" :closeOnBackgroundClick="false">
        <template v-slot:title>
            <legend class="flex justify-center">Send Dataset</legend>
        </template>
        <template v-slot:content>
            <div class="grid grid-cols-2 justify-between">
                <div class="mt-2 col-span-1">
                    <!-- Sending Snapshot: (self) -->
                    <label :for="getIdKey('sending-dataset-name')" class="mt-1 block text-sm font-medium leading-6 text-default">Snapshot To Send:</label>
                    <label :id="getIdKey('sending-dataset-name')" class="mt-1 block text-sm font-base leading-6 text-default" :class="truncateText" :title="sendName">{{sendName}}</label>
                </div>
                <div class="mt-2 col-span-1 justify-self-center">
                    <button id="test-ssh" class="mt-3 btn btn-secondary h-fit" @click="showTestSSHModal()">Test Passwordless SSH</button>
                </div>
                <div class="mt-2 col-span-2">
                    <!-- Receiving Dataset: [User Supplied] -->
                    <label :for="getIdKey('receiving-dataset-name')" class="mt-1 block text-sm font-medium leading-6 text-default">Receiving Dataset:</label>
                    <input @keydown.enter="" @change="doesRecvDatasetExist()" :id="getIdKey('receiving-dataset-name')" type="text" class="input-textlike bg-default mt-1 block w-full py-1.5 px-1.5 text-default" name="receiving-dataset-name" v-model="destinationName" placeholder="Destination Name Here" />
                    <p v-if="invalidConfig" role="alert" class="mt-1 text-sm text-danger">{{ invalidConfigMsg }}</p>
                    <p v-if="invalidDest && invalidDestField === 'dataset'" role="alert" class="mt-1 text-sm text-danger">{{ invalidDestMsg }}</p>
                    <p v-if="invalidConfig" class="mt-1 text-sm text-muted"><i>{{ mostRecentDestSnapMsg }}</i></p>
                    <p v-if="invalidConfig" role="alert" class="mt-1 text-sm text-danger">{{ useForceOverwriteMsg }}</p>
                </div>
                <div class="mt-2 col-span-2">
                    <!-- Receiving Host: (Optional-> If Empty, then Local) -->
                    <label :for="getIdKey('receiving-host-name')" class="mt-1 block text-sm font-medium leading-6 text-default">Receiving Host:</label>
                    <input @keydown.enter="" :id="getIdKey('receiving-host-name')" type="text" class="input-textlike bg-default mt-1 block w-full py-1.5 px-1.5 text-default" name="receiving-host-name" v-model="destinationHost" placeholder="(Leave empty if sending locally.)" />
                    <p v-if="invalidDest && invalidDestField === 'host'" role="alert" class="mt-1 text-sm text-danger">{{ invalidDestMsg }}</p>
                </div>
                <div class="mt-2 col-span-2">
                    <!-- Host User -->
                    <label :for="getIdKey('receiving-host-user')" class="mt-1 block text-sm font-medium leading-6 text-default">Receiving User:</label>
                    <input @keydown.enter="" :id="getIdKey('receiving-host-user')" type="text" class="input-textlike bg-default mt-1 block w-full py-1.5 px-1.5 text-default" name="receiving-host-user" v-model="destinationHostUser" placeholder="Destination Host User" />
                    <p v-if="invalidDest && invalidDestField === 'user'" role="alert" class="mt-1 text-sm text-danger">{{ invalidDestMsg }}</p>
                </div>
                <div class="mt-2 col-span-2">
                    <!-- Receiving Port: [Default -> 22, User Can Change]-->
                    <label :for="getIdKey('receiving-port')" class="mt-1 block text-sm font-medium leading-6 text-default">Receiving Port:</label>
                    <input @keydown.enter="" :id="getIdKey('receiving-port')" type="text" class="input-textlike bg-default mt-1 block w-full py-1.5 px-1.5 text-default" name="receiving-port" v-model="destinationPort" />
                    <p v-if="invalidDest && invalidDestField === 'port'" role="alert" class="mt-1 text-sm text-danger">{{ invalidDestMsg }}</p>
                </div>
                <!-- If Remote Send, have mBuffer size configurable -->
                <div v-if="destinationHost != ''" class="mt-2 grid grid-cols-4 gap-2 col-span-2">
                    <div class="col-span-2 grid grid-cols-2 justify-items-center">
                        <label :for="getIdKey('mbuffer-size')" class="mt-1 text-sm font-medium leading-6 text-default w-full col-span-1">mBuffer Size:</label>
                        <input @keydown.enter="" :id="getIdKey('mbuffer-size')" type="number" class="input-textlike bg-default mt-1 w-full py-1.5 px-1.5 text-default col-span-1" name="mbuffer-size" v-model="mBufferSize" />
                    </div>
                    <div class="col-span-2 grid grid-cols-2 justify-items-center">
                        <label :for="getIdKey('mbuffer-unit')" class="mt-1 text-sm font-medium leading-6 text-default w-full col-span-1">mBuffer Unit:</label>
                        <select :id="getIdKey('mbuffer-unit')" name="mbuffer-unit" class="text-default bg-default mt-1 w-full input-textlike col-span-1" v-model="mBufferUnit">
                            <option value="b">b</option>
                            <option value="k">k</option>
                            <option value="M">M</option>
                            <option value="G">G</option>
                        </select>
                    </div>
                    <p v-if="invalidDest && invalidDestField === 'mbuffer'" role="alert" class="mt-1 text-sm text-danger col-span-4">{{ invalidDestMsg }}</p>
                </div>

                <div class="mt-2 grid grid-flow-col col-span-2">
                    <!-- Send Compressed: [Checkbox -> (-Lce) options] *** Cannot be used if Encrypted -->
                    <label :for="getIdKey('send-compressed-toggle')" class="mt-1 block text-sm font-medium leading-6 text-default col-span-1">
                        Send Compressed:
                        <input :id="getIdKey('send-compressed-toggle')" v-model="sendCompressed" @change="handleCheckboxChange('sendCompressed')" type="checkbox" class="ml-2 w-5 h-5 text-success bg-well border-default rounded focus:ring-green-500 dark:focus:ring-green-600 dark:ring-offset-gray-800 focus:ring-2" />
                    </label>
                    <!-- Send Raw: [Checkbox -> (-w) option] *** If Encrypted, force this mode -->
                    <label :for="getIdKey('send-raw-toggle')" class="mt-1 block text-sm font-medium leading-6 text-default col-span-1">
                        Send Raw:
                        <input :id="getIdKey('send-raw-toggle')" v-model="sendRaw" @change="handleCheckboxChange('sendRaw')" type="checkbox" class="ml-2 w-5 h-5 text-success bg-well border-default rounded focus:ring-green-500 dark:focus:ring-green-600 dark:ring-offset-gray-800 focus:ring-2" />
                    </label>
                    <!-- Force Overwrite: [Checkbox -> (-F) option] -->
                    <label v-if="invalidConfig" :for="getIdKey('force-overwrite-toggle')" class="mt-1 block text-sm font-medium leading-6 text-danger col-span-1">
                        Force Overwrite:
                        <input :id="getIdKey('force-overwrite-toggle')" v-model="forceOverwrite" type="checkbox" class="ml-2 w-5 h-5 text-success bg-well border-default rounded focus:ring-green-500 dark:focus:ring-green-600 dark:ring-offset-gray-800 focus:ring-2" />
                    </label>
                </div>
                <div class="mt-2 col-span-2">
                    <p v-if="invalidFlags" role="alert" class="mt-1 text-sm text-danger">{{ invalidFlagMsg }}</p>
                </div>
            </div>
        </template>
        <template v-slot:footer>
            <div class="button-group-row w-full row-start-2 justify-between mt-2">
                <button id="cancel" class="mt-1 btn btn-danger object-left justify-start h-fit" @click="showSendDataset = false">Cancel</button>

                <div v-if="sending" role="progressbar" :aria-valuenow="Math.round(sendPercentage)" aria-valuemin="0" aria-valuemax="100" aria-label="Snapshot send progress" class="w-full bg-well rounded-full relative h-6 mt-3 overflow-hidden">
                    <div v-if="tracking" class="h-full bg-green-600" :style="{ width: `${sendPercentage.toFixed(2)}%` }"></div>
                    <div class="absolute inset-0 flex items-center justify-center text-s font-medium text-default text-center p-1.5 leading-none">
                        {{ sendPercentage.toFixed(2) }}%
                    </div>
                </div>

                <button v-if="!sending" :disabled="invalidDest || invalidFlags || (invalidConfig && !forceOverwrite)" @click="sendBtn()" :id="getIdKey('send-btn')" name="send-btn" class="mt-1 btn btn-primary object-right justify-end h-fit">Send</button>
                <button disabled v-if="sending && !forceOverwrite" :id="getIdKey('sending-progress')" type="button" class="mt-1 btn btn-danger object-right justify-end h-fit">
                    Sending...
                </button>
                <button disabled v-if="sending && forceOverwrite" :id="getIdKey('overwriting-progress')" type="button" class="mt-1 btn btn-danger object-right justify-end h-fit">
                    Overwriting...
                </button>
            </div>
            <div v-if="showTestSSH">
                <component :is="testSSHComponent" @close="updateShowTestSSH(false)" :idKey="'test-ssh-modal'" :showFlag="showTestSSH" />
            </div>
        </template>
    </OldModal>
</template>
<script setup lang="ts">
import OldModal from '../common/OldModal.vue';
import { ref, Ref, inject, computed, watch } from 'vue';
import { sendSnapshot, doesDatasetExist, formatRecentSnaps, doesDatasetHaveSnaps } from '../../composables/snapshots';
import { convertTimestampToLocal, getRawTimestampFromString, convertRawTimestampToString, convertSizeToBytes } from '../../composables/helpers';
import { loadSnapshotsInDataset } from '../../composables/loadData';
import {ZPool,ZFSFileSystemInfo} from "@45drives/houston-common-lib"
import { pushNotification, Notification } from '@45drives/houston-common-ui';
import { SendingDataset, SendProgress, Snapshot, SnapSnippet } from '../../types';
import { isValidMBufferConfig, isValidSshHost, isValidSshPort, isValidSshUser, isValidZfsDatasetName } from '../../utils/validation';

interface SendSnapshotProps {
    idKey: string;
    snapshot: Snapshot;
    name: string;
}

const props = defineProps<SendSnapshotProps>();
const pools = inject<Ref<ZPool[]>>('pools')!;
const datasets = inject<Ref<ZFSFileSystemInfo[]>>('datasets')!;
const showSendDataset = inject<Ref<boolean>>('show-send-dataset')!;
const sending = inject<Ref<boolean>>('sending')!;
const confirmSend = inject<Ref<boolean>>('confirm-send-snap')!;
const sendName = ref(props.name);
const secondNameIncremental = ref('');
const destinationName = ref('');
const destinationHost = ref('');
const destinationPort = ref('22');
const sendCompressed = ref(false);
const sendRaw = ref(false);
const sendIncremental = ref(false);
const forceOverwrite = ref(false);
const lastCommonSnap = ref();
const mostRecentLocalDestSnap = ref<Snapshot>();
const mostRecentRemoteDestSnap = ref<SnapSnippet>();
const mostRecentDestSnapMsg = ref('');
const invalidConfig = ref(false);
const invalidConfigMsg = ref('');
const useForceOverwriteMsg = ref("Use 'Force Overwrite' to roll back the destination dataset to the most recent snapshot using 'zfs recv -F'.");
const invalidFlags = ref(false);
const invalidFlagMsg = ref('');
const destinationHostUser = ref('');
const datasetCheckResult = ref();
const snapSnips = ref<SnapSnippet[]>([]);
const sendProgressData = ref<SendProgress[]>([]);
const mBufferSize = ref(1);
const mBufferUnit = ref('G');
const truncateText = inject<Ref<string>>('style-truncate-text')!;
const invalidDest = ref(false);
const invalidDestMsg = ref('');
const invalidDestField = ref('');

watch(
    [destinationName, destinationHost, destinationHostUser, destinationPort, mBufferSize, mBufferUnit],
    () => {
        invalidConfig.value = false;
        invalidConfigMsg.value = '';
        mostRecentDestSnapMsg.value = '';
        forceOverwrite.value = false;
        invalidFlags.value = false;
        invalidDest.value = false;
        invalidDestMsg.value = '';
        invalidDestField.value = '';
    }
);

const showTestSSH = ref(false);

const testSSHComponent = ref();
const loadTestSSHComponent = async () => {
	const module = await import('../file-systems/TestSSHModal.vue');
	testSSHComponent.value = module.default;
}

async function showTestSSHModal() {
    await loadTestSSHComponent();
	showTestSSH.value = true;
	// console.log('test ssh modal triggered');
}

const updateShowTestSSH = (newVal) => {
    showTestSSH.value = newVal;
}

const sendingData = ref<SendingDataset>({
    sendName: sendName.value,
    sendIncName: secondNameIncremental.value,
    recvName: destinationName.value,
    recvHost: destinationHost.value,
    recvPort: destinationPort.value,
    sendOpts: {
        compressed: sendCompressed.value,
        raw: sendRaw.value,
        incremental: sendIncremental.value,
        forceOverwrite: forceOverwrite.value,
    },
    recvHostUser: destinationHostUser.value,
    mBufferConfig: {
        size: mBufferSize.value,
        unit: mBufferUnit.value,
    }
});

function handleCheckboxChange(checkbox) {
    // Ensure only one checkbox is selected at a time
    if (checkbox === 'sendCompressed' && sendCompressed.value) {
        sendRaw.value = false;
    } else if (checkbox === 'sendRaw' && sendRaw.value) {
        sendCompressed.value = false;
    }
}

const isSendLocal = computed(() => {
    if (destinationHost.value == "") {
        return true;
    } else {
        return false;
    }
});

function doesRecvDatasetExist() {
    try {
        // Use Array.prototype.some to check if dataset with recvName exists
        return datasets.value.some(dataset => dataset.name === sendingData.value.recvName);
    } catch (error) {
        console.error('Error checking dataset:', error);
        return false; // Return false if an error occurs during the check
    }
}

function isRecvDatasetEncrypted() {
    try {
        // console.log('isDatasetEncrypted:', datasets.value.find(dataset => dataset.name === sendingData.value.recvName)!.encrypted);
        return datasets.value.find(dataset => dataset.name === sendingData.value.recvName)!.encrypted;
    } catch (error) {
        console.error('Error checking dataset:', error);
        return false; // Return false if an error occurs during the check
    }
}

async function doesRemoteDatasetExist() {
    try {
        const res = await doesDatasetExist(sendingData.value);
        return res === true;
    } catch (error) {
        console.error('Error checking dataset', error);
        return false; 
    }
}

async function doesRemoteDatasetHaveSnaps() {
    try {
        const res = await doesDatasetHaveSnaps(sendingData.value);
        return res === true;
    } catch (error) {
        console.error('Error checking dataset', error);
        return false; 
    }
}

function doesPoolExist() {
    try {
        const poolName = sendingData.value.recvName.split("/", 1).shift();
        return pools.value.some(pool => pool.name === poolName);
    } catch (error) {
        console.error('Error checking pool', error);
    }
}

async function setSendData() {
    sendingData.value.sendName = sendName.value;
    invalidDest.value = false;
    invalidDestMsg.value = '';
    invalidDestField.value = '';
    invalidConfig.value = false;
    invalidConfigMsg.value = '';
    mostRecentDestSnapMsg.value = '';
    invalidFlags.value = false;
    invalidFlagMsg.value = '';

    if (!isValidZfsDatasetName(destinationName.value.trim())) {
        invalidDest.value = true;
        invalidDestField.value = 'dataset';
        invalidDestMsg.value = 'Invalid receiving dataset name.';
        return;
    }

    if (!isSendLocal.value) {
        if (!isValidSshHost(destinationHost.value.trim())) {
            invalidDest.value = true;
            invalidDestField.value = 'host';
            invalidDestMsg.value = 'Invalid receiving host.';
            return;
        }
        if (!isValidSshUser(destinationHostUser.value.trim())) {
            invalidDest.value = true;
            invalidDestField.value = 'user';
            invalidDestMsg.value = 'Invalid receiving host user.';
            return;
        }
        if (!isValidSshPort(destinationPort.value || '22')) {
            invalidDest.value = true;
            invalidDestField.value = 'port';
            invalidDestMsg.value = 'Invalid receiving SSH port (must be 1-65535).';
            return;
        }
        if (!isValidMBufferConfig(mBufferSize.value, mBufferUnit.value)) {
            invalidDest.value = true;
            invalidDestField.value = 'mbuffer';
            invalidDestMsg.value = 'Invalid mBuffer configuration.';
            return;
        }
    }

    if (sendCompressed.value && sendRaw.value) {
        invalidFlags.value = true;
        invalidFlagMsg.value = "Cannot have Compressed and Raw selected at the same time.";
    } else {
        invalidConfig.value = false;
        invalidFlags.value = false;

        const sourceDataset = computed(() => {
            const sourceDatasetName = sendName.value.split("@").shift();
            return datasets.value.find(dataset => dataset.name == sourceDatasetName);
        });

        sendingData.value.recvName = destinationName.value.trim();
        sendingData.value.recvHost = destinationHost.value.trim();

        if (destinationPort.value != '22') {
            sendingData.value.recvPort = destinationPort.value.trim();
        } else {
            sendingData.value.recvPort = '22';
        }
       
        if (sourceDataset.value!.encrypted) {
            sendRaw.value = true;
            sendCompressed.value = false;
            sendingData.value.sendOpts.raw = true;
            sendingData.value.sendOpts.compressed = false;
        } else {
            sendingData.value.sendOpts.raw = sendRaw.value;
            sendingData.value.sendOpts.compressed = sendCompressed.value;
        }

        sendingData.value.sendOpts.forceOverwrite = forceOverwrite.value;
        sendingData.value.recvHostUser = destinationHostUser.value.trim();

        if (isSendLocal.value) {
            if (doesRecvDatasetExist()) {
                if (!isRecvDatasetEncrypted()) {
                    lastCommonSnap.value = await checkForLastCommonSnap();
                    // console.log('local lastCommonSnap:', lastCommonSnap.value);
                    if (lastCommonSnap.value !== null && lastCommonSnap.value !== false) {
                        sendIncremental.value = true;
                        sendingData.value.sendOpts.incremental = sendIncremental!.value;
                        sendingData.value.sendIncName! = lastCommonSnap.value.name;
                        invalidConfig.value = false;
                    } else if (lastCommonSnap.value === false) {
                        sendIncremental.value = false;
                        invalidConfig.value = true;
                        invalidConfigMsg.value = "Destination already exists (but has no snapshots).";
                    } else {
                        sendIncremental.value = false;
                        sendingData.value.sendIncName! = "";
                        invalidConfig.value = true;
                        invalidConfigMsg.value = "Destination already exists and has been modified since most recent snapshot.";
                        mostRecentDestSnapMsg.value = `Most recent snapshot: ${mostRecentLocalDestSnap.value?.name ?? 'unknown'}`;
                    }
                } else {
                    sendIncremental.value = false;
                    sendingData.value.sendIncName! = "";
                    invalidConfig.value = true;
                    invalidConfigMsg.value = 'Destination is encrypted.';
                }
            } else {
                if (doesPoolExist()) {
                    sendIncremental.value = false;
                    sendingData.value.sendIncName! = "";
                } else {
                    console.error('Pool does not exist');
                    invalidDest.value = true;
                    invalidDestField.value = 'dataset';
                    invalidDestMsg.value = "Destination pool does not exist.";
                }
            }
        } else {
            datasetCheckResult.value = await doesRemoteDatasetExist();
            if (datasetCheckResult.value) {
                const doesRecvHaveSnaps = await doesRemoteDatasetHaveSnaps();
                // console.log('doesRecvHaveSnaps:', doesRecvHaveSnaps);
                if (doesRecvHaveSnaps) {
                    lastCommonSnap.value = await checkForLastCommonSnap();
                    // console.log('remote lastCommonSnap:', lastCommonSnap.value);
                    if (lastCommonSnap.value !== null && lastCommonSnap.value !== false) {
                        sendIncremental.value = true;
                        sendingData.value.sendOpts.incremental = sendIncremental!.value;
                        sendingData.value.sendIncName! = lastCommonSnap.value.name;
                        invalidConfig.value = false;
                    } else if (lastCommonSnap.value === false) {
                        sendIncremental.value = false;
                        invalidConfig.value = true;
                        invalidConfigMsg.value = "Remote destination already exists (but has no snapshots).";
                    } else {
                        sendIncremental.value = false;
                        sendingData.value.sendIncName! = "";
                        invalidConfig.value = true;
                        invalidConfigMsg.value = "Remote destination already exists and has been modified since most recent snapshot.";
                        mostRecentDestSnapMsg.value = `Most recent remote snapshot: ${mostRecentRemoteDestSnap.value?.name ?? 'unknown'}`;
                    }
                } else {
                    sendIncremental.value = false;
                    sendingData.value.sendIncName! = "";
                    invalidConfig.value = true;
                    invalidConfigMsg.value = "Remote destination already exists.";
                }
            } else {
                sendIncremental.value = false;
                sendingData.value.sendIncName! = "";
            }
            sendingData.value.mBufferConfig!.size = mBufferSize.value;
            sendingData.value.mBufferConfig!.unit = mBufferUnit.value;
        }
    }
}

// The injected snapshot list is not populated in every view, so load the datasets involved directly.
async function loadDatasetSnapsNewestFirst(datasetName: string): Promise<Snapshot[]> {
    const loaded = ref<Snapshot[]>([]);
    if (await loadSnapshotsInDataset(loaded, datasetName, undefined, undefined) === false) {
        throw new Error(`Failed to discover snapshots for ${datasetName}.`);
    }
    return loaded.value
        .filter(snapshot => snapshot.dataset == datasetName)
        .sort((a, b) => Number(b.creationTimestamp) - Number(a.creationTimestamp));
}

async function checkForLastCommonSnap() {
    try {
        const sourceDataset = sendName.value.split("@").shift()!;
        const sourceDatasetSnaps = await loadDatasetSnapsNewestFirst(sourceDataset);
        const sourceSnap = sourceDatasetSnaps.find(snap => snap.name == sendName.value);
        if (!sourceSnap) {
            throw new Error(`Snapshot ${sendName.value} was not found.`);
        }

        if (isSendLocal.value) {
            const destinationDatasetSnaps = await loadDatasetSnapsNewestFirst(destinationName.value.trim());

            if (destinationDatasetSnaps.length === 0) {
                console.log('No destination dataset snapshots found.');
                return false;
            }

            return compareLocalTimestamp(destinationDatasetSnaps, sourceDatasetSnaps, sourceSnap);
        } else {
            await formatRecentSnaps(sendingData.value, snapSnips.value);

            // Check if snapSnips is empty (assuming it corresponds to destinationDatasetSnaps in this context)
            if (snapSnips.value.length === 0) {
                // Handle the case where no destinationDatasetSnaps exist
                console.log('No destination dataset snapshots found.');
                return false; // Or return a default value, throw an error, etc.
            }

            return await compareRemoteTimestamp(snapSnips.value, sourceDatasetSnaps, sourceSnap);
        }
    } catch (error) {
        console.error('Error checking snapshot', error);
        throw error;
    }
}


function compareLocalTimestamp(destinationDatasetSnaps : Snapshot[], sourceDatasetSnaps : Snapshot[], sourceSendSnap : Snapshot) {
    mostRecentLocalDestSnap.value = destinationDatasetSnaps[0];
    // console.log('local mostRecentLocalDestSnap:', mostRecentLocalDestSnap.value);

    if (mostRecentLocalDestSnap.value.creationTimestamp) {
        // console.log('local sourceSendSnap.creationTimestamp:', sourceSendSnap.creationTimestamp);
        if (sourceSendSnap.creationTimestamp) {
            if (Number(mostRecentLocalDestSnap.value.creationTimestamp) < Number(sourceSendSnap.creationTimestamp)) {
                const sourceSnapMatch = computed(() => {
                    return sourceDatasetSnaps.find(snap => snap.guid == mostRecentLocalDestSnap.value!.guid);
                });
                // console.log('local sourceSnapMatch:', sourceSnapMatch.value);
                return sourceSnapMatch.value;
                
            } else if (mostRecentLocalDestSnap.value.guid == sourceSendSnap.guid) {
                // console.log('sendSnap is the same as mostRecentDestSnap');
                return null;
            } else {
                console.log('invalid local lastCommonSnap match');
                return null;
            }
        }
    } else {
        console.log('no snaps to match');
        return null;
    }
  
}

async function compareRemoteTimestamp(snapSnips : SnapSnippet[], sourceDatasetSnaps : Snapshot[], sourceSendSnap : Snapshot) {
    // console.log('snapSnips', snapSnips);
    console.log('snapSnips length', snapSnips.length);
    if (snapSnips[0]) {
        mostRecentRemoteDestSnap.value = snapSnips[0];
        // console.log('remote mostRecentRemoteDestSnap:', mostRecentRemoteDestSnap.value);

        // console.log('mostRecentRemoteDestSnap.value.creation', Number(getRawTimestampFromString(mostRecentRemoteDestSnap.value.creation)));
        // console.log('sourceSendSnap.creationTimestamp', Number(getRawTimestampFromString(convertTimestampToLocal(convertRawTimestampToString(sourceSendSnap.creationTimestamp)))));

        if (mostRecentRemoteDestSnap.value.guid == sourceSendSnap.guid) {
            // console.log('sendSnap is the same as mostRecentDestSnap');
            return null;
        } else {
            // console.log('comparing snap timestamps:', Number(getRawTimestampFromString(mostRecentRemoteDestSnap.value.creation)) < Number(getRawTimestampFromString(convertTimestampToLocal(convertRawTimestampToString(sourceSendSnap.creationTimestamp)))));
            if (Number(getRawTimestampFromString(mostRecentRemoteDestSnap.value.creation)) < Number(getRawTimestampFromString(convertTimestampToLocal(convertRawTimestampToString(sourceSendSnap.creationTimestamp))))) {
                const sourceSnapMatch = computed(() => {
                    const source = sourceDatasetSnaps.find(snap => snap.guid == mostRecentRemoteDestSnap.value!.guid);
                    // console.log('source', source);
                    return source; 
                });
                // console.log('remote sourceSnapMatch:', sourceSnapMatch.value);
                
                if (sourceSnapMatch.value == undefined) {
                    return null;
                } else {
                    return sourceSnapMatch.value;
                }

            } else {
                console.log('invalid remote lastCommonSnap match');
                return null;
            }
        }
    } else {
        console.log('No snap snips to compare');
        return null;
    }
}

async function sendBtn() {
    try {
        await setSendData();
        // console.log('Sending data:', sendingData.value);

        // Check for invalid configurations
        if (invalidDest.value || invalidFlags.value) {
            confirmSend.value = false;
            return;
        }
        if (invalidConfig.value) {
            if (forceOverwrite.value) {
                // Force overwrite case
                await handleSendWithOverwrite();
            } else {
                confirmSend.value = false;
                return;
            }
        } else {
            // Valid configuration, send snapshot
            await handleSend();
        }

    } catch (error: any) {
        console.error("Error occurred during snapshot send:", error);
        pushNotification(new Notification(            'Failed Snapshot Send',
            `Failed to send snapshot ${props.snapshot!.name} to ${sendingData.value.recvName}: ${error.message}`,
            'error', 5000));
    }
}


// Helper function to handle normal send
async function handleSend() {
    sending.value = true;
    try {
        const result: any = await sendAndReadProgress(sendingData.value, sendProgressData.value);
        if (result && typeof result === 'object' && result.error) {
            pushNotification(new Notification('Failed Snapshot Send',
                `Failed to send snapshot ${props.snapshot!.name} to ${sendingData.value.recvName}: ${result.error}`,
                'error', 5000));
            return;
        }
        pushNotification(new Notification('Snapshot Sent',
            `Sent snapshot ${props.snapshot!.name} to ${sendingData.value.recvName}.`,
            'success', 5000));

        confirmSend.value = true;
        showSendDataset.value = false;
    } finally {
        sending.value = false;
        tracking.value = false;
    }
}

// Helper function to handle send with overwrite
async function handleSendWithOverwrite() {
    sending.value = true;
    try {
        invalidConfig.value = false;
        const result: any = await sendAndReadProgress(sendingData.value, sendProgressData.value);
        if (result && typeof result === 'object' && result.error) {
            pushNotification(new Notification('Failed Snapshot Send',
                `Failed to send snapshot ${props.snapshot!.name} to ${sendingData.value.recvName}: ${result.error}`,
                'error', 5000));
            return;
        }
        pushNotification(new Notification('Snapshot Sent',
            `Sent snapshot ${props.snapshot!.name} to ${sendingData.value.recvName} with overwrite.`,
            'success', 5000));

        confirmSend.value = true;
        showSendDataset.value = false;
    } finally {
        sending.value = false;
        tracking.value = false;
    }
}

const totalSendSize = ref(0);
const sendProgressAmount = ref(0);
const tracking = ref(false);

function getTotalSendSize(contentTotal) {
    return (convertSizeToBytes(contentTotal));
}

function getSendProgress(contentProgress) {
    return (convertSizeToBytes(contentProgress));
}

const sendPercentage = computed(() => {
    if (!tracking.value || totalSendSize.value <= 0) {
        return 0;
    } else {
        return Math.min(100, (sendProgressAmount.value / totalSendSize.value) * 100);
    }
});

async function sendAndReadProgress(sendingData : SendingDataset, sendProgress : SendProgress[]) {
    try {
        totalSendSize.value = 0;
        sendProgressAmount.value = 0;
        const snapshotResult = await sendSnapshot(sendingData, (content) => {
            if (!content) return;
            tracking.value = true;
            sendProgress.push(content);
            if (content.totalSize) {
                totalSendSize.value = getTotalSendSize(content.totalSize) || 0;
            }
            if (content.sent) {
                sendProgressAmount.value = getSendProgress(content.sent) || 0;
            }
        });
        return snapshotResult;
    } catch (error: any) {
        console.error("An error occurred in sendAndReadProgress:", error);
        return { error: error?.message || String(error) };
    }
}

const getIdKey = (name: string) => `${props.idKey}-${name}`;
</script>