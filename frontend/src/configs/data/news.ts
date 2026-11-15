/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

// 教育资讯由 /news/list 返回；不再内置旧行业样例或模拟新闻。
export interface NewsPreviewItem {
  title: string
  url: string
  source: string
  content: string
  date: string
  host: string
}

const news: NewsPreviewItem[] = []
export default news
