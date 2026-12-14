<template>
	<TransitionRoot as="template" :show="open">
		<Dialog as="div" class="relative inset-0 z-10" @close="props.closeOnBackgroundClick && closeModal()" @keydown.esc.stop="closeModal">
			<TransitionChild as="template" enter="ease-out duration-300" enter-from="opacity-0" enter-to="opacity-100" leave="ease-in duration-200" leave-from="opacity-100" leave-to="opacity-0">
				<div class="fixed inset-0 bg-gray-500 bg-opacity-75 transition-opacity" />
			</TransitionChild>

			<div class="fixed inset-0 z-10 overflow-y-auto" @click.stop="props.closeOnBackgroundClick && closeModal()">
				<div :class="['flex', props.marginTop, 'items-start', 'justify-center', 'p-4', 'text-center']">
					<TransitionChild as="template" enter="ease-out duration-300" enter-from="opacity-0 translate-y-4 sm:translate-y-0 sm:scale-95" enter-to="opacity-100 translate-y-0 sm:scale-100" leave="ease-in duration-200" leave-from="opacity-100 translate-y-0 sm:scale-100" leave-to="opacity-0 translate-y-4 sm:translate-y-0 sm:scale-95">
						<DialogPanel :class="[props.width, props.minWidth, 'h-full', 'min-h-fit', 'overflow-visible', 'rounded-lg', 'bg-default', 'px-4', 'pb-4', 'pt-5', 'text-left', 'shadow-xl', 'transition-all']">
							
							<!-- <div class="absolute right-0 top-0 hidden pr-4 pt-4 sm:block">
								<button type="button" class="rounded-md bg-default text-default" @click="closeModal()">
									<span class="sr-only">Close</span>
									<XMarkIcon class="h-6 w-6" aria-hidden="true" />
								</button>
							</div> -->

							<div class="sm:flex items-center">
								<div class="w-full mt-3 text-center sm:mt-0 sm:text-left">
									<DialogTitle as="h3" class="text-base font-semibold leading-6 text-default">
										<slot name="title"/>
									</DialogTitle>
									<div class="mt-2 w-full">
										<div class="text-sm text-muted">
											<slot name="content"/>
										</div>
									</div>
								</div>
							</div>
							<div class="w-full mt-5 sm:mt-4 sm:flex sm:flex-row-reverse">
								<slot name="footer"/>
							</div>
							
						</DialogPanel>
					</TransitionChild>
				</div>
			</div>

		</Dialog>
	</TransitionRoot>
</template>

<script setup lang="ts">
import { ref, defineProps, watch } from 'vue'
import { Dialog, DialogPanel, DialogTitle, TransitionChild, TransitionRoot } from '@headlessui/vue'
// import { XMarkIcon } from '@heroicons/vue/24/outline'

interface OldModalProps {
	isOpen: boolean;
	marginTop: string;
	width: string;
	minWidth: string;
	closeOnBackgroundClick: boolean;
}

const closeModal = () => {
	emit('close');
}

const props = defineProps<OldModalProps>();

const open = ref(props.isOpen);
const emit = defineEmits(['close']);

watch(() => props.isOpen, (newVal) => {
	open.value = newVal;
});
</script>