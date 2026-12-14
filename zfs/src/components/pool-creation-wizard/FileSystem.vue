<template>
	<!-- POOL CONFIG FILE SYSTEM CREATION -->
	<div v-if="isStandalone == false">
		<div v-if="poolConfig.createFileSystem">
			<!-- Name of Parent File System (Text) -->
			<div>
				<label :for="getIdKey('parent-filesystem')"
					class="block text-sm font-medium leading-6 text-default">Parent File System</label>
				<select :id="getIdKey('parent-filesystem')" disabled v-model="fileSystemConfig.parentFS"
					name="parent-filesystem" class="mt-1 block w-full input-textlike bg-default text-default">
					<option :value="parentFileSystem" class="text-default">{{ parentFileSystem }}</option>
				</select>
			</div>

			<!-- Name of File System (Text) -->
			<div>
				<label :for="getIdKey('filesystem-name')"
					class="mt-1 block text-sm font-medium leading-6 text-default">Name</label>
				<input @keydown.enter="fsCreateBtn(fileSystemConfig)" :id="getIdKey('filesystem-name')" type="text"
					name="file-system-name" v-model="fileSystemConfig.name"
					class="mt-1 block w-full input-textlike bg-default text-default" placeholder="File System Name" />
				<p class="text-danger" role="alert" v-if="nameFeedback">{{ nameFeedback }}</p>
			</div>

			<!-- Encryption (Toggle) -> Reveals extra fields-->
			<div>
				<label :for="getIdKey('encryption')"
					class="mt-1 block text-sm font-medium leading-6 text-default">Encryption</label>
				<Switch :id="getIdKey('encryption')" v-model="fileSystemConfig.encrypted"
					:disabled="certifiedFipsProfile"
					:title="certifiedFipsProfile ? certifiedEncryptionMessage : undefined"
					:class="[fileSystemConfig.encrypted ? 'bg-primary' : 'bg-accent', certifiedFipsProfile ? 'cursor-not-allowed opacity-50' : 'cursor-pointer', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
					<span class="sr-only">Use setting</span>
					<span
						:class="[fileSystemConfig.encrypted ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
						<span
							:class="[fileSystemConfig.encrypted ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
							aria-hidden="true">
							<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
								<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor" stroke-width="2"
									stroke-linecap="round" stroke-linejoin="round" />
							</svg>
						</span>
						<span
							:class="[fileSystemConfig.encrypted ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
							aria-hidden="true">
							<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
								<path
									d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
							</svg>
						</span>
					</span>
				</Switch>
			</div>

			<div v-if="fileSystemConfig.encrypted">
				<!-- Key Source selector (only when KMS is available) -->
				<div v-if="kmsAvailable" class="my-2">
					<label class="block text-sm font-medium leading-6 text-default">Key Source</label>
					<div class="mt-1 flex gap-2">
						<button
							@click="keySource = 'passphrase'"
							:class="[keySource === 'passphrase' ? 'btn btn-primary' : 'btn btn-secondary', 'text-sm flex-1']">
							Passphrase
						</button>
						<button
							@click="keySource = 'kms'"
							:class="[keySource === 'kms' ? 'btn btn-primary' : 'btn btn-secondary', 'text-sm flex-1']">
							🔑 KMS Key Policy
						</button>
					</div>
				</div>

				<!-- KMS Policy selector -->
				<div v-if="keySource === 'kms' && kmsAvailable" class="my-2">
					<label class="block text-sm font-medium leading-6 text-default">Key Policy</label>
					<select v-model="selectedPolicyId" class="mt-1 block w-full input-textlike bg-default">
						<option value="" disabled>Select a key policy...</option>
						<option v-for="p in controlPlane.policies.value" :key="p.id" :value="p.id">
							{{ p.name }} ({{ p.algorithm }})
						</option>
					</select>
					<p class="text-xs text-muted mt-1">
						The dataset will be encrypted with a KMS-generated key managed by this policy.
						Cipher will be AES-256-GCM.
					</p>
				</div>

				<!-- Passphrase (Text) -->
				<div v-if="keySource === 'passphrase'" class="w-full">
					<div class="justify-between text-center items-center grid grid-cols-3 my-2">
						<div class="col-span-2 grid grid-cols-3 justify-between gap-4 text-left items-center">
							<div class="col-span-1 flex flex-row items-center">
								<label :for="getIdKey('passphrase')"
									class="mt-1 block text-sm font-medium leading-6 text-default">Passphrase</label>
								<span title="Passphrase requires at least 8 characters.">
									<InformationCircleIcon class="ml-2 mt-1 h-6 text-muted" />
								</span>
							</div>
							<input v-if="showPassword == false" :id="getIdKey('passphrase-hidden')" type="password"
								v-model="passphrase" name="passphrase"
								class="col-span-2 mt-1 block w-full input-textlike bg-default"
								placeholder="Passphrase" />
							<input v-if="showPassword == true" :id="getIdKey('passphrase-shown')" type="text"
								v-model="passphrase" name="passphrase"
								class="col-span-2 mt-1 block w-full input-textlike bg-default"
								placeholder="Passphrase" />
						</div>
						<div class="col-span-1 button-group-row justify-end">
							<button v-if="showPassword == true" aria-label="Hide passphrase" class="btn btn-secondary max-h-min"
								@click="showPassword = false">
								<EyeSlashIcon class="h-5" />
							</button>
							<button v-if="showPassword == false" aria-label="Show passphrase" class="btn btn-secondary max-h-min"
								@click="showPassword = true">
								<EyeIcon class="h-5" />
							</button>
						</div>
					</div>

					<!-- Confirm Passphrase (Text) -->
					<div class="justify-between text-center items-center grid grid-cols-3 my-2">
						<div class="col-span-2 grid grid-cols-3 justify-between gap-4 text-left items-center">
							<div class="col-span-1 flex flex-row items-center">
								<label :for="getIdKey('passphrase')"
									class="mt-1 block text-sm font-medium leading-6 text-default">Confirm</label>
								<span title="Passphrase requires at least 8 characters.">
									<InformationCircleIcon class="ml-2 mt-1 h-6 text-muted" />
								</span>
							</div>
							<input v-if="showPasswordConfirm == false" :id="getIdKey('passphrase-confirm-hidden')"
								type="password" v-model="passphraseConfirm" name="passphrase-confirm"
								class="col-span-2 mt-1 block w-full input-textlike bg-default"
								placeholder="Confirm Passphrase" />
							<input v-if="showPasswordConfirm == true" :id="getIdKey('passphrase-confirm-shown')"
								type="text" v-model="passphraseConfirm" name="passphrase-confirm"
								class="col-span-2 mt-1 block w-full input-textlike bg-default"
								placeholder="Confirm Passphrase" />
						</div>
						<div class="col-span-1 button-group-row justify-end">
							<button v-if="showPasswordConfirm == true" aria-label="Hide passphrase confirmation" class="btn btn-secondary max-h-min"
								@click="showPasswordConfirm = false">
								<EyeSlashIcon class="h-5" />
							</button>
							<button v-if="showPasswordConfirm == false" aria-label="Show passphrase confirmation" class="btn btn-secondary max-h-min"
								@click="showPasswordConfirm = true">
								<EyeIcon class="h-5" />
							</button>
						</div>
					</div>

					<!-- Important Passphrase Reminder -->
					<div class="my-2 p-2 text-danger text-sm">
						<p><strong>Important:</strong> Please note your passphrase carefully. If it is lost, it cannot
							be retrieved or reset.</p>
					</div>
				</div>
				<!-- Cipher (Select) — hidden when KMS -->
				<div v-if="keySource === 'passphrase'">
					<label :for="getIdKey('cipher')"
						class="block text-sm font-medium leading-6 text-default">Cipher</label>
					<select :id="getIdKey('cipher')" name="cipher" v-model="fileSystemConfig.properties.encryption"
						class="mt-1 block w-full input-textlike bg-default">
						<option value="aes-128-ccm">AES-128-CCM</option>
						<option value="aes-192-ccm">AES-192-CCM</option>
						<option value="aes-256-ccm">AES-256-CCM</option>
						<option value="aes-128-gcm">AES-128-GCM</option>
						<option value="aes-192-gcm">AES-192-GCM</option>
						<option value="aes-256-gcm">AES-256-GCM</option>
					</select>
				</div>
			</div>

			<!-- Inherit Pool Settings (Toggle) -> On by Default, if Off then reveals all fields to set -->
			<div>
				<label :for="getIdKey('inherit')" class="mt-1 block text-sm font-medium leading-6 text-default">Inherit
					Parent/Default Settings</label>
				<Switch :id="getIdKey('inherit')" v-model="fileSystemConfig.inherit"
					:class="[fileSystemConfig.inherit ? 'bg-primary' : 'bg-accent', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
					<span class="sr-only">Use setting</span>
					<span
						:class="[fileSystemConfig.inherit ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
						<span
							:class="[fileSystemConfig.inherit ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
							aria-hidden="true">
							<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
								<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor" stroke-width="2"
									stroke-linecap="round" stroke-linejoin="round" />
							</svg>
						</span>
						<span
							:class="[fileSystemConfig.inherit ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
							aria-hidden="true">
							<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
								<path
									d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
							</svg>
						</span>
					</span>
				</Switch>
			</div>

			<div v-if="!fileSystemConfig.inherit">

				<!-- Compression (Select) -->
				<div>
					<label :for="getIdKey('fs-compression')"
						class="block text-sm font-medium leading-6 text-default">Compression</label>
					<select v-model="fileSystemConfig.properties.compression" :id="getIdKey('fs-compression')"
						name="fs-compression" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Inherited
							({{ poolConfig.compression == 'lz4' ? poolConfig.compression!.toUpperCase() : upperCaseWord(poolConfig.compression!)}})</option>
						<option value="on">On</option>
						<option value="off">Off</option>
						<option value="gzip">GZIP</option>
						<option value="lz4">LZ4</option>
						<option value="lzjb">LZJB</option>
						<option value="zle">ZLE</option>
					</select>
				</div>
				<!-- Deduplication (Select) -->
				<div>
					<label :for="getIdKey('fs-deduplication')"
						class="block text-sm font-medium leading-6 text-default">Deduplication</label>
					<select v-model="fileSystemConfig.properties.deduplication" :id="getIdKey('fs-deduplication')"
						name="fs-deduplication" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Inherited
							({{upperCaseWord(poolConfig.dedup!)}})</option>
						<option value="on">On</option>
						<option value="off">Off</option>
						<option value="edonr,verify">Edon-R + Verify</option>
						<option value="sha256">SHA-256</option>
						<option value="sha256,verify">SHA-256 + Verify</option>
						<option value="sha512">SHA-512</option>
						<option value="sha512,verify">SHA-512 + Verify</option>
						<option value="skein">Skein</option>
						<option value="skein,verify">Skein + Verify</option>
						<option value="verify">Verify</option>
					</select>
				</div>
				<!-- Record Size (Select) -->
				<div>
					<label :for="getIdKey('fs-record-size')"
						class="block text-sm font-medium leading-6 text-default">Record Size</label>
					<select v-model="fileSystemConfig.properties.recordSize" :id="getIdKey('fs-record-size')"
						name="fs-record-size" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Inherited ({{ getValue('record', poolConfig.recordsize!.toString())
							}})
						</option>
						<option :value="convertSizeToBytes('512b')">512 B</option>
						<option :value="convertSizeToBytes('4kib')">4 KiB</option>
						<option :value="convertSizeToBytes('8kib')">8 KiB</option>
						<option :value="convertSizeToBytes('16kib')">16 KiB</option>
						<option :value="convertSizeToBytes('32kib')">32 KiB</option>
						<option :value="convertSizeToBytes('64kib')">64 KiB</option>
						<option :value="convertSizeToBytes('128kib')">128 KiB</option>
						<option :value="convertSizeToBytes('256kib')">256 KiB</option>
						<option :value="convertSizeToBytes('512kib')">512 KiB</option>
						<option :value="convertSizeToBytes('1mib')">1 MiB</option>
					</select>
				</div>

				<!-- Access Time (Select) -->
				<div>
					<label :for="getIdKey('fs-access-time')"
						class="block text-sm font-medium leading-6 text-default">Access Time</label>
					<select v-model="fileSystemConfig.properties.accessTime" :id="getIdKey('fs-access-time')"
						name="fs-access-time" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Default (On)</option>
						<option value="on">On</option>
						<option value="off">Off</option>
					</select>
				</div>
				<!-- Case Sensitivity (Select) -->
				<div>
					<label :for="getIdKey('fs-case-sensitivity')"
						class="block text-sm font-medium leading-6 text-default">Case Sensitivity</label>
					<select v-model="fileSystemConfig.properties.caseSensitivity" :id="getIdKey('fs-case-sensitivity')"
						name="fs-case-sensitivity" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Default (Sensitive)</option>
						<option value="insensitive">Insensitive</option>
						<option value="mixed">Mixed</option>
						<option value="sensitive">Sensitive</option>
					</select>
				</div>
				<!-- DNode Size (Select) -->
				<div>
					<label :for="getIdKey('fs-dnode-size')"
						class="block text-sm font-medium leading-6 text-default">DNode Size</label>
					<select v-model="fileSystemConfig.properties.dNodeSize" :id="getIdKey('fs-dnode-size')"
						name="fs-dnode-size" class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Default (Legacy)</option>
						<option value="1k">1 KiB</option>
						<option value="2k">2 KiB</option>
						<option value="4k">4 KiB</option>
						<option value="8k">8 KiB</option>
						<option value="16k">16 KiB</option>
						<option value="auto">Auto</option>
						<option value="legacy">Legacy</option>
					</select>
				</div>
				<!-- Extended Attributes (Select) -->
				<div>
					<label :for="getIdKey('fs-extended-attributes')"
						class="block text-sm font-medium leading-6 text-default">Extended Attributes</label>
					<select v-model="fileSystemConfig.properties.extendedAttributes"
						:id="getIdKey('fs-extended-attributes')" name="fs-extended-attributes"
						class="mt-1 block w-full input-textlike bg-default">
						<option value="inherited">Default (System Attribute)</option>
						<option value="on">On</option>
						<option value="off">Off</option>
						<option value="system attribute">System Attribute</option>
					</select>
				</div>
			</div>

			<div>
				<!-- Quota (Slider + Select) -->
				<div>
					<label :for="getIdKey('fs-quota')"
						class="mb-1 block text-sm font-medium leading-6 text-default">Quota</label>
					<div class="flex flex-row gap-1">
						<input v-model="fileSystemConfig.properties.quota.raw" :id="getIdKey('fs-quota-amount')"
							type="range" min="0" max="1000" step="1"
							class="text-default mt-5 w-3/4 h-2 bg-accent rounded-lg appearance-none cursor-pointer " />
						<input v-model="fileSystemConfig.properties.quota.raw" type="number" name="fs-quota-num"
							:id="getIdKey('fs-quota-amount')" min="0" max="1000"
							class="text-default bg-default mt-1 w-fit block py-1.5 px-1.5 ml-1 text-default placeholder:text-muted input-textlike sm:text-sm sm:leading-6" />
						<select v-model="fileSystemConfig.properties.quota.unit" :id="getIdKey('fs-quota-size')"
							name="fs-quota-slider"
							class="block sm:col-span-1 bg-default py-1.5 pl-3 pr-10 text-default input-textlike sm:text-sm sm:leading-6">
							<option value="kib">KiB</option>
							<option value="mib">MiB</option>
							<option value="gib">GiB</option>
							<option value="tib">TiB</option>
						</select>
					</div>
				</div>

				<!-- Read Only (Toggle) -->
				<div>
					<label :for="getIdKey('fs-read-only')"
						class="mt-1 block text-sm font-medium leading-6 text-default">Read Only</label>
					<Switch v-model="fileSystemConfig.properties.isReadOnly"
						:class="[fileSystemConfig.properties.isReadOnly ? 'bg-primary' : 'bg-accent', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
						<span class="sr-only">Use setting</span>
						<span
							:class="[fileSystemConfig.properties.isReadOnly ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
							<span
								:class="[fileSystemConfig.properties.isReadOnly ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
									<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor" stroke-width="2"
										stroke-linecap="round" stroke-linejoin="round" />
								</svg>
							</span>
							<span
								:class="[fileSystemConfig.properties.isReadOnly ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
									<path
										d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
								</svg>
							</span>
						</span>
					</Switch>
				</div>

			</div>
		</div>
	</div>

	<!-- STANDALONE FILE SYSTEM CREATION -->
	<div v-if="isStandalone == true">
		<OldModal :isOpen="showFSWizard" @close="showFSWizard = false" :marginTop="'mt-28'" :width="'w-3/5'"
			:minWidth="'min-w-3/5'" :closeOnBackgroundClick="false">
			<template v-slot:title>
				<legend class="flex justify-center">Create a New File System</legend>
			</template>
			<template v-slot:content>
				<!-- Name of Parent File System (Text) -->
				<div>
					<label :for="getIdKey('parent-filesystem')"
						class="block text-sm font-medium leading-6 text-default">Parent File System</label>
					<select :id="getIdKey('parent-filesystem')" name="parent-filesystem"
						v-model="newFileSystemConfig.parentFS"
						class="mt-1 block w-full input-textlike bg-default text-default">
						<option v-for="dataset, datasetIdx in datasets" :key="datasetIdx" :value="dataset.name">{{
							dataset.name }}</option>
					</select>
				</div>

				<!-- Name of File System (Text) -->
				<div>
					<label :for="getIdKey('filesystem-name')"
						class="mt-1 block text-sm font-medium text-default">Name</label>
					<input :id="getIdKey('filesystem-name')" @keydown.enter="fsCreateBtn(newFileSystemConfig)"
						type="text" name="file-system-name" v-model="newFileSystemConfig.name"
						class="mt-1 block w-full input-textlike bg-default text-default"
						placeholder="File System Name" />
				</div>

				<!-- Encryption (Toggle) -> Reveals extra fields-->
				<div>
					<label :for="getIdKey('encryption')"
						class="mt-1 block text-sm font-medium leading-6 text-default">Encryption</label>
					<Switch :id="getIdKey('encryption')" v-model="newFileSystemConfig.encrypted"
						:disabled="certifiedFipsProfile"
						:title="certifiedFipsProfile ? certifiedEncryptionMessage : undefined"
						:class="[newFileSystemConfig.encrypted ? 'bg-primary' : 'bg-accent', certifiedFipsProfile ? 'cursor-not-allowed opacity-50' : 'cursor-pointer', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
						<span class="sr-only">Use setting</span>
						<span
							:class="[newFileSystemConfig.encrypted ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
							<span
								:class="[newFileSystemConfig.encrypted ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
									<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor" stroke-width="2"
										stroke-linecap="round" stroke-linejoin="round" />
								</svg>
							</span>
							<span
								:class="[newFileSystemConfig.encrypted ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
									<path
										d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
								</svg>
							</span>
						</span>
					</Switch>
				</div>

				<div v-if="newFileSystemConfig.encrypted">
					<!-- Key Source selector (only when KMS is available) -->
					<div v-if="kmsAvailable" class="my-2">
						<label class="block text-sm font-medium leading-6 text-default">Key Source</label>
						<div class="mt-1 flex gap-2">
							<button
								@click="keySource = 'passphrase'"
								:class="[keySource === 'passphrase' ? 'btn btn-primary' : 'btn btn-secondary', 'text-sm flex-1']">
								Passphrase
							</button>
							<button
								@click="keySource = 'kms'"
								:class="[keySource === 'kms' ? 'btn btn-primary' : 'btn btn-secondary', 'text-sm flex-1']">
								🔑 KMS Key Policy
							</button>
						</div>
					</div>

					<!-- KMS Policy selector -->
					<div v-if="keySource === 'kms' && kmsAvailable" class="my-2">
						<label class="block text-sm font-medium leading-6 text-default">Key Policy</label>
						<select v-model="selectedPolicyId" class="mt-1 block w-full input-textlike bg-default">
							<option value="" disabled>Select a key policy...</option>
							<option v-for="p in controlPlane.policies.value" :key="p.id" :value="p.id">
								{{ p.name }} ({{ p.algorithm }})
							</option>
						</select>
						<p class="text-xs text-muted mt-1">
							The dataset will be encrypted with a KMS-generated key managed by this policy.
							Cipher will be AES-256-GCM.
						</p>
					</div>

					<!-- Passphrase fields (only when passphrase key source) -->
					<div v-if="keySource === 'passphrase'" class="w-full">
						<!-- Passphrase (Text) -->
						<div class="justify-between text-center items-center grid grid-cols-3 my-2">
							<div class="col-span-2 grid grid-cols-3 justify-between text-left items-center">
								<div class="col-span-1 flex flex-row items-center">
									<label :for="getIdKey('passphrase')"
										class="mt-1 block text-sm font-medium leading-6 text-default">Passphrase</label>
									<span title="Passphrase requires at least 8 characters.">
										<InformationCircleIcon class="ml-2 mt-1 h-6 text-muted" />
									</span>
								</div>
								<input v-if="showPassword == false" :id="getIdKey('passphrase-hidden')" type="password"
									v-model="passphrase" name="passphrase"
									class="col-span-2 mt-1 block w-full input-textlike bg-default"
									placeholder="Passphrase" />
								<input v-if="showPassword == true" :id="getIdKey('passphrase-shown')" type="text"
									v-model="passphrase" name="passphrase"
									class="col-span-2 mt-1 block w-full input-textlike bg-default"
									placeholder="Passphrase" />
							</div>
							<div class="col-span-1 button-group-row justify-end">
								<button v-if="showPassword == true" aria-label="Hide passphrase" class="btn btn-secondary max-h-min"
									@click="showPassword = false">
									<EyeSlashIcon class="h-5" />
								</button>
								<button v-if="showPassword == false" aria-label="Show passphrase" class="btn btn-secondary max-h-min"
									@click="showPassword = true">
									<EyeIcon class="h-5" />
								</button>
							</div>
						</div>

						<!-- Confirm Passphrase (Text) -->
						<div class="justify-between text-center items-center grid grid-cols-3 my-2">
							<div class="col-span-2 grid grid-cols-3 justify-between text-left items-center">
								<div class="col-span-1 flex flex-row items-center">
									<label :for="getIdKey('passphrase')"
										class="mt-1 block text-sm font-medium leading-6 text-default">Confirm</label>
									<span title="Passphrase requires at least 8 characters.">
										<InformationCircleIcon class="ml-2 mt-1 h-6 text-muted" />
									</span>
								</div>
								<input v-if="showPasswordConfirm == false" :id="getIdKey('passphrase-confirm-hidden')"
									type="password" v-model="passphraseConfirm" name="passphrase-confirm"
									class="col-span-2 mt-1 block w-full input-textlike bg-default"
									placeholder="Confirm Passphrase" />
								<input v-if="showPasswordConfirm == true" :id="getIdKey('passphrase-confirm-shown')"
									type="text" v-model="passphraseConfirm" name="passphrase-confirm"
									class="col-span-2 mt-1 block w-full input-textlike bg-default"
									placeholder="Confirm Passphrase" />
							</div>
							<div class="col-span-1 button-group-row justify-end">
								<button v-if="showPasswordConfirm == true" aria-label="Hide passphrase confirmation" class="btn btn-secondary max-h-min"
									@click="showPasswordConfirm = false">
									<EyeSlashIcon class="h-5" />
								</button>
								<button v-if="showPasswordConfirm == false" aria-label="Show passphrase confirmation" class="btn btn-secondary max-h-min"
									@click="showPasswordConfirm = true">
									<EyeIcon class="h-5" />
								</button>
							</div>
						</div>


						<!-- Important Passphrase Reminder -->
						<div class="my-2 p-2 text-danger text-sm">
							<p><strong>Important:</strong> Please note your passphrase carefully. If it is lost, it
								cannot
								be retrieved or reset.</p>
						</div>
					</div>
					<!-- Cipher (Select) — hidden when KMS (always aes-256-gcm) -->
					<div v-if="keySource === 'passphrase'">
						<label :for="getIdKey('cipher')"
							class="block text-sm font-medium leading-6 text-default">Cipher</label>
						<select :id="getIdKey('cipher')" name="cipher"
							v-model="newFileSystemConfig.properties.encryption"
							class="mt-1 block w-full input-textlike bg-default">
							<option value="aes-128-ccm">AES-128-CCM</option>
							<option value="aes-192-ccm">AES-192-CCM</option>
							<option value="aes-256-ccm">AES-256-CCM</option>
							<option value="aes-128-gcm">AES-128-GCM</option>
							<option value="aes-192-gcm">AES-192-GCM</option>
							<option value="aes-256-gcm">AES-256-GCM</option>
						</select>
					</div>
				</div>

				<!-- Inherit Pool Settings (Toggle) -> On by Default, if Off then reveals all fields to set -->
				<div>
					<label :for="getIdKey('inherit')"
						class="mt-1 block text-sm font-medium leading-6 text-default">Inherit Pool Settings</label>
					<Switch :id="getIdKey('inherit')" v-model="newFileSystemConfig.inherit"
						:class="[newFileSystemConfig.inherit ? 'bg-primary' : 'bg-accent', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
						<span class="sr-only">Use setting</span>
						<span
							:class="[newFileSystemConfig.inherit ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
							<span
								:class="[newFileSystemConfig.inherit ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
									<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor" stroke-width="2"
										stroke-linecap="round" stroke-linejoin="round" />
								</svg>
							</span>
							<span
								:class="[newFileSystemConfig.inherit ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
								aria-hidden="true">
								<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
									<path
										d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
								</svg>
							</span>
						</span>
					</Switch>
				</div>

				<div v-if="!newFileSystemConfig.inherit">
					<!-- Access Time (Select) -->
					<div>
						<label :for="getIdKey('fs-access-time')"
							class="block text-sm font-medium leading-6 text-default">Access Time</label>
						<select v-model="newFileSystemConfig.properties.accessTime" :id="getIdKey('fs-access-time')"
							name="fs-access-time" class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="on">On</option>
							<option value="off">Off</option>
						</select>
					</div>
					<!-- Case Sensitivity (Select) -->
					<div>
						<label :for="getIdKey('fs-case-sensitivity')"
							class="block text-sm font-medium leading-6 text-default">Case Sensitivity</label>
						<select v-model="newFileSystemConfig.properties.caseSensitivity"
							:id="getIdKey('fs-case-sensitivity')" name="fs-case-sensitivity"
							class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="insensitive">Insensitive</option>
							<option value="mixed">Mixed</option>
							<option value="sensitive">Sensitive</option>
						</select>
					</div>
					<!-- Compression (Select) -->
					<div>
						<label :for="getIdKey('fs-compression')"
							class="block text-sm font-medium leading-6 text-default">Compression</label>
						<select v-model="newFileSystemConfig.properties.compression" :id="getIdKey('fs-compression')"
							name="fs-compression" class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="on">On</option>
							<option value="off">Off</option>
							<option value="gzip">GZIP</option>
							<option value="lz4">LZ4</option>
							<option value="lzjb">LZJB</option>
							<option value="zle">ZLE</option>
						</select>
					</div>
					<!-- Deduplication (Select) -->
					<div>
						<label :for="getIdKey('fs-deduplication')"
							class="block text-sm font-medium leading-6 text-default">Deduplication</label>
						<select v-model="newFileSystemConfig.properties.deduplication"
							:id="getIdKey('fs-deduplication')" name="fs-deduplication"
							class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="on">On</option>
							<option value="off">Off</option>
							<option value="edonr,verify">Edon-R + Verify</option>
							<option value="sha256">SHA-256</option>
							<option value="sha256,verify">SHA-256 + Verify</option>
							<option value="sha512">SHA-512</option>
							<option value="sha512,verify">SHA-512 + Verify</option>
							<option value="skein">Skein</option>
							<option value="skein,verify">Skein + Verify</option>
							<option value="verify">Verify</option>
						</select>
					</div>
					<!-- DNode Size (Select) -->
					<div>
						<label :for="getIdKey('fs-dnode-size')"
							class="block text-sm font-medium leading-6 text-default">DNode Size</label>
						<select v-model="newFileSystemConfig.properties.dNodeSize" :id="getIdKey('fs-dnode-size')"
							name="fs-dnode-size" class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="1k">1 KiB</option>
							<option value="2k">2 KiB</option>
							<option value="4k">4 KiB</option>
							<option value="8k">8 KiB</option>
							<option value="16k">16 KiB</option>
							<option value="auto">Auto</option>
							<option value="legacy">Legacy</option>
						</select>
					</div>
					<!-- Extended Attributes (Select) -->
					<div>
						<label :for="getIdKey('fs-extended-attributes')"
							class="block text-sm font-medium leading-6 text-default">Extended Attributes</label>
						<select v-model="newFileSystemConfig.properties.extendedAttributes"
							:id="getIdKey('fs-extended-attributes')" name="fs-extended-attributes"
							class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="on">On</option>
							<option value="off">Off</option>
							<option value="sa">System Attribute</option>
						</select>
					</div>
					<!-- Record Size (Select) -->
					<div>
						<label :for="getIdKey('fs-record-size')"
							class="block text-sm font-medium leading-6 text-default">Record Size</label>
						<select v-model="newFileSystemConfig.properties.recordSize" :id="getIdKey('fs-record-size')"
							name="fs-record-size" class="mt-1 block w-full input-textlike bg-default">
							<option value="inherited">Inherited</option>
							<option value="512b">512 B</option>
							<option value="4kib">4 KiB</option>
							<option value="8kib">8 KiB</option>
							<option value="16kib">16 KiB</option>
							<option value="32kib">32 KiB</option>
							<option value="64kib">64 KiB</option>
							<option value="128kib">128 KiB</option>
							<option value="256kib">256 KiB</option>
							<option value="512kib">512 KiB</option>
							<option value="1mib">1 MiB</option>
						</select>
					</div>
				</div>

				<div>
					<!-- Quota (Slider + Select) -->
					<div>
						<label :for="getIdKey('fs-quota')"
							class="mb-1 block text-sm font-medium leading-6 text-default">Quota</label>
						<div class="flex flex-row">
							<input v-model="newFileSystemConfig.properties.quota.raw" :id="getIdKey('fs-quota-amount')"
								type="range" min="0" max="1000" step="1"
								class="text-default mt-5 w-3/4 h-2 bg-accent rounded-lg appearance-none cursor-pointer " />
							<input v-model="newFileSystemConfig.properties.quota.raw" type="number" name="fs-quota-num"
								:id="getIdKey('fs-quota-amount')" min="0" max="1000"
								class="text-default bg-default mt-1 w-fit block py-1.5 px-1.5 ml-1 text-default placeholder:text-muted input-textlike sm:text-sm sm:leading-6" />
							<select v-model="newFileSystemConfig.properties.quota.unit" :id="getIdKey('fs-quota-size')"
								name="fs-quota-slider"
								class="block sm:col-span-1 bg-default py-1.5 pl-3 pr-10 text-default input-textlike sm:text-sm sm:leading-6">
								<option value="kib">KiB</option>
								<option value="mib">MiB</option>
								<option value="gib">GiB</option>
								<option value="tib">TiB</option>
							</select>
						</div>
					</div>

					<!-- Read Only (Toggle) -->
					<div>
						<label :for="getIdKey('fs-read-only')"
							class="mt-1 block text-sm font-medium leading-6 text-default">Read Only</label>
						<Switch v-model="newFileSystemConfig.properties.isReadOnly"
							:class="[newFileSystemConfig.properties.isReadOnly ? 'bg-primary' : 'bg-accent', 'mt-1 relative inline-flex h-6 w-11 flex-shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none focus:ring-2 focus:ring-slate-600 focus:ring-offset-2']">
							<span class="sr-only">Use setting</span>
							<span
								:class="[newFileSystemConfig.properties.isReadOnly ? 'translate-x-5' : 'translate-x-0', 'pointer-events-none relative inline-block h-5 w-5 transform rounded-full bg-default shadow ring-0 transition duration-200 ease-in-out']">
								<span
									:class="[newFileSystemConfig.properties.isReadOnly ? 'opacity-0 duration-100 ease-out' : 'opacity-100 duration-200 ease-in', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
									aria-hidden="true">
									<svg class="h-3 w-3 text-muted" fill="none" viewBox="0 0 12 12">
										<path d="M4 8l2-2m0 0l2-2M6 6L4 4m2 2l2 2" stroke="currentColor"
											stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
									</svg>
								</span>
								<span
									:class="[newFileSystemConfig.properties.isReadOnly ? 'opacity-100 duration-200 ease-in' : 'opacity-0 duration-100 ease-out', 'absolute inset-0 flex h-full w-full items-center justify-center transition-opacity']"
									aria-hidden="true">
									<svg class="h-3 w-3 text-primary" fill="currentColor" viewBox="0 0 12 12">
										<path
											d="M3.707 5.293a1 1 0 00-1.414 1.414l1.414-1.414zM5 8l-.707.707a1 1 0 001.414 0L5 8zm4.707-3.293a1 1 0 00-1.414-1.414l1.414 1.414zm-7.414 2l2 2 1.414-1.414-2-2-1.414 1.414zm3.414 2l4-4-1.414-1.414-4 4 1.414 1.414z" />
									</svg>
								</span>
							</span>
						</Switch>
					</div>
				</div>
			</template>
			<template v-slot:footer>
				<div class="w-full grid grid-rows-2">
					<div class="w-full row-start-1">
						<div class="button-group-row mt-2 justify-self-center">
							<p class="text-danger" role="alert" v-if="parentFeedback">{{ parentFeedback }}</p>
							<p class="text-danger" role="alert" v-if="nameFeedback">{{ nameFeedback }}</p>
							<p class="text-danger" role="alert" v-if="passFeedback">{{ passFeedback }}</p>
							<p class="text-danger" role="alert" v-if="quotaFeedback">{{ quotaFeedback }}</p>
						</div>
					</div>
					<div class="button-group-row w-full row-start-2 justify-between mt-2">
						<button id="cancel" class="mt-1 btn btn-danger object-left justify-start h-fit"
							@click="showFSWizard = false">Cancel</button>
						<button v-if="!saving" @click="fsCreateBtn(newFileSystemConfig)" :id="getIdKey('create-fs-btn')"
							name="create-fs-btn" class="mt-1 btn btn-primary object-right justify-end h-fit">Create File
							System</button>
						<button disabled v-if="saving" :id="getIdKey('create-fs-spinner')" type="button"
							class="btn btn-danger object-right justify-end">
							<svg aria-hidden="true" role="status"
								class="inline w-4 h-4 mr-3 text-gray-200 animate-spin text-default"
								viewBox="0 0 100 101" fill="none" xmlns="http://www.w3.org/2000/svg">
								<path
									d="M100 50.5908C100 78.2051 77.6142 100.591 50 100.591C22.3858 100.591 0 78.2051 0 50.5908C0 22.9766 22.3858 0.59082 50 0.59082C77.6142 0.59082 100 22.9766 100 50.5908ZM9.08144 50.5908C9.08144 73.1895 27.4013 91.5094 50 91.5094C72.5987 91.5094 90.9186 73.1895 90.9186 50.5908C90.9186 27.9921 72.5987 9.67226 50 9.67226C27.4013 9.67226 9.08144 27.9921 9.08144 50.5908Z"
									fill="currentColor" />
								<path
									d="M93.9676 39.0409C96.393 38.4038 97.8624 35.9116 97.0079 33.5539C95.2932 28.8227 92.871 24.3692 89.8167 20.348C85.8452 15.1192 80.8826 10.7238 75.2124 7.41289C69.5422 4.10194 63.2754 1.94025 56.7698 1.05124C51.7666 0.367541 46.6976 0.446843 41.7345 1.27873C39.2613 1.69328 37.813 4.19778 38.4501 6.62326C39.0873 9.04874 41.5694 10.4717 44.0505 10.1071C47.8511 9.54855 51.7191 9.52689 55.5402 10.0491C60.8642 10.7766 65.9928 12.5457 70.6331 15.2552C75.2735 17.9648 79.3347 21.5619 82.5849 25.841C84.9175 28.9121 86.7997 32.2913 88.1811 35.8758C89.083 38.2158 91.5421 39.6781 93.9676 39.0409Z"
									fill="text-success" />
							</svg>
							Creating...
						</button>
					</div>
				</div>
			</template>
		</OldModal>
	</div>
