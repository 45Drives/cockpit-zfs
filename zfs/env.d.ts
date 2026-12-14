// /// <reference types="vite/client" />
/// <reference path="../houston-common/cockpit-typings/cockpit-import-hack.d.ts" />
declare const __APP_VERSION__: string;

declare module '*.vue' {
    import type { DefineComponent } from 'vue';

    const component: DefineComponent;
    export default component;
}
