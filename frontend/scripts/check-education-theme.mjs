/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

// Run after installing frontend dependencies: node scripts/check-education-theme.mjs
import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import vm from 'node:vm'
import { createRequire } from 'node:module'
import { fileURLToPath } from 'node:url'

// Optional explicit dependency path supports checking an overlay before npm ci.
const require = createRequire(import.meta.url)
const ts = require(process.env.EDUAGENT_TYPESCRIPT_PATH || 'typescript')

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..')
const read = (file) => fs.readFileSync(path.join(root, file), 'utf8')
const compiled = ts.transpileModule(read('src/store/industry.ts'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText

for (const saved of ['smart_transportation', 'finance', 'healthcare', 'energy', 'unknown', null]) {
  const storage = new Map(saved === null ? [] : [['selected_industry_id', saved]])
  const context = {
    exports: {},
    require: (name) => {
      assert.equal(name, 'valtio')
      return { proxy: (value) => value }
    },
    window: {},
    localStorage: { setItem: (key, value) => storage.set(key, value) },
  }
  vm.runInNewContext(compiled, context)
  const store = context.exports
  assert.equal(store.INDUSTRY_CONFIGS.length, 1)
  assert.equal(store.EDUCATION_INDUSTRY.id, 'education')
  assert.equal(store.EDUCATION_ASSISTANT_NAME, '教育行业助手')
  assert.equal(store.industryState.currentIndustryId, 'education')
  assert.equal(storage.get('selected_industry_id'), 'education')
  store.setCurrentIndustry('finance')
  assert.equal(store.industryState.currentIndustryId, 'education')
  assert.equal(store.getIndustryOptions().length, 1)
  assert.equal(store.getCurrentIndustry().id, 'education')
}

for (const unavailableStorage of [false, true]) {
  const context = {
    exports: {},
    require: () => ({ proxy: (value) => value }),
  }
  if (unavailableStorage) {
    context.window = {}
    context.localStorage = { setItem: () => { throw new Error('storage blocked') } }
  }
  vm.runInNewContext(compiled, context)
  assert.equal(context.exports.industryState.currentIndustryId, 'education')
}

assert.doesNotMatch(read('src/layout/base/nav.tsx'), /Dropdown|DownOutlined|industryMenuItems/)
assert.doesNotMatch(read('src/pages/index/index.tsx'), /INDUSTRY_CONFIGS\.map|smart_transportation|finance|healthcare|energy/)
assert.doesNotMatch(read('src/pages/chat/newchat.tsx'), /query\.get\('title'\)/)
assert.match(read('index.html'), /<title>EDUagent｜教育行业助手<\/title>/)
assert.match(read('vite.config.ts'), /port: Number\(env\.VITE_PORT\) \|\| 5184/)
assert.match(read('src/configs/data/news.ts'), /const news: NewsPreviewItem\[\] = \[\]/)

const viteCompiled = ts.transpileModule(read('vite.config.ts'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
}).outputText
const loadViteConfig = (env) => {
  const context = {
    exports: {},
    process: { cwd: () => root },
    require: (name) => {
      if (name === 'vite') return { defineConfig: (config) => config, loadEnv: () => env }
      if (name === '@vitejs/plugin-react') return { default: () => ({ name: 'react-stub' }) }
      if (name === 'vite-plugin-mock') return { viteMockServe: () => ({ name: 'mock-stub' }) }
      throw new Error(`Unexpected import: ${name}`)
    },
  }
  vm.runInNewContext(viteCompiled, context)
  return context.exports.default({ mode: 'development' })
}

const defaults = loadViteConfig({})
assert.equal(defaults.server.port, 5184)
assert.equal(defaults.server.strictPort, true)
const proxy = defaults.server.proxy['/api']
assert.equal(proxy.target, 'http://localhost:8100')
assert.equal(proxy.changeOrigin, true)
assert.equal(proxy.rewrite('/api/news/list?limit=1'), '/news/list?limit=1')
assert.equal(proxy.rewrite('/api'), '/')
assert.equal(proxy.rewrite('/api?health=1'), '/?health=1')
assert.equal(proxy.rewrite('/apiary/news'), '/apiary/news')

const custom = loadViteConfig({
  VITE_API_BASE: '/edu.v1/',
  VITE_API_PROXY: 'http://localhost:9100',
  VITE_PORT: '6184',
})
assert.equal(custom.server.port, 6184)
assert.equal(custom.server.proxy['/edu.v1'].target, 'http://localhost:9100')
assert.equal(custom.server.proxy['/edu.v1'].rewrite('/edu.v1/chat/completion'), '/chat/completion')
assert.equal(custom.server.proxy['/edu.v1'].rewrite('/eduXv1/chat/completion'), '/eduXv1/chat/completion')
console.log('Education theme checks passed: fixed topic, navigation, title, demo news, port, and API proxy prefix rewriting.')