</template>

<script setup lang="ts">
import { EyeSlashIcon, EyeIcon } from '@heroicons/vue/24/outline';
import { ref, Ref, inject, computed, onMounted, onUpdated, watch } from 'vue';
import { Switch } from '@headlessui/vue';
import { convertSizeToBytes, isBoolOnOff, isBoolCompression, getValue, upperCaseWord } from '../../composables/helpers';
import {  createEncryptedDataset } from '../../composables/datasets';
import { ZFSManager, ZFSFileSystemInfo, Dataset,DatasetCreateOptions, ZPool, ZPoolBase, ZpoolCreateOptions ,} from '@45drives/houston-common-lib';
import OldModal from '../common/OldModal.vue';
import { loadDatasets } from '../../composables/loadData';
import { InformationCircleIcon } from '@heroicons/vue/24/solid';
import { pushNotification, Notification } from '@45drives/houston-common-ui';
import type { ControlPlaneState } from '../../composables/useControlPlane';

interface FileSystemProps {
	idKey: string;
	isStandalone: boolean;
}

const zfsManager = new ZFSManager()
const props = defineProps<FileSystemProps>();

const showFSWizard = inject<Ref<boolean>>('show-fs-wizard')!;

const poolConfig = inject<Ref<ZPoolBase & ZpoolCreateOptions>>('pool-config-data')!;
const datasets = inject<Ref<ZFSFileSystemInfo[]>>('datasets')!;
const fileSystemsLoaded = inject<Ref<boolean>>('datasets-loaded')!;

