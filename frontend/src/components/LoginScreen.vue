<script setup>
import { computed } from 'vue'
import { api } from '../api'

const props = defineProps({
  next: { type: String, default: '/' },
  error: { type: String, default: '' },
  configured: { type: Boolean, default: true },
  missing: { type: Array, default: () => [] }
})

const href = computed(() => api.auth.loginUrl(props.next || '/'))
</script>

<template>
  <div class="auth-page">
    <div class="auth-card">
      <div class="auth-brand">
        <svg viewBox="0 0 512 512" aria-hidden="true">
          <path
            d="M124 380 Q112 380 117 368 L226 136 Q233 120 248 120 H268
                 Q281 120 288 136 L340 248 H276 L258 208 L184 368
                 Q179 380 166 380 Z"
            fill="#6ee7b7"
          />
          <path d="M244 280 H354 L395 368 Q401 380 388 380 H350 Q338 380 333 368 L316 332 H220 Z" fill="#eef2f6" />
        </svg>
        <span>Agentic</span>
      </div>
      <h1>Sign in</h1>
      <p class="faint">Use an allowed Google account to continue.</p>

      <p v-if="error" class="auth-error" role="alert">{{ error }}</p>

      <div v-if="!configured" class="auth-config" role="alert">
        <p>Authentication is enabled but needs configuration:</p>
        <ul>
          <li v-for="name in missing" :key="name">
            <code>{{ name }}</code>
          </li>
        </ul>
      </div>

      <a v-else class="btn primary auth-google" :href="href">
        <svg viewBox="0 0 48 48" width="18" height="18" aria-hidden="true">
          <path
            fill="#FFC107"
            d="M43.611 20.083H42V20H24v8h11.303C33.65 32.657 29.22 36 24 36c-6.627 0-12-5.373-12-12s5.373-12 12-12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 12.955 4 4 12.955 4 24s8.955 20 20 20 20-8.955 20-20c0-1.341-.138-2.65-.389-3.917z"
          />
          <path
            fill="#FF3D00"
            d="M6.306 14.691l6.571 4.819C14.655 15.108 18.961 12 24 12c3.059 0 5.842 1.154 7.961 3.039l5.657-5.657C34.046 6.053 29.268 4 24 4 16.318 4 9.656 8.337 6.306 14.691z"
          />
          <path
            fill="#4CAF50"
            d="M24 44c5.166 0 9.86-1.977 13.409-5.192l-6.19-5.238C29.211 35.091 26.715 36 24 36c-5.202 0-9.619-3.317-11.283-7.946l-6.522 5.025C9.505 39.556 16.227 44 24 44z"
          />
          <path
            fill="#1976D2"
            d="M43.611 20.083H42V20H24v8h11.303c-.792 2.237-2.231 4.166-4.087 5.571.001-.001.002-.001.003-.002l6.19 5.238C36.971 39.205 44 34 44 24c0-1.341-.138-2.65-.389-3.917z"
          />
        </svg>
        <span>Sign in with Google</span>
      </a>
      <p v-if="configured" class="faint auth-note">
        Set <code>AGENTIC_AUTH_ALLOWED_EMAILS</code> on the server to control which Google accounts are allowed.
      </p>
    </div>
  </div>
</template>
