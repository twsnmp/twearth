import { mount } from 'svelte'
import * as maplibregl from 'maplibre-gl'
import maplibreWorkerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url'
import App from './App.svelte'

maplibregl.setWorkerUrl(maplibreWorkerUrl)

mount(App, { target: document.getElementById('app')! })