const fileSystemConfig = inject<Ref<ZFSFileSystemInfo>>('file-system-data')!;

const parentFileSystem = computed(() => {
	return poolConfig.value.name;
});

function setParentFS() {
	fileSystemConfig.value.parentFS = parentFileSystem.value;
}

const parentFeedback = ref('');
const nameFeedback = ref('');
const passphrase = ref('');
const passphraseConfirm = ref('');
const passFeedback = ref('');
const showPassword = ref(false);
const showPasswordConfirm = ref(false);

const quotaFeedback = ref('');

// KMS key source for encryption
const controlPlane = inject<ControlPlaneState>('controlplane', undefined as any);
const keySource = ref<'passphrase' | 'kms'>('passphrase');
const selectedPolicyId = ref('');
const kmsAvailable = computed(() => controlPlane?.available?.value && (controlPlane?.policies?.value?.length ?? 0) > 0);
const certifiedFipsProfile = computed(() => controlPlane?.fipsStatus?.value?.certifiedProfile === true);
const certifiedEncryptionMessage = 'Native ZFS encryption is disabled in the certified FIPS profile. Use LUKS/dm-crypt beneath the pool.';

const saving = ref(false);

const newFileSystemConfig = ref<ZFSFileSystemInfo>({
    parentFS: '',
    name: '',
    id: '',
    mountpoint: '',
    pool: '',
    encrypted: false,
    key_loaded: '',
    type: '',
    inherit: true,
    properties: {
		guid: '',
		encryption: 'aes-256-gcm',
        accessTime: 'inherited',
        caseSensitivity: 'inherited',
        compression: 'inherited',
        deduplication: 'inherited',
        dNodeSize: 'inherited',
        extendedAttributes: 'inherited',
        recordSize: 'inherited',
        quota: {
            raw: 0,
            value: '',
            unit: 'kib',
        },
		usedByDataset: '',
		usedbyRefreservation: '',
        readOnly: '',
        available: 0,
        creation: '',
        snapshotCount: '',
        mounted: '',
		refreservation: {
            raw: 0,
            value: '',
            unit: 'kib',
        },
		used: 0,
    },
    children: [],
});

