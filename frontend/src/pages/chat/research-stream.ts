import type { ResearchSnapshot } from './restore-history'

type Row = Record<string, any>
const copy = <T,>(value: T): T => JSON.parse(JSON.stringify(value))
const mergeRows = <T extends Row>(first: T[] = [], second: T[] = [], key: (row: T) => string) => {
  const rows = new Map<string, T>()
  for (const row of [...first, ...second]) rows.set(key(row), { ...rows.get(key(row)), ...row })
  return [...rows.values()]
}
const searchKey = (row: Row) => row.url || row.link || row.source_url || row.id || row.title
const chartKey = (row: Row) => row.image_base64 || row.image || row.id || JSON.stringify(row.echarts_option || row)
const stepKey = (row: Row) => row.step_type || row.type

/** Never replace captured assets with missing/empty fields from a completion event. */
export function mergeResearchSnapshots(local: ResearchSnapshot, server?: ResearchSnapshot): ResearchSnapshot {
  const incoming = server || {}
  const graph = incoming.knowledge_graph
  return copy({
    version: 1,
    research_steps: mergeRows(local.research_steps, incoming.research_steps, stepKey),
    search_results: mergeRows(local.search_results, incoming.search_results, searchKey),
    charts: mergeRows(local.charts, incoming.charts, chartKey),
    sections: mergeRows(local.sections, incoming.sections, row => row.id),
    knowledge_graph: graph?.nodes?.length || graph?.edges?.length ? graph : local.knowledge_graph,
    streaming_report: incoming.streaming_report || local.streaming_report || '',
  })
}

/** Each send owns this capture; it cannot accidentally read another turn's UI refs. */
export class ResearchStreamCapture {
  private nextImageId = 0
  private data: ResearchSnapshot = { version: 1, research_steps: [], search_results: [], charts: [], sections: [] }

  observe(event: Row) {
    const content = typeof event.content === 'object' && event.content !== null ? event.content : event
    let update: ResearchSnapshot = {}
    switch (event.type) {
      case 'research_step':
        update.research_steps = [{ ...content, type: content.step_type || content.type }]
        break
      case 'search_results': update.search_results = content.results || []; break
      case 'knowledge_graph': update.knowledge_graph = content.graph || content; break
      case 'charts': update.charts = content.charts || []; break
      case 'chart': {
        const image = content.image_base64 || content.image
        update.charts = [{ ...content, id: content.id || `live-image-${this.nextImageId++}`, type: content.chart_type || content.type || 'generated', image_base64: image }]
        break
      }
      case 'section_content':
        update.sections = [{ id: content.section_id || content.section_title, title: content.section_title || '', content: content.content || '', wordCount: content.word_count }]
        break
      case 'research_complete':
        update = { ...event.research_snapshot, streaming_report: event.final_report || event.research_snapshot?.streaming_report }
        break
    }
    this.data = mergeResearchSnapshots(this.data, update)
    if (event.type === 'research_complete') this.data.research_steps?.forEach(step => { step.status = 'completed' })
  }

  snapshot(report?: string) {
    return copy({ ...this.data, streaming_report: report || this.data.streaming_report || '' })
  }
}
