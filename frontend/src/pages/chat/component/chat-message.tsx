/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

import ComSpinner from '@/components/spin/spinner'
import { Button } from 'antd'
import { ChatRole, ChatType } from '@/configs'
import classNames from 'classnames'
import styles from './chat-message.module.scss'
import { Result } from './result'

function UserMessage(props: { item: API.ChatItem }) {
  const { item } = props

  return (
    <div className={classNames(styles['chat-message-item--user'])}>
      {item.content}
    </div>
  )
}

function AssistantMessage(props: {
  item: API.ChatItem
  isEnd?: boolean
  onSend?: (text: string) => void
  onOpenCiations?: () => void
  onStepClick?: (stepId: string) => void
  onSelectResearch?: (item: API.ChatItem) => void
}) {
  const { item, isEnd, onSend, onStepClick, onSelectResearch } = props

  return (
    <div
      className={classNames(
        styles['chat-message-item'],
        styles['chat-message-item--assistant'],
      )}
    >
      {item.type === ChatType.Deepsearch && !item.loading && (
        <Button type="text" onClick={() => onSelectResearch?.(item)} style={{ marginBottom: 12, color: 'var(--edu-green)' }}>查看本次研究过程 →</Button>
      )}
      <Result item={item} isEnd={isEnd} onSend={onSend} onStepClick={onStepClick} />

      {item.loading ? <ComSpinner /> : null}
    </div>
  )
}

export default function ChatMessage(props: {
  list: API.ChatItem[]
  onSend?: (text: string) => void
  onOpenCiations?: (item: API.ChatItem) => void
  onStepClick?: (stepId: string) => void
  onSelectResearch?: (item: API.ChatItem) => void
}) {
  const { list, onSend, onOpenCiations, onStepClick, onSelectResearch } = props

  return (
    <div className={styles['chat-message']}>
      {list.map((item, index) => {
        if (item.role === ChatRole.User) {
          return <UserMessage key={item.id} item={item} />
        }

        return (
          <AssistantMessage
            key={item.id}
            item={item}
            isEnd={list.length - 1 === index}
            onSend={onSend}
            onOpenCiations={() => onOpenCiations?.(item)}
            onStepClick={onStepClick}
            onSelectResearch={onSelectResearch}
          />
        )
      })}
    </div>
  )
}
