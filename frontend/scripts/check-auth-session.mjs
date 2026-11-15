// Offline HTTP integration checks: no server, browser, or credentials required.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import { createRequire } from 'node:module'
import axios from 'axios'
const require = createRequire(import.meta.url)
const ts = require('typescript')
const source = fs.readFileSync(new URL('../src/api/request/plugins/auth.ts', import.meta.url), 'utf8')
const compiled = ts.transpileModule(source, {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText
const state = { token: 'expired', isLoggedIn: true }
let warnings = 0
let logouts = 0
const context = {
  exports: {},
  require(name) {
    assert.equal(name, '@/store/auth')
    return {
      authState: state,
      authActions: { logout() { state.token = null; state.isLoggedIn = false; logouts++ } },
    }
  },
  window: { $app: { message: { warning() { warnings++ } } } },
}
vm.runInNewContext(compiled, context)
function client(status, beforeFailure = () => {}) {
  const instance = axios.create({ adapter: async (config) => {
    await beforeFailure(config)
    throw new axios.AxiosError('request rejected', 'ERR_BAD_REQUEST', config, null, {
      status, data: {}, headers: {}, config,
    })
  } })
  context.exports.authPlugin.preinstall(instance)
  return instance
}
// Concurrent protected failures should invalidate the login once.
await Promise.allSettled([
  client(401).get('/sessions'), client(401).get('/knowledge-bases'),
])
assert.equal(logouts, 1)
assert.equal(warnings, 1)
assert.equal(state.isLoggedIn, false)
// An older in-flight request must not log out a newly authenticated user.
state.token = 'old'
state.isLoggedIn = true
await assert.rejects(client(401, () => { state.token = 'new' }).get('/database/tables'))
assert.equal(state.token, 'new')
assert.equal(logouts, 1)
// Invalid passwords, permissions, and server errors do not invalidate a login.
for (const [status, url] of [[401, '/auth/login'], [401, '/auth/token'], [403, '/sessions'], [500, '/sessions']]) {
  await assert.rejects(client(status).post(url))
  assert.equal(state.token, 'new')
}
// Requests use the current in-memory credential, without waiting for storage writes.
await assert.rejects(client(500, (config) => {
  assert.equal(config.headers.Authorization, 'Bearer new')
}).get('/sessions'))
console.log('Auth session checks passed: expiry, concurrent 401s, login race, and error handling.')