watch(certifiedFipsProfile, (active) => {
	if (active) {
		fileSystemConfig.value.encrypted = false;
		newFileSystemConfig.value.encrypted = false;
	}
}, { immediate: true });

function rejectCertifiedProfileNativeEncryption(fileSystem: ZFSFileSystemInfo): boolean {
	if (!certifiedFipsProfile.value || !fileSystem.encrypted) {
		return false;
	}

	fileSystem.encrypted = false;
	pushNotification(new Notification('Native Encryption Disabled', certifiedEncryptionMessage, 'error', 5000));
	return true;
}

function getInheritedProperties() {
	if (props.isStandalone) {

		const selectedDataset = datasets.value.find(dataset => {
			return dataset.id === newFileSystemConfig.value.parentFS;
		});

		// console.log('selectedDataset for inheritance:', selectedDataset);
		
		if (newFileSystemConfig.value.properties.deduplication == 'inherited') {
			newFileSystemConfig.value.properties.deduplication = selectedDataset?.properties.deduplication!;
		}
		if (newFileSystemConfig.value.properties.compression == 'inherited') {
			newFileSystemConfig.value.properties.compression = selectedDataset?.properties.compression!;
		}
		if (newFileSystemConfig.value.properties.recordSize == 'inherited') {
			newFileSystemConfig.value.properties.recordSize = selectedDataset?.properties.recordSize!;
		}
		if (newFileSystemConfig.value.properties.accessTime == 'inherited') {
			newFileSystemConfig.value.properties.accessTime =  selectedDataset?.properties.accessTime!;
		}
		if (newFileSystemConfig.value.properties.caseSensitivity == 'inherited') {
			newFileSystemConfig.value.properties.caseSensitivity = selectedDataset?.properties.caseSensitivity!;
		}
		if (newFileSystemConfig.value.properties.dNodeSize == 'inherited') {
			newFileSystemConfig.value.properties.dNodeSize = selectedDataset?.properties.dNodeSize!;
		}
		if (newFileSystemConfig.value.properties.extendedAttributes == 'inherited') {
			newFileSystemConfig.value.properties.extendedAttributes = selectedDataset?.properties.extendedAttributes!;
		}
		// console.log("newFileSystemConfig", newFileSystemConfig);
	} else {
		// console.log('inheriting values...');

		fileSystemConfig.value.parentFS = poolConfig.value.name;

		if (fileSystemConfig.value.properties.deduplication == 'inherited') {
			fileSystemConfig.value.properties.deduplication = poolConfig.value.dedup!;
		}
		if (fileSystemConfig.value.properties.compression == 'inherited') {
			fileSystemConfig.value.properties.compression = poolConfig.value.compression!;
		}
		if (fileSystemConfig.value.properties.recordSize == 'inherited') {
			fileSystemConfig.value.properties.recordSize = poolConfig.value.recordsize!.toString();
		}
		if (fileSystemConfig.value.properties.accessTime == 'inherited') {
			fileSystemConfig.value.properties.accessTime = 'on';
		}
		if (fileSystemConfig.value.properties.caseSensitivity == 'inherited') {
			fileSystemConfig.value.properties.caseSensitivity = 'sensitive';
		}
		if (fileSystemConfig.value.properties.dNodeSize == 'inherited') {
			fileSystemConfig.value.properties.dNodeSize = 'legacy';
		}
		if (fileSystemConfig.value.properties.extendedAttributes == 'inherited') {
			fileSystemConfig.value.properties.extendedAttributes = 'sa';
		}
		// console.log("fileSystemConfig", fileSystemConfig);
	}
}

