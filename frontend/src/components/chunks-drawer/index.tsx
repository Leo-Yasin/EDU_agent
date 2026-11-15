/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

import { useState, useEffect } from 'react'
import { Drawer, Spin, Empty, Tag, Typography, Alert, Button } from 'antd'
import { FileTextOutlined } from '@ant-design/icons'
import * as knowledgeApi from '@/api/knowledge'
import type { ChunkInfo } from '@/api/knowledge'
import styles from './index.module.scss'

const { Text, Paragraph } = Typography

interface ChunksDrawerProps {
  open: boolean
  kbId: string
  docId: string
  filename: string
  onClose: () => void
  focusIndex?: number
}

export default function ChunksDrawer({
  open,
  kbId,
  docId,
  filename,
  focusIndex,
  onClose,
}: ChunksDrawerProps) {
  const [status, setStatus] = useState<'loading' | 'success' | 'error'>('loading')
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const loading = status === 'loading'
  const [chunks, setChunks] = useState<ChunkInfo[]>([])
  const [totalCount, setTotalCount] = useState(0)

  useEffect(() => {
    let disposed = false
    setChunks([])
    setTotalCount(0)
    setError('')
    setStatus('loading')
    if (!open || !kbId || !docId) return
    knowledgeApi.getDocumentChunks(kbId, docId).then(({ data }) => {
      if (disposed) return
      setChunks(data.chunks)
      setTotalCount(data.chunk_count)
      setStatus('success')
    }).catch((err: any) => {
      if (disposed) return
      setError(err?.response?.data?.detail || '读取切片失败，请稍后重试')
      setStatus('error')
    })
    return () => { disposed = true }
  }, [open, kbId, docId, retry])

  useEffect(() => {
    if (!open || loading || focusIndex === undefined || !chunks.length) return
    const frame = requestAnimationFrame(() => {
      document.getElementById(`knowledge-chunk-${docId}-${focusIndex}`)?.scrollIntoView({ block: 'center' })
    })
    return () => cancelAnimationFrame(frame)
  }, [open, loading, chunks, docId, focusIndex])

  const handleClose = () => {
    onClose()
  }

  return (
    <Drawer
      title={
        <div className={styles.title}>
          <FileTextOutlined />
          <span className={styles.filename}>{filename}</span>
          {loading ? <Tag>加载中</Tag> : status === 'success' ? <Tag color="blue">{totalCount} 个切片</Tag> : null}
        </div>
      }
      placement="right"
      width={600}
      open={open}
      onClose={handleClose}
      className={styles.drawer}
    >
      {loading ? (
        <div className={styles.loading}>
          <Spin size="large" />
          <Text type="secondary">加载切片中...</Text>
        </div>
      ) : status === 'error' ? (
        <Alert type="error" showIcon message="切片加载失败" description={error}
          action={<Button onClick={() => setRetry(value => value + 1)}>重试</Button>} />
      ) : chunks.length === 0 ? (
        <Empty description="暂无切片数据" />
      ) : (
        <div className={styles.chunkList}>
          {chunks.map((chunk) => (
            <div key={chunk.index} id={`knowledge-chunk-${docId}-${chunk.index}`} className={styles.chunkItem} style={chunk.index === focusIndex ? { outline: '2px solid var(--edu-green)' } : undefined}>
              <div className={styles.chunkHeader}>
                <Tag color="purple">#{chunk.index + 1}</Tag>
                <Text type="secondary" className={styles.charCount}>
                  {chunk.content.length} 字符
                </Text>
              </div>
              <Paragraph
                className={styles.chunkContent}
                ellipsis={chunk.index === focusIndex ? false : { rows: 6, expandable: true, symbol: '展开' }}
              >
                {chunk.content}
              </Paragraph>
            </div>
          ))}
        </div>
      )}
    </Drawer>
  )
}
