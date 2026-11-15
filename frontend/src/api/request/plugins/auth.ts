/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

/**
 * 认证插件：自动添加 Token 到请求头
 */
import { IRequestPlugin } from './plugin'
import { authActions, authState } from '@/store/auth'

function getToken(): string | null {
  // Read live state: storage subscriptions may not have flushed after login/logout.
  return authState.token
}

export const authPlugin: IRequestPlugin = {
  preinstall(instance) {
    instance.interceptors.request.use(
      (config) => {
        const token = getToken()
        if (token) {
          config.headers.Authorization = `Bearer ${token}`
        }
        return config
      },
      (error) => Promise.reject(error)
    )
    instance.interceptors.response.use(
      (response) => response,
      (error) => {
        const config = error.response?.config ?? error.config
        const url = config?.url ?? ''
        // Login failures belong to the login form, not the session-expiry handler.
        const isLoginRequest = /\/auth\/(login|token|register)(?:[/?]|$)/.test(url)
        const sentToken = config?.headers?.Authorization
        if (
          error.response?.status === 401 &&
          !isLoginRequest &&
          authState.isLoggedIn &&
          (!sentToken || sentToken === `Bearer ${authState.token}`)
        ) {
          // A delayed failure from an old request must not clear a newer login.
          authActions.logout()
          window.$app?.message.warning('登录已失效，请重新登录')
        }
        return Promise.reject(error)
      },
    )
  },
}
