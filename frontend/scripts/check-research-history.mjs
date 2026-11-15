import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import { createRequire } from 'node:module'
const require = createRequire(import.meta.url)
const ts = require('typescript')
const source = fs.readFileSync(new URL('../src/pages/chat/restore-history.ts', import.meta.url), 'utf8')
const compiled = ts.transpileModule(source, { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 } }).outputText
const context = { exports: {} }
vm.runInNewContext(compiled, context)
const merge = context.exports.mergeResearchHistory
const question = { id: 'q1', role: 'user', content: '教育数字化政策', created_at: '2026-11-15T12:00:00Z' }
const cp = { query: question.content, final_report: '研究报告正文', status: 'completed', updated_at: '2026-11-15T12:01:00Z' }
// The original bug: a saved user question must not prevent checkpoint report recovery.
let result = merge([question], cp)
assert.equal(result.messages.length, 2)
assert.equal(result.messages[1].content, cp.final_report)
assert.equal(result.messages[1].references_data.chat_type, 'deepsearch')
// Refreshing cannot duplicate an already-saved answer or overwrite a newer answer.
result = merge(result.messages, cp)
assert.equal(result.messages.length, 2)
assert.equal(merge([question, {role:'assistant',content:'已保存的最终修订'}], cp).messages[1].content, '已保存的最终修订')
// Older checkpoints must not be attached to a later question, even if the text repeats.
assert.equal(merge([question, {role:'user', content:'另一个问题'}], cp).messages.length, 2)
assert.equal(merge([{...question,created_at:'2026-11-15T12:05:00Z'}], cp).messages.length, 1)
// A report is restorable without UI metadata and from older state/UI-only snapshots.
assert.equal(merge([], cp).messages.length, 2)
assert.equal(merge([question], {...cp,final_report:'',state_json:{final_report:'状态中的报告'}}).messages[1].content, '状态中的报告')
assert.equal(merge([question], {...cp,final_report:'',ui_state_json:{streaming_report:'过程报告'}}).messages[1].content, '过程报告')
assert.equal(merge([question], {...cp, query:'历史材料\n本轮用户问题：教育数字化政策'}).messages.length, 2)
// Missing data remains missing, rather than inventing a reply.
assert.equal(merge([question], null).messages.length, 1)
assert.equal(question.references_data, undefined)
console.log('Research history checks passed: question-only recovery, duplicate prevention, turn matching, missing data, and snapshot fallbacks.')

const { restoreResearchView, snapshotFromCheckpoint } = context.exports
const firstSnapshot = {
  research_steps:[{type:'researching',status:'completed',stats:{results_count:1}}],
  search_results:[{id:'raw1',title:'第一轮原始搜索',url:'https://first.invalid'}],
  knowledge_graph:{nodes:[{id:'n1',name:'第一轮实体',type:'core'}],edges:[]},
  charts:[{id:'c1',title:'第一轮图表',type:'bar',echarts_option:{series:[{type:'bar',data:[1,2]}]}}],
  sections:[{id:'s1',title:'第一轮章节',content:'章节正文'}],
}
const secondSnapshot = {...firstSnapshot,search_results:[{id:'raw2',title:'第二轮原始搜索'}],charts:[]}
const view = restoreResearchView(firstSnapshot, '第一轮报告')
assert.equal(view.steps[0].type, 'searching')
assert.equal(view.steps[0].stats.resultsCount, 1)
assert.equal(view.data.charts[0].echarts_option.series[0].data[1], 2)
assert.equal(view.data.knowledgeGraph.nodes[0].name, '第一轮实体')
assert.equal(view.data.sections.length, 1)
assert.equal(view.data.streamingReport, '第一轮报告')
const multiTurn = merge([
  question,{role:'assistant',content:'第一轮报告',references_data:{chat_type:'deepsearch',research_snapshot:firstSnapshot}},
  {role:'user',content:'第二轮问题'},{role:'assistant',content:'第二轮报告',references_data:{chat_type:'deepsearch',research_snapshot:secondSnapshot}},
],{...cp,query:'第二轮问题',final_report:'第二轮报告'})
assert.equal(restoreResearchView(multiTurn.messages[1].references_data.research_snapshot).data.searchResults[0].title,'第一轮原始搜索')
assert.equal(restoreResearchView(multiTurn.messages[3].references_data.research_snapshot).data.searchResults[0].title,'第二轮原始搜索')
assert.equal(restoreResearchView(undefined,'仅文本报告').hasSnapshot,false)
assert.equal(restoreResearchView(undefined,'仅文本报告').data.streamingReport,'仅文本报告')
const legacy = snapshotFromCheckpoint({state_json:{facts:[{content:'旧事实',source_url:'https://legacy.invalid'}],charts:firstSnapshot.charts,knowledge_graph:firstSnapshot.knowledge_graph,draft_sections:{s1:'旧章节'}},ui_state_json:{search_results:[],charts:[]}})
assert.equal(legacy.search_results.length,1)
assert.equal(legacy.charts.length,1)
assert.equal(legacy.sections[0].content,'旧章节')
console.log('Artifact restore checks passed: per-turn snapshots, graph, chart options, chapters, legacy checkpoints, and report-only records.')

const referencesOnly = restoreResearchView(undefined,'旧报告',[{title:'已保存来源',link:'https://saved.invalid'}])
assert.equal(referencesOnly.data.searchResults[0].url,'https://saved.invalid')
assert.equal(referencesOnly.data.searchResults[0].source,'已保存引用')
assert.equal(referencesOnly.hasSnapshot,false)