const nameCheck = (fileSystem : ZFSFileSystemInfo) => {
	let result = true;
	nameFeedback.value = '';
	
	if (fileSystem.name == '') {
		result = false;
		nameFeedback.value = 'Name cannot be empty.';
	} else if (!fileSystem.name.match(/^[a-zA-Z0-9]/) ) {
		result = false;
		nameFeedback.value = 'Name must begin with alphanumeric characters.';
	} else if (fileSystem.name.match(/^[ ]/)) {
		result = false;
		nameFeedback.value = 'Name cannot begin with whitespace.';
	} else if (fileSystem.name.match(/[ ]$/)) {
		result = false;
		nameFeedback.value = 'Name cannot end with whitespace.';
	} else if (!fileSystem.name.match(/^[a-zA-Z0-9_.:-]*$/)) {
		result = false;
		nameFeedback.value = 'Name contains invalid characters.';
	} else if (fileSystemNameExists(fileSystem, datasets.value)) {
		result = false;
		nameFeedback.value = `Name already exists in this location: ${fileSystem.parentFS}.`;
	}

    return result;
}

const parentCheck = (fileSystem : ZFSFileSystemInfo) => {
	let result = true;
	parentFeedback.value = '';

	if (fileSystem.parentFS == '') {
		result = false;
		parentFeedback.value = 'Please select a Parent File System.';
	} else {
		const parentDataset = datasets.value.find(dataset => {
			return dataset.id === fileSystem.parentFS;
		});

		if (parentDataset && parentDataset!.encrypted && !parentDataset!.key_loaded) {
			result = false;
			parentFeedback.value = 'Parent File System is encrypted and locked. Please unlock and try again.';
		}
	}

	return result;
}

