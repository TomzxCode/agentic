import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { VitePWA } from 'vite-plugin-pwa'

const API_TARGET = process.env.AGENTIC_API || 'http://127.0.0.1:8600'

export default defineConfig({
  plugins: [
    vue(),
    VitePWA({
      registerType: 'autoUpdate',
      includeAssets: [
        'favicon.svg',
        'apple-touch-icon.png',
        'maskable.svg',
        'favicon-192.png',
        'favicon-512.png',
        'maskable-192.png',
        'maskable-512.png'
      ],
      manifest: {
        id: '/',
        name: 'Agentic',
        short_name: 'Agentic',
        description: 'Track work as tasks and collaborate with LLM coding agents.',
        theme_color: '#0f1115',
        background_color: '#0f1115',
        display: 'standalone',
        start_url: '/',
        scope: '/',
        icons: [
          { src: 'favicon-192.png', sizes: '192x192', type: 'image/png', purpose: 'any' },
          { src: 'favicon-512.png', sizes: '512x512', type: 'image/png', purpose: 'any' },
          { src: 'maskable-192.png', sizes: '192x192', type: 'image/png', purpose: 'maskable' },
          { src: 'maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
          { src: 'favicon.svg', sizes: 'any', type: 'image/svg+xml', purpose: 'any' }
        ]
      },
      workbox: {
        // The ag-grid 37 main chunk exceeds workbox's 2 MiB default, which
        // fails precaching; the app is local-first, so it must stay precached.
        maximumFileSizeToCacheInBytes: 3 * 1024 * 1024,
        // /api, /saq, /docs and the OpenAPI schema are served by the backend,
        // not the SPA, so the service worker must not answer their navigations
        // with the precached index.
        navigateFallbackDenylist: [/^\/api/, /^\/saq/, /^\/docs/, /^\/openapi\.json$/],
        // Take over as soon as an update is available so fixed JS isn't served
        // from a stale precache.
        clientsClaim: true,
        skipWaiting: true,
        runtimeCaching: [
          {
            urlPattern: ({ url }) =>
              url.pathname.startsWith('/api') ||
              url.pathname.startsWith('/saq') ||
              url.pathname.startsWith('/docs') ||
              url.pathname === '/openapi.json',
            handler: 'NetworkOnly'
          }
        ]
      },
      // Register the manifest and service worker on the dev server too, so the
      // app is installable while running `make run-dev` (Chrome only offers
      // install when a manifest and a service worker are present).
      devOptions: {
        enabled: true,
        type: 'module',
        navigateFallback: 'index.html',
        suppressWarnings: true
      }
    })
  ],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) }
  },
  server: {
    host: true, // bind 0.0.0.0 so the dev server is reachable remotely
    // Allow the local hostname (short and tailnet FQDN), and the Shopify dev
    // environment's `<project>.<owner>.dev.internal` (service and hydroxy
    // proxy) hostnames.
    allowedHosts: ['agentic.coreteks.org', 'squirtle', 'squirtle.tail8482ea.ts.net', '.dev.internal'],
    port: 5173,
    proxy: {
      '/api': {
        target: API_TARGET,
        changeOrigin: true,
        // Keep SSE streams flowing through the dev proxy.
        configure: (proxy) => {
          proxy.on('proxyRes', (proxyRes) => {
            if ((proxyRes.headers['content-type'] || '').includes('text/event-stream')) {
              proxyRes.headers['cache-control'] = 'no-cache'
            }
          })
        }
      },
      // The API reference (Scalar), its OpenAPI schema, and the SAQ run-queue
      // monitor are served by the backend, not the SPA.
      '/docs': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/openapi.json': {
        target: API_TARGET,
        changeOrigin: true
      },
      '/saq': {
        target: API_TARGET,
        changeOrigin: true
      }
    }
  },
  build: {
    outDir: '../backend/static',
    emptyOutDir: true,
    sourcemap: false
  }
})
