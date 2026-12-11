<template>
	<div class="min-h-screen h-full w-full min-w-fit flex flex-col bg-default overflow-auto">
		<HoustonAppContainer moduleName="ZFS" :appVersion="version" :notificationComponent="NotificationBell" >
		<Navigation :navigationItems="navigation" :currentNavigationItem="currentNavigationItem" :navigationCallback="navigationCallback" :show="show"/>
			<div v-if="adminAllowed === null" role="status" class="p-4 text-default">Checking administrative access…</div>
			<div v-else-if="!adminAllowed" role="status" class="p-4 text-default">
				<h2 class="text-lg font-semibold">Administrative access required</h2>
				<p>Enable Administrative access in Cockpit to manage ZFS. If your account cannot enable it, contact your administrator.</p>
			</div>
			<ZFS v-else :tag="navTag"/>
			
		</HoustonAppContainer>
	</div>
</template>

<script setup lang="ts">
import { reactive, ref, computed, onMounted, onBeforeUnmount, watch } from 'vue';
import { HoustonAppContainer } from "@45drives/houston-common-ui";
import Navigation from "./components/common/Navigation.vue";
import ZFS from './views/ZFS.vue';
import { NavigationItem, NavigationCallback } from './types';
import { notificationStore } from './store/notification';
import NotificationBell from './components/notification/Notification.vue';

const show = ref(true);
const navTag = ref('dashboard');
const version = __APP_VERSION__;
const adminAllowed = ref<boolean | null>(null);
let adminPermission: {
	allowed?: boolean | null;
	addEventListener(event: 'changed', listener: () => void): void;
	removeEventListener(event: 'changed', listener: () => void): void;
	close?(): void;
};
const updateAccess = () => {
	adminAllowed.value = adminPermission.allowed == null ? null : adminPermission.allowed === true;
};

const currentNavigationItem = computed<NavigationItem | undefined>(() => navigation.find(item => item.current));
onMounted(() => {
  adminPermission = cockpit.permission({ admin: true });
  adminPermission.addEventListener('changed', updateAccess);
  updateAccess();
});
onBeforeUnmount(() => {
  adminPermission?.removeEventListener('changed', updateAccess);
  adminPermission?.close?.();
});
watch(adminAllowed, async (allowed) => {
  if (!allowed) return;
  await Promise.all([
    notificationStore.countMissedNotifications(),

    notificationStore.fetchMissedNotifications(50, 0)
  ]);
});
//navigation for tabs
const navigationCallback: NavigationCallback = (item: NavigationItem) => {
	navTag.value = item.tag;
};


//tabs for navigation
const navigation = reactive<NavigationItem[]>([
	{ name: 'Dashboard', tag: 'dashboard', current: computed(() => navTag.value == 'dashboard') as unknown as boolean, show: true, },
	{ name: 'Pools', tag: 'pools', current: computed(() => navTag.value == 'pools') as unknown as boolean, show: true, },
	{ name: 'Datasets', tag: 'filesystems', current: computed(() => navTag.value == 'filesystems') as unknown as boolean, show: true, },
].filter(item => item.show));

// function setUpMessageHandler(handler: (message:string) => void) {
//     const client = cockpit.dbus("org._45drives.Houston");
//     const houston = client.proxy("org._45drives.Houston", "/org/_45drives/Houston");
//     houston.addEventListener("Message", (event_, message: string) => handler(message));
// }

// setUpMessageHandler((message) => {
//     console.log("message from dbus",message)
// })

</script>

	