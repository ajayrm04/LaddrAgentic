import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// Get API URL from environment or use defaults
// In vite.config.ts, we're in Node.js context, so process.env is available
declare const process: {
  env: { VITE_API_URL?: string; AGENT_MANAGER_PROXY_TARGET?: string };
};
const API_URL = process.env.VITE_API_URL || 'http://localhost:8000';
const WS_URL = API_URL.replace(/^http/, 'ws');
const AGENT_MANAGER_TARGET =
  process.env.AGENT_MANAGER_PROXY_TARGET || 'http://127.0.0.1:8765';

export default defineConfig({
  plugins: [react()],
  server: {
    host: '0.0.0.0',
    port: 5173,
    proxy: {
      '/api': {
        target: API_URL,
        changeOrigin: true,
      },
      '/ws': {
        target: WS_URL,
        ws: true,
        changeOrigin: true,
      },
      // Host-side Agent Manager used by the Agents page. The prefix is
      // stripped so the manager sees /agents, /agents/delete, /stack/restart.
      '/agent-manager': {
        target: AGENT_MANAGER_TARGET,
        changeOrigin: true,
        rewrite: (path) => path.replace(/^\/agent-manager/, ''),
      }
    }
  },
  build: {
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
    rollupOptions: {
      output: {
        manualChunks: {
          vendor: ['react', 'react-dom', 'react-router-dom'],
          charts: ['recharts'],
        }
      }
    }
  },
  preview: {
    port: 5173,
    host: '0.0.0.0'
  }
})