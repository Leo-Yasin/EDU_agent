// Regression: live artifacts must survive the transition from streaming to completion.
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import { createRequire } from 'node:module'
const require=createRequire(import.meta.url), ts=require('typescript')
const source=fs.readFileSync(new URL('../src/pages/chat/research-stream.ts',import.meta.url),'utf8')
const context={exports:{}}
vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{module:ts.ModuleKind.CommonJS,target:ts.ScriptTarget.ES2020}}).outputText,context)
const {ResearchStreamCapture,mergeResearchSnapshots}=context.exports
for(const completion of [
 {type:'research_complete',final_report:'最终报告',history_saved:true},
 {type:'research_complete',final_report:'最终报告',research_snapshot:{charts:[],knowledge_graph:{nodes:[],edges:[]}}},
 {type:'research_complete',final_report:'最终报告',research_snapshot:{search_results:[{url:'https://server.invalid',title:'服务端独有结果'}]}},
]){
 const capture=new ResearchStreamCapture()
 capture.observe({type:'search_results',content:{results:[{url:'https://live.invalid',title:'本轮网页'}]}})
 capture.observe({type:'knowledge_graph',content:{graph:{nodes:[{id:'n1',name:'教育'}],edges:[]}}})
 capture.observe({type:'charts',content:{charts:[{id:'c1',title:'本轮图表',type:'bar',echarts_option:{series:[{data:[1,2]}]}}]}})
 capture.observe({type:'section_content',content:{section_id:'s1',section_title:'章节',content:'章节正文'}})
 capture.observe(completion)
 const frozen=capture.snapshot()
 assert.equal(frozen.charts[0].title,'本轮图表')
 assert.equal(frozen.knowledge_graph.nodes[0].name,'教育')
 assert.equal(frozen.search_results[0].title,'本轮网页')
 assert.equal(frozen.sections[0].content,'章节正文')
 assert.equal(frozen.streaming_report,'最终报告')
 frozen.charts.length=0
 assert.equal(capture.snapshot().charts.length,1)
}
const next=new ResearchStreamCapture()
assert.equal(next.snapshot().charts.length,0)
next.observe({type:'chart',content:{title:'图片图表',image_base64:'image-data',chart_type:'generated'}})
assert.equal(next.snapshot().charts[0].image_base64,'image-data')
assert.equal(mergeResearchSnapshots(next.snapshot(),undefined).charts.length,1)
console.log('Live research checks passed: absent/empty/partial completion snapshots, generated images, immutable freezing, and run isolation.')