function fileSystemNameExists(filesystem : ZFSFileSystemInfo, datasets : ZFSFileSystemInfo[]) {
	const newParentPath = filesystem.parentFS;
	//console.log('newParentPath:', newParentPath);
	for (const dataset of datasets) {
		const existingParentPath = dataset.parentFS;
		const existingDatasetName = dataset.name.split('/').pop();
		// console.log('existingParentPath:', existingParentPath, 'datasetName:', existingDatasetName);
		// console.log('filesystemName:', filesystem.name);
		if (existingParentPath === newParentPath && existingDatasetName === filesystem.name) {
			//console.log('returning true');
			return true;
		}
	}

	return false;
}

const encryptPasswordCheck = (fileSystem : ZFSFileSystemInfo) => {
	let result = true;
	passFeedback.value = '';

	if (fileSystem.encrypted) {
		if (passphraseConfirm.value != passphrase.value) {
			result = false;
			passFeedback.value = 'Passphrase does not match.';
		} else if (passphrase.value == '') {
			result = false;
			passFeedback.value = 'Passphrase cannot be empty.';
		} else if (passphrase.value.length < 8) {
			result = false;
			passFeedback.value = 'Passphrase requires a minimum of 8 characters.';
		}
	}

	return result;
}

const checkQuota = (filesystem : ZFSFileSystemInfo) => {
    let result = true;
    quotaFeedback.value = '';

    if (filesystem.properties.quota.raw !< filesystem.properties.available) {
        result = false;
        quotaFeedback.value = 'Quota cannot be more than available space.';
    }

    return result;
}

