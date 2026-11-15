/** Merge persisted replies and the matching research checkpoint in one load. */
export interface StoredMessage {
  id?: string
  role: string
  content: string
  thinking?: string
  references_data?: Record<string, any>
  created_at?: string
}

export function mergeResearchHistory(messages: StoredMessage[], checkpoint: any) {
  const result = messages.map(m => ({ ...m }))
  const state = checkpoint?.state_json || {}
  const ui = checkpoint?.ui_state_json || {}
  const report = checkpoint?.final_report || state.final_report || ui.streaming_report || ''
  const lastQuestion = result.map(m => m.role).lastIndexOf('user')
  const question = result[lastQuestion]
  const query = checkpoint?.query || ''
  // Contextualized research queries include the current question after this marker.
  const currentQuery = query.split('本轮用户问题：').pop()?.trim()
  const matches = !!checkpoint && (
    !question || currentQuery === question.content.trim()
  ) && !(question?.created_at && checkpoint.updated_at &&
    Date.parse(checkpoint.updated_at) < Date.parse(question.created_at))

  if (matches && report) {
    if (!question && query) result.push({ role: 'user', content: currentQuery || query })
    let reply = result.slice(lastQuestion + 1).find(m => m.role === 'assistant')
    if (!reply) {
      reply = { role: 'assistant', content: report }
      result.push(reply)
    } else if (!reply.content) {
      reply.content = report
    }
    reply.references_data = {
      ...reply.references_data,
      chat_type: 'deepsearch',
      research_snapshot: reply.references_data?.research_snapshot || snapshotFromCheckpoint(checkpoint),
      references: reply.references_data?.references || ui.references || state.references || [],
    }
  }
  return { messages: result, checkpointMatches: matches }
}

export interface ResearchSnapshot {
  version?: number
  research_steps?: Array<Record<string, any>>
  search_results?: Array<Record<string, any>>
  knowledge_graph?: import('./component/research-detail').KnowledgeGraphData
  charts?: import('./component/research-detail').ChartConfig[]
  sections?: import('./component/research-detail/process-report').SectionDraft[]
  streaming_report?: string
}

/** Normalize old checkpoints and message snapshots for the same detail panel. */
export function restoreResearchView(snapshot: ResearchSnapshot | undefined, report = '', references: Array<Record<string, any>> = []) {
  const saved = snapshot || {}
  const searchResults = (saved.search_results || references).map((r, i) => ({
    id: String(r.id || `source_${i}`), title: r.title || r.source_name || '',
    source: snapshot ? (r.source || r.source_type || 'web') : '已保存引用', url: r.url || r.link || r.source_url || '',
    snippet: r.snippet || r.content || '', date: r.date || '',
  }))
  const aliases: Record<string, string> = { researching: 'searching', rewriting: 'revising' }
  const allowed = ['planning', 'searching', 'analyzing', 'generating', 'writing', 'reviewing', 're_researching', 'revising']
  const steps: import('./component/research-detail').ResearchStep[] = []
  for (const raw of saved.research_steps || []) {
    const type = aliases[raw.step_type || raw.type] || raw.step_type || raw.type
    if (!allowed.includes(type) || steps.some(s => s.type === type)) continue
    const stats = Object.fromEntries(Object.entries(raw.stats || {}).map(([key, value]) => [
      key.replace(/_([a-z])/g, (_, char) => char.toUpperCase()), value,
    ])) as Record<string, number>
    steps.push({ id: type, type, title: raw.title || type, subtitle: raw.subtitle || '',
      status: raw.status === 'running' ? 'running' : raw.status === 'pending' ? 'pending' : 'completed', stats })
  }
  const data: import('./component/research-detail').ResearchDetailData = {
    stepId: 'writing', stepType: 'writing', title: '本次研究过程', searchResults,
    knowledgeGraph: saved.knowledge_graph, charts: saved.charts || [], sections: saved.sections || [],
    streamingReport: report || saved.streaming_report || '',
  }
  return { data, steps, hasSnapshot: !!snapshot }
}

export function snapshotFromCheckpoint(checkpoint: any): ResearchSnapshot {
  const state = checkpoint.state_json || {}
  const ui = checkpoint.ui_state_json || {}
  const nonEmpty = (first: any, fallback: any) => first?.length ? first : fallback || []
  const facts = (state.facts || []).map((f: any) => ({
    id: f.id, title: f.source_name || f.content?.slice(0, 80), source: f.source_type,
    url: f.source_url, snippet: f.content, date: f.extracted_at,
  }))
  return {
    version: 1, research_steps: ui.research_steps || [],
    search_results: nonEmpty(ui.search_results, nonEmpty(state.search_results, facts)),
    knowledge_graph: ui.knowledge_graph?.nodes?.length ? ui.knowledge_graph : state.knowledge_graph || ui.knowledge_graph,
    charts: nonEmpty(ui.charts, state.charts),
    sections: ui.sections?.length ? ui.sections : Object.entries(state.draft_sections || {}).map(([id, content]) => ({
      id, title: (state.outline || []).find((s: any) => s.id === id)?.title || id,
      content: String(content), wordCount: String(content).length,
    })),
    streaming_report: checkpoint.final_report || state.final_report || ui.streaming_report || '',
  }
}
