/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'
import { viteMockServe } from 'vite-plugin-mock'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd()) as {
    VITE_API_BASE?: string
    VITE_API_PROXY?: string
    VITE_PORT?: string
  }
  const apiPrefix = (env.VITE_API_BASE?.trim() || '/api').replace(/\/+$/, '') || '/api'

  return {
    server: {
      port: Number(env.VITE_PORT) || 5184,
      strictPort: true,
      host: '0.0.0.0',
      proxy: {
        [apiPrefix]: {
          target: env.VITE_API_PROXY || 'http://localhost:8100',
          changeOrigin: true,
          rewrite: (path: string) => {
            if (path === apiPrefix || path.startsWith(`${apiPrefix}?`)) {
              return `/${path.slice(apiPrefix.length)}`
            }
            return path.startsWith(`${apiPrefix}/`) ? path.slice(apiPrefix.length) : path
          },
        },
      },
    },
    resolve: {
      alias: [
        {
          find: /^@\//,
          replacement: '/src/',
        },
      ],
    },

    plugins: [
      react(),
      viteMockServe({
        enable: false,
      }),
    ],
  }
})