const newDataset = ref<Dataset & DatasetCreateOptions>({
	name: '',
	parent: '',
	encrypted: false,
	atime: '',
	casesensitivity: '',
	compression: '',
	dedup: '',
	dnodesize: '',
	xattr: '',
	recordsize: '',
	quota: '',
	readonly: '',
});

function fillDatasetData() {
	if (props.isStandalone) {
		newDataset.value.name = newFileSystemConfig.value.name;
		newDataset.value.parent = newFileSystemConfig.value.parentFS!;
		newDataset.value.encrypted = newFileSystemConfig.value.encrypted;
		newDataset.value.encryption = newFileSystemConfig.value.properties.encryption;
		newDataset.value.atime = newFileSystemConfig.value.properties.accessTime;
		newDataset.value.casesensitivity = newFileSystemConfig.value.properties.caseSensitivity;
		newDataset.value.compression = newFileSystemConfig.value.properties.compression;
		newDataset.value.dedup = newFileSystemConfig.value.properties.deduplication;
		newDataset.value.dnodesize = newFileSystemConfig.value.properties.dNodeSize;
		newDataset.value.xattr = newFileSystemConfig.value.properties.extendedAttributes;
		newDataset.value.recordsize = newFileSystemConfig.value.properties.recordSize;
		newDataset.value.quota = convertSizeToBytes((newFileSystemConfig.value.properties.quota.raw.toString() + newFileSystemConfig.value.properties.quota.unit)).toString();
		newDataset.value.readonly = isBoolOnOff(newFileSystemConfig.value.properties.isReadOnly!);
	} else {
		newDataset.value.name = fileSystemConfig.value.name;
		newDataset.value.parent = fileSystemConfig.value.parentFS!;
		newDataset.value.encrypted = fileSystemConfig.value.encrypted;
		newDataset.value.encryption = fileSystemConfig.value.properties.encryption;
		newDataset.value.atime = fileSystemConfig.value.properties.accessTime;
		newDataset.value.casesensitivity = fileSystemConfig.value.properties.caseSensitivity;
		newDataset.value.compression = fileSystemConfig.value.properties.compression;
		newDataset.value.dedup = fileSystemConfig.value.properties.deduplication;
		newDataset.value.dnodesize = fileSystemConfig.value.properties.dNodeSize;
		newDataset.value.xattr = fileSystemConfig.value.properties.extendedAttributes;
		newDataset.value.recordsize = fileSystemConfig.value.properties.recordSize;
		newDataset.value.quota = convertSizeToBytes((fileSystemConfig.value.properties.quota.raw.toString() + fileSystemConfig.value.properties.quota.unit)).toString();
		newDataset.value.readonly = isBoolOnOff(fileSystemConfig.value.properties.isReadOnly!);
	}
	// console.log("newDataSetData sent:", newDataset);
}

const confirmCreateFS = inject<Ref<boolean>>('confirm-create-filesystem')!;

