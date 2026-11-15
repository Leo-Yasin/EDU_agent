/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

import { ArrowRightOutlined, BookOutlined, DatabaseOutlined, ReadOutlined, SearchOutlined } from '@ant-design/icons'
import { Button } from 'antd'
import { useNavigate } from 'react-router-dom'
import { EDUCATION_ASSISTANT_NAME } from '@/store/industry'
import styles from './index.module.scss'

const tools = [
  { icon: BookOutlined, title: '让资料有迹可循', label: '知识库', text: '整理教育文档，查看解析内容与知识片段。', route: '/knowledge', tone: 'sage' },
  { icon: DatabaseOutlined, title: '让数据回答问题', label: '数据库', text: '浏览教育数据，用自然语言探索指标与趋势。', route: '/database', tone: 'sand' },
  { icon: ReadOutlined, title: '与教育动态同行', label: '教育资讯', text: '关注政策、研究与行业新闻，发现新的线索。', route: '/news', tone: 'clay' },
]
export default function Index() {
  const navigate = useNavigate()
  return (
    <main className={styles['index-page']}>
      <header className={styles['page-top']}>
        <span>你的教育研究工作台</span><span className={styles['top-note']}>探索 · 理解 · 连接</span>
      </header>
      <section className={styles.hero} aria-labelledby="education-assistant-title">
        <div className={styles['hero-content']}>
          <div className={styles.eyebrow}><span /> EDUagent · {EDUCATION_ASSISTANT_NAME}</div>
          <h1 id="education-assistant-title">让每一个好问题，<br />成为教育的新可能<span>。</span></h1>
          <p>从一份资料、一组数据，到一个值得深究的问题。<br />在这里，为你的教育研究找到下一步。</p>
          <div className={styles['hero-actions']}>
            <Button type="primary" size="large" onClick={() => navigate('/chat')}>开始一段探索 <ArrowRightOutlined /></Button>
            <Button type="text" size="large" onClick={() => navigate('/knowledge')}>整理我的资料 <BookOutlined /></Button>
          </div>
          <div className={styles['topic-tags']}>{['教育政策', '教育数字化', '智慧校园', '教育技术'].map(t => <span key={t}>{t}</span>)}</div>
        </div>
        <div className={styles['hero-art']} aria-hidden="true">
          <div className={styles['art-orbit']} />
          <span className={styles['art-star']}>✳</span>
          <div className={styles['art-note']}><SearchOutlined /><span>从好奇开始<small>让想法慢慢生长</small></span></div>
          <svg viewBox="0 0 360 300" fill="none">
            <ellipse cx="182" cy="257" rx="119" ry="17" fill="#d2dbc7" />
            <path d="M73 221L172 245L290 215L190 193Z" fill="#b58567" />
            <path d="M73 211L172 235L290 205V215L172 245L73 221Z" fill="#d6ab88" />
            <path d="M83 195L179 218L284 190L189 168Z" fill="#f4ead5" />
            <path d="M83 195V207L179 230L284 202V190L179 218Z" fill="#e0cfaa" />
            <path d="M91 175Q130 149 184 171Q226 136 284 149L280 189Q223 178 183 208Q139 181 91 191Z" fill="#fffdf4" stroke="#b8c5a6" strokeWidth="2" />
            <path d="M184 171L183 208M106 172Q137 159 167 175M106 181Q137 168 167 184M202 168Q233 151 267 158M202 178Q233 161 267 168" stroke="#bcc7af" strokeWidth="2" strokeLinecap="round" />
            <path d="M239 139Q221 91 239 53Q255 92 239 139Z" fill="#7b9770" />
            <path d="M239 139Q193 125 188 93Q224 96 239 139Z" fill="#a9bc8c" />
            <path d="M239 139Q268 92 294 95Q282 132 239 139Z" fill="#5c7d5b" />
            <path d="M239 156V91" stroke="#5c7d5b" strokeWidth="3" strokeLinecap="round" />
            <circle cx="102" cy="90" r="17" fill="#dba77d" />
            <path d="M60 129H89M74 115V143" stroke="#a9b897" strokeWidth="3" strokeLinecap="round" />
          </svg>
          <div className={styles['art-caption']}>把零散的线索，连接成新的见解。</div>
        </div>
      </section>
      <section className={styles['tools-section']} aria-labelledby="tools-heading">
        <div className={styles['section-heading']}><div><span className={styles.eyebrow}>你的探索工具</span><h2 id="tools-heading">从这里，继续出发</h2></div><span>为研究的每一步，留一点从容</span></div>
        <div className={styles['tool-grid']}>{tools.map(({icon: Icon, ...tool}) => (
          <button key={tool.route} className={`${styles['tool-card']} ${styles[tool.tone]}`} onClick={() => navigate(tool.route)}>
            <span className={styles['tool-icon']}><Icon /></span><span className={styles['tool-label']}>{tool.label}</span>
            <h3>{tool.title}</h3><p>{tool.text}</p><span className={styles['tool-link']}>前往{tool.label} <ArrowRightOutlined /></span>
          </button>
        ))}</div>
      </section>
      <footer className={styles['page-footer']}><span>EDUagent · 陪伴每一次教育探索</span><Button type="text" onClick={() => navigate('/bidding')}>查看教育采购动态 <ArrowRightOutlined /></Button></footer>
    </main>
  )
}
