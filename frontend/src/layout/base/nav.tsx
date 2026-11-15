/**
 * Copyright © 2026 深圳市深维智见教育科技有限公司 版权所有
 * 未经授权，禁止转售或仿制。
 */

import IconBid from '@/assets/layout/bid.svg'
import IconHistory from '@/assets/layout/history.svg'
import IconHome from '@/assets/layout/home.svg'
import IconKnowledge from '@/assets/layout/knowledge.svg'
import IconMemory from '@/assets/layout/memory.svg'
import IconDatabase from '@/assets/layout/database.svg'
import IconNewChat from '@/assets/layout/newchat.svg'
import IconNews from '@/assets/layout/news.svg'
import { useMemo, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { message } from 'antd'
import { NavItem } from './nav-item'
import { SessionDrawer } from '@/components/session-drawer'
import { EDUCATION_ASSISTANT_NAME } from '@/store/industry'
import './nav.scss'

export function Nav() {
  const { pathname } = useLocation()
  const [sessionDrawerOpen, setSessionDrawerOpen] = useState(false)
  const items = useMemo(
    () => [
      {
        key: 'home',
        label: '首页',
        icon: IconHome,
        href: '/',
      },
      {
        key: 'newchat',
        label: '新的聊天',
        icon: IconNewChat,
        href: '/chat',
      },
      {
        key: 'history',
        label: '对话历史',
        icon: IconHistory,
        href: '#',
        onClick: () => setSessionDrawerOpen(true),
      },
      {
        key: 'memory',
        label: '记忆库',
        icon: IconMemory,
        href: '#',
        onClick: () => message.info('暂未开放'),
      },
      {
        key: 'knowledge',
        label: '知识库',
        icon: IconKnowledge,
        href: '/knowledge',
      },
      {
        key: 'database',
        label: '数据库',
        icon: IconDatabase,
        href: '/database',
      },
      {
        key: 'news',
        label: '教育资讯',
        icon: IconNews,
        href: '/news',
      },
      {
        key: 'bid',
        label: '教育采购',
        icon: IconBid,
        href: '/bidding',
      },
      // 暂时隐藏职业规划
      // {
      //   key: 'career',
      //   label: '职业规划',
      //   icon: IconCareer,
      //   href: '#',
      // },
    ],
    [],
  )

  return (
    <>
      <div className="education-brand" title={EDUCATION_ASSISTANT_NAME}>
        <span className="education-brand__name">EDUagent</span>
        <span className="education-brand__description">教育行业助手</span>
      </div>

      <div className="base-layout-nav">
        {items.map(({ key, onClick, ...item }) => (
          <NavItem
            key={key}
            {...item}
            active={pathname === item.href || (item.href === '/chat' && pathname.startsWith('/chat/'))}
            onClick={onClick}
          />
        ))}
      </div>
      <SessionDrawer
        open={sessionDrawerOpen}
        onClose={() => setSessionDrawerOpen(false)}
      />
    </>
  )
}