async function fsCreateBtn(fileSystem : ZFSFileSystemInfo) {
	// console.log('fsCreateBtn fired');
	if (rejectCertifiedProfileNativeEncryption(fileSystem)) {
		return;
	}

	if (props.isStandalone) {
		if (parentCheck(fileSystem)) {
			// console.log('parentCheck passed');
			if (nameCheck(fileSystem)) {
				// console.log('nameCheck passed');
				if (fileSystem.encrypted) {
					if (keySource.value === 'kms' && kmsAvailable.value && selectedPolicyId.value) {
						// KMS-backed encrypted dataset creation
						if (checkQuota(fileSystem)) {
							getInheritedProperties();
							fillDatasetData();
							saving.value = true;
							confirmCreateFS.value = false;
							try {
								// Build properties for the backend
								const zfsProps: Record<string, string> = {};
								if (newDataset.value.compression && newDataset.value.compression !== 'inherited') zfsProps.compression = newDataset.value.compression;
								if (newDataset.value.atime && newDataset.value.atime !== 'inherited') zfsProps.atime = newDataset.value.atime;
								if (newDataset.value.recordsize && newDataset.value.recordsize !== 'inherited') zfsProps.recordsize = newDataset.value.recordsize;
								if (Number(newDataset.value.quota) > 0) zfsProps.quota = newDataset.value.quota!;

								const result = await controlPlane!.createEncryptedDatasetWithKms(
									newDataset.value.parent,
									newDataset.value.name,
									selectedPolicyId.value,
									Object.keys(zfsProps).length > 0 ? zfsProps : undefined,
								);

								if (!result || !result.success) {
									saving.value = false;
									pushNotification(new Notification('Error Creating Dataset', result?.message ?? 'KMS dataset creation failed', 'error', 5000));
								} else {
									fileSystemsLoaded.value = false;
									datasets.value = [];
									await loadDatasets(datasets);
									showFSWizard.value = false;
									saving.value = false;
									fileSystemsLoaded.value = true;
									pushNotification(new Notification('File System Created!', `Created KMS-encrypted dataset ${result.dataset}.`, 'success', 5000));
									confirmCreateFS.value = true;
									// Refresh control plane data to pick up new target + binding
									controlPlane!.refresh().catch(() => {});
								}
							} catch (error: any) {
								saving.value = false;
								const msg = error instanceof Error ? error.message : String(error);
								pushNotification(new Notification('Error Creating Dataset', msg, 'error', 5000));
								console.error(error);
							}
						}
					} else if (encryptPasswordCheck(fileSystem)) {
						if (checkQuota(fileSystem)) {
							getInheritedProperties();
							fillDatasetData();
							saving.value = true;
							// console.log('create Dataset fired');
							confirmCreateFS.value = false;
							try {
								const output: any = await createEncryptedDataset(newDataset.value, passphrase.value);
								
								if (output == null || output.error) {
									const errorMessage = output?.error || 'Unknown error';
									saving.value = false;
									pushNotification(new Notification('Error Creating Dataset', `There was an error creating this dataset: ${errorMessage}`, 'error', 5000));

								} else {
									// console.log('encryption check passed');
									fileSystemsLoaded.value = false;
									datasets.value = [];
									await loadDatasets(datasets);
									showFSWizard.value = false;
									saving.value = false;
									fileSystemsLoaded.value = true;
									pushNotification(new Notification('File System Created!', `Created new dataset.`, 'success', 5000));

									confirmCreateFS.value = true;
								}

							} catch (error) {
								console.error(error);
							}
						} else {
							console.log('quota check failed');
						}
					} else {
						console.log('encryption check failed');
					}
				} else {
					if (checkQuota(fileSystem)) {
						getInheritedProperties();
						fillDatasetData();
						saving.value = true;
						confirmCreateFS.value = false;
						try {
							const { name, parent, ...options } = newDataset.value;
							// console.log('dataset name:', name);
							// console.log('dataset parent:', parent);
							// console.log('dataset options:', options);
							
							try {
								const output: any = await zfsManager.addDataset(parent, name, options);

								if (output?.getStderr()?.trim()) {
									const errorMessage = output.getStderr().trim();
									saving.value = false;
									pushNotification(new Notification('Error Creating Dataset', `There was an error creating this dataset: ${errorMessage}`, 'error', 5000));
								} else {
									console.log('Dataset created successfully');
									fileSystemsLoaded.value = false;
									datasets.value = [];
									await loadDatasets(datasets);
									showFSWizard.value = false;
									saving.value = false;
									fileSystemsLoaded.value = true;
									pushNotification(new Notification('File System Created!', `Created new dataset.`, 'success', 5000));
									confirmCreateFS.value = true;
								}
							} catch (error: any) {
								console.error("Caught error:", error);
								pushNotification(new Notification('Error Creating Dataset', `Unexpected error: ${error.message}`, 'error', 5000));
							}


						} catch (error) {
							console.error(error);
						}
					} else {
						console.log('quota check failed');
					}
				}
			} else {
				console.log('name check failed');
			}
		} else {
			console.log('parent check failed');
		}
	}
}

	
async function newFileSystemInPoolWizard() {
	// console.log('newFileSystemInPool method fired');
	const fileSystem = ref(fileSystemConfig.value);
	// console.log('fileSystem:', fileSystem);
	if (rejectCertifiedProfileNativeEncryption(fileSystem.value)) {
		return;
	}

	if (!props.isStandalone) {
		if (parentCheck(fileSystem.value)) {
			// console.log('parentCheck passed');
			if (nameCheck(fileSystem.value)) {
				// console.log('nameCheck passed');
				if (fileSystem.value.encrypted) {
					if (keySource.value === 'kms' && kmsAvailable.value && selectedPolicyId.value) {
						// KMS-backed encrypted dataset creation (pool wizard)
						if (checkQuota(fileSystem.value)) {
							getInheritedProperties();
							fillDatasetData();
							saving.value = true;
							confirmCreateFS.value = false;
							try {
								const zfsProps: Record<string, string> = {};
								if (newDataset.value.compression && newDataset.value.compression !== 'inherited') zfsProps.compression = newDataset.value.compression;
								if (newDataset.value.atime && newDataset.value.atime !== 'inherited') zfsProps.atime = newDataset.value.atime;
								if (newDataset.value.recordsize && newDataset.value.recordsize !== 'inherited') zfsProps.recordsize = newDataset.value.recordsize;
								if (Number(newDataset.value.quota) > 0) zfsProps.quota = newDataset.value.quota!;

								const result = await controlPlane!.createEncryptedDatasetWithKms(
									newDataset.value.parent,
									newDataset.value.name,
									selectedPolicyId.value,
									Object.keys(zfsProps).length > 0 ? zfsProps : undefined,
								);

								if (!result || !result.success) {
									saving.value = false;
									pushNotification(new Notification('Error Creating Dataset', result?.message ?? 'KMS dataset creation failed', 'error', 5000));
								} else {
									fileSystemsLoaded.value = false;
									datasets.value = [];
									await loadDatasets(datasets);
									saving.value = false;
									fileSystemsLoaded.value = true;
									pushNotification(new Notification('File System Created!', `Created KMS-encrypted dataset ${result.dataset}.`, 'success', 5000));
									confirmCreateFS.value = true;
									controlPlane!.refresh().catch(() => {});
								}
							} catch (error: any) {
								saving.value = false;
								const msg = error instanceof Error ? error.message : String(error);
								pushNotification(new Notification('Error Creating Dataset', msg, 'error', 5000));
								console.error(error);
							}
						}
					} else if (encryptPasswordCheck(fileSystem.value)) {
						if (checkQuota(fileSystem.value)) {
							// console.log('checkQuota passed');
							getInheritedProperties();
							fillDatasetData();
							saving.value = true;
							// console.log('create Dataset fired');
							confirmCreateFS.value = false;
							try {
								const output: any = await createEncryptedDataset(newDataset.value, passphrase.value);
								
								if (output == null || output.error) {
									const errorMessage = output?.error || 'Unknown error';
									saving.value = false;
									pushNotification(new Notification('Error Creating Dataset', `There was an error creating this dataset ${errorMessage}`, 'error', 5000));
								} else {
									// console.log('encryption check passed');
									fileSystemsLoaded.value = false;
									datasets.value = [];
									await loadDatasets(datasets);
									saving.value = false;
									fileSystemsLoaded.value = true;
									pushNotification(new Notification('File System Created!', `Created new dataset.`, 'success', 5000));
									confirmCreateFS.value = true;
								}

							} catch (error) {
								console.error(error);
							}
							

						} else {
							console.log('quota check failed');
						}
					} else {
						console.log('encryption check failed');
					}
				} else {
					if (checkQuota(fileSystem.value)) {
						// console.log('checkQuota passed');
						getInheritedProperties();
						fillDatasetData();
						saving.value = true;

						try {
							const { name, parent, ...options } = newDataset.value;
							const output: any = await zfsManager.addDataset(parent,name,options);
							
							if (output == null || output.error) {
								const errorMessage = output?.error || 'Unknown error';
								saving.value = false;
								pushNotification(new Notification('Error Creating Dataset', `There was an error creating this dataset: ${errorMessage}`, 'error', 5000));
							} else {
								// console.log('encryption check passed');
								fileSystemsLoaded.value = false;
								datasets.value = [];
								await loadDatasets(datasets);
								saving.value = false;
								fileSystemsLoaded.value = true;
								pushNotification(new Notification('File System Created!', `Created new dataset.`, 'success', 5000));
							}

						} catch (error) {
							console.error(error);
						}

					} else {
						console.log('quota check failed');
					}
				}
			} else {
				console.log('name check failed');
			}
		} else {
			console.log('parent check failed');
		}
	}
}

const getIdKey = (name: string) => `${props.idKey}-${name}`;

defineExpose({
	nameCheck,
	getInheritedProperties,
	newFileSystemInPoolWizard,
});

onMounted(() => {
	if (!props.isStandalone) {
		setParentFS();
	}
	// console.log('FileSystem component mounted');
});

onUpdated(() => {
	if (!props.isStandalone) {
		setParentFS();
	}
	// console.log('FileSystem component updated');
});
</script>